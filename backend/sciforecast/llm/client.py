"""Client LLM minimal pour toute API compatible OpenAI (Groq, OpenRouter, Ollama).

Retries bornés sur 429 et 5xx avec respect de Retry-After ; la clé n'est jamais journalisée.
"""

import json
import logging
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import httpx

log = logging.getLogger(__name__)
RETRY_STATUS = {429, 500, 502, 503, 504}
MAX_RETRY_AFTER_S = 1800.0


class LLMError(RuntimeError):
    pass


@dataclass
class LLMResponse:
    content: str
    model: str
    usage: dict[str, Any]
    fingerprint: str | None = None


@dataclass
class LLMClient:
    base_url: str
    model: str
    api_key: str | None = None
    timeout_s: float = 120.0
    max_retries: int = 5
    transport: httpx.BaseTransport | None = None
    sleep: Callable[[float], None] = time.sleep
    _http: httpx.Client = field(init=False, repr=False)

    def __post_init__(self) -> None:
        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        self._http = httpx.Client(base_url=self.base_url.rstrip("/"), timeout=self.timeout_s,
                                  headers=headers, transport=self.transport)

    def close(self) -> None:
        self._http.close()

    # --- respect du quota de tokens par minute (en-têtes x-ratelimit de Groq) ---------
    _tokens_left: int | None = field(default=None, init=False, repr=False)
    _tokens_reset_at: float = field(default=0.0, init=False, repr=False)

    def _remember_limits(self, headers: httpx.Headers) -> None:
        left = headers.get("x-ratelimit-remaining-tokens")
        reset = parse_duration(headers.get("x-ratelimit-reset-tokens"))
        if left is not None and left.isdigit():
            self._tokens_left = int(left)
            self._tokens_reset_at = time.monotonic() + (reset or 0.0)

    def _pace(self, needed: int) -> None:
        """Attend avant l'appel si le quota restant de la minute ne suffit pas (évite les 429 en série)."""
        if self._tokens_left is None or self._tokens_left >= needed:
            return
        wait = self._tokens_reset_at - time.monotonic()
        if wait > 0:
            log.info("Quota de tokens presque épuisé (%d restants), attente de %.0fs", self._tokens_left, wait)
            self.sleep(min(wait + 1.0, 65.0))
        self._tokens_left = None

    def __enter__(self) -> "LLMClient":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def chat_json(self, system: str, user: str, max_tokens: int = 2500) -> LLMResponse:
        body: dict[str, Any] = {
            "model": self.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "response_format": {"type": "json_object"},
            "temperature": 0,
            "max_tokens": max_tokens,
        }
        if "gpt-oss" in self.model:
            body["reasoning_effort"] = "low"  # limite les tokens de raisonnement (quota par minute)
        elif "qwen" in self.model and "groq.com" in self.base_url:
            body["reasoning_format"] = "hidden"  # le raisonnement ne doit pas polluer la réponse JSON

        last = "erreur inconnue"
        needed = (len(system) + len(user)) // 3 + max_tokens  # estimation prudente des tokens de l'appel
        for attempt in range(self.max_retries + 1):
            self._pace(needed)
            try:
                resp = self._http.post("/chat/completions", json=body)
            except httpx.TransportError as exc:
                last = type(exc).__name__
                wait = min(10.0 * (attempt + 1), 60.0)  # coupure réseau : laisser le temps de revenir
            else:
                self._remember_limits(resp.headers)
                if resp.status_code == 200:
                    data = resp.json()
                    content = data["choices"][0]["message"].get("content") or ""
                    return LLMResponse(content=content, model=data.get("model", self.model),
                                       usage=data.get("usage") or {}, fingerprint=data.get("system_fingerprint"))
                # Groq renvoie 400 « json_validate_failed » / « Failed to generate JSON » quand une génération sort du JSON : réessayable.
                resp_lower = resp.text.lower()
                json_failed = resp.status_code == 400 and (
                    "json_validate_failed" in resp_lower or "failed to generate json" in resp_lower
                )
                if resp.status_code not in RETRY_STATUS and not (json_failed and attempt < 2):
                    raise LLMError(f"HTTP {resp.status_code} : {resp.text[:300]}")
                last = "JSON invalide généré" if json_failed else f"HTTP {resp.status_code}"
                if json_failed:
                    # À température 0, la même erreur se reproduirait à l'identique.
                    body["temperature"] = 0.3
                ra = resp.headers.get("retry-after")
                try:
                    wait = float(ra) if ra else min(2.0 ** attempt * 2, 60.0)
                except ValueError:
                    wait = min(2.0 ** attempt * 2, 60.0)
            if attempt < self.max_retries:
                log.warning("LLM %s, nouvelle tentative %d/%d dans %.0fs", last, attempt + 1, self.max_retries, wait)
                # Retry-After long = plafond journalier gratuit : on attend (jusqu'à 30 min) plutôt que d'abandonner.
                self.sleep(min(wait, MAX_RETRY_AFTER_S))
        raise LLMError(f"échec après {self.max_retries + 1} tentatives : {last}")


def parse_duration(value: str | None) -> float | None:
    """« 38.962s », « 1m26.4s », « 577ms » -> secondes."""
    if not value:
        return None
    total, matched = 0.0, False
    for num, unit in re.findall(r"(\d+(?:\.\d+)?)(ms|h|m|s)", value):
        matched = True
        total += float(num) * {"ms": 0.001, "s": 1, "m": 60, "h": 3600}[unit]
    return total if matched else None


def parse_json(content: str) -> dict[str, Any]:
    text = content.strip()
    if text.startswith("```"):
        text = text.strip("`")
        text = text[text.find("{"):]
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1:
        raise ValueError("aucun objet JSON dans la réponse")
    return json.loads(text[start:end + 1])
