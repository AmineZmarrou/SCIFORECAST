"""Briques communes des microservices : disjoncteur, client interne, authentification entre services.

Disjoncteur (remplace aiobreaker, non maintenu depuis 2021) :
- fermé : les appels passent ; FAIL_MAX échecs consécutifs l'ouvrent ;
- ouvert : les appels échouent tout de suite (ServiceUnavailable), sans attendre de délai réseau, pendant
  RESET_S secondes ;
- semi-ouvert : un seul appel d'essai passe ; s'il réussit le disjoncteur se ferme, sinon il se rouvre.
Un échec = erreur réseau, délai dépassé ou réponse 5xx. Une réponse 4xx est une réponse normale (erreur de
l'appelant) : elle ne compte pas.

Authentification : chaque appel interne porte l'en-tête X-Internal-Token (SCIFORECAST_INTERNAL_TOKEN). Les
services ne publient aucun port : ils ne sont joignables que sur le réseau Docker interne.
"""

import asyncio
import hmac
import threading
import time
from collections.abc import Callable
from typing import Annotated

import httpx
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse

from ..observability import REGISTRY, install_observability

FAIL_MAX = 3
RESET_S = 30.0
TOKEN_HEADER = "X-Internal-Token"


class ServiceUnavailable(Exception):
    def __init__(self, service: str, reason: str) -> None:
        super().__init__(f"service « {service} » indisponible : {reason}")
        self.service, self.reason = service, reason


class CircuitBreaker:
    def __init__(self, name: str, fail_max: int = FAIL_MAX, reset_s: float = RESET_S,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self.name, self.fail_max, self.reset_s, self.clock = name, fail_max, reset_s, clock
        self.failures = 0
        self.opened_at: float | None = None
        # Verrou de fil (et non asyncio.Lock) : un même disjoncteur sert depuis la boucle de l'API et depuis les
        # fils des traitements longs, qui ont chacun leur boucle.
        self._guard = threading.Lock()
        self._trial_running = False

    @property
    def state(self) -> str:
        if self.opened_at is None:
            return "closed"
        return "half-open" if self.clock() - self.opened_at >= self.reset_s else "open"

    def _success(self) -> None:
        self.failures, self.opened_at = 0, None
        REGISTRY.set_breaker_state(self.name, "closed")

    def _failure(self) -> None:
        self.failures += 1
        if self.opened_at is not None or self.failures >= self.fail_max:
            self.opened_at = self.clock()
        REGISTRY.set_breaker_state(self.name, self.state)

    async def call(self, fn: Callable, *args, **kwargs):
        state = self.state
        if state == "open":
            raise ServiceUnavailable(self.name, "disjoncteur ouvert après des échecs répétés")
        if state == "half-open":
            with self._guard:
                if self._trial_running:
                    raise ServiceUnavailable(self.name, "disjoncteur semi-ouvert, essai en cours")
                self._trial_running = True
            try:
                return await self._attempt(fn, *args, **kwargs)
            finally:
                self._trial_running = False
        return await self._attempt(fn, *args, **kwargs)

    async def _attempt(self, fn, *args, **kwargs):
        try:
            resp = await fn(*args, **kwargs)
        except (httpx.HTTPError, asyncio.TimeoutError) as exc:
            self._failure()
            raise ServiceUnavailable(self.name, type(exc).__name__) from exc
        if isinstance(resp, httpx.Response) and resp.status_code >= 500:
            self._failure()
            raise ServiceUnavailable(self.name, f"HTTP {resp.status_code}")
        self._success()
        return resp


class ServiceClient:
    """Client HTTP asynchrone vers un service interne, avec jeton et disjoncteur. Une instance par service,
    gardée pour toute la vie de l'orchestrateur (connexions réutilisées)."""

    def __init__(self, name: str, base_url: str, token: str | None, timeout_s: float = 120.0,
                 transport: httpx.AsyncBaseTransport | None = None, breaker: CircuitBreaker | None = None) -> None:
        self.name = name
        headers = {TOKEN_HEADER: token} if token else {}
        self.http = httpx.AsyncClient(base_url=base_url.rstrip("/"), headers=headers, timeout=timeout_s,
                                      transport=transport)
        self.breaker = breaker or CircuitBreaker(name)

    async def request(self, method: str, path: str, **kwargs) -> httpx.Response:
        return await self.breaker.call(self.http.request, method, path, **kwargs)

    async def get(self, path: str, **kwargs) -> httpx.Response:
        return await self.request("GET", path, **kwargs)

    async def post(self, path: str, **kwargs) -> httpx.Response:
        return await self.request("POST", path, **kwargs)

    async def aclose(self) -> None:
        await self.http.aclose()


def call_from_thread(name: str, base_url: str, token: str | None, breaker: CircuitBreaker, method: str, path: str,
                     transport: httpx.AsyncBaseTransport | None = None, timeout_s: float = 600.0,
                     **kwargs) -> httpx.Response:
    """Appel interne depuis un fil de traitement long (sans boucle asynchrone) : boucle et client propres à
    l'appel, disjoncteur partagé avec les autres appels vers le même service."""
    async def go() -> httpx.Response:
        c = ServiceClient(name, base_url, token, timeout_s=timeout_s, transport=transport, breaker=breaker)
        try:
            return await c.request(method, path, **kwargs)
        finally:
            await c.aclose()
    return asyncio.run(go())


def internal_auth(token: str | None):
    """Dépendance FastAPI : refuse un appel sans le jeton interne (comparaison à temps constant)."""
    def check(x_internal_token: Annotated[str | None, Header()] = None) -> None:
        if token is None:
            return
        if not hmac.compare_digest((x_internal_token or "").encode(), token.encode()):
            raise HTTPException(401, "jeton interne manquant ou invalide")
    return check


def make_service(name: str, token: str | None) -> tuple[FastAPI, list]:
    """Application d'un service : /health public, routes protégées par le jeton interne, erreurs sans trace."""
    app = FastAPI(title=f"SciForecast {name}", docs_url=None, redoc_url=None, openapi_url=None)

    @app.exception_handler(Exception)
    async def internal_error(request: Request, exc: Exception):
        return JSONResponse(status_code=500, content={"detail": "erreur interne"})

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok", "service": name}

    install_observability(app, name)
    return app, [Depends(internal_auth(token))]
