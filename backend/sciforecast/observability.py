"""Observabilité légère sans dépendance externe : métriques Prometheus (/metrics) et propagation W3C traceparent.

Permet à Prometheus/Grafana de collecter requêtes, latences, erreurs, disjoncteurs et événements du broker,
et propage l'identifiant de trace (traceparent / X-Request-ID) entre l'orchestrateur et les microservices.
"""

import logging
import re
import threading
import time
import uuid
from collections import defaultdict

from fastapi import FastAPI, Request
from fastapi.responses import PlainTextResponse

log = logging.getLogger(__name__)
TRACE_HEADER = "traceparent"
REQUEST_ID_HEADER = "X-Request-ID"
_UUID_SEG = re.compile(r"/[0-9a-fA-F-]{8,}(?=/|$)|/\d{8}T\d{6}Z-[0-9a-f]{6}(?=/|$)|/W\d{1,12}(?=/|$)")
_LOCK = threading.Lock()


def _escape_label(value: str) -> str:
    return value.replace("\\", "\\\\").replace("\n", "\\n").replace('"', '\\"')


def normalize_path(path: str) -> str:
    """Évite la haute cardinalité Prometheus en remplaçant les identifiants de session/article/job."""
    return _UUID_SEG.sub("/{id}", path)


class MetricsRegistry:
    def __init__(self) -> None:
        self._guard = threading.Lock()
        self.requests_total: dict[tuple[str, str, str, str], int] = defaultdict(int)
        self.duration_sum: dict[tuple[str, str, str], float] = defaultdict(float)
        self.duration_count: dict[tuple[str, str, str], int] = defaultdict(int)
        self.breaker_states: dict[str, int] = {}
        self.broker_events: dict[tuple[str, str, str], int] = defaultdict(int)

    def observe_request(self, service: str, method: str, path: str, status: int, elapsed_s: float) -> None:
        norm = normalize_path(path)
        with self._guard:
            self.requests_total[(service, method, norm, str(status))] += 1
            self.duration_sum[(service, method, norm)] += elapsed_s
            self.duration_count[(service, method, norm)] += 1

    def set_breaker_state(self, service: str, state: str) -> None:
        code = {"closed": 0, "half-open": 1, "open": 2}.get(state, -1)
        with self._guard:
            self.breaker_states[service] = code

    def inc_broker_event(self, service: str, event: str, status: str) -> None:
        with self._guard:
            self.broker_events[(service, event, status)] += 1

    def render_prometheus(self) -> str:
        lines = [
            "# HELP sciforecast_http_requests_total Total des requetes HTTP traitees.",
            "# TYPE sciforecast_http_requests_total counter",
        ]
        with self._guard:
            for (svc, method, path, status), count in sorted(self.requests_total.items()):
                lines.append(
                    f'sciforecast_http_requests_total{{service="{_escape_label(svc)}",'
                    f'method="{_escape_label(method)}",path="{_escape_label(path)}",'
                    f'status="{_escape_label(status)}"}} {count}'
                )
            lines += [
                "# HELP sciforecast_http_request_duration_seconds Duree cumulee des requetes HTTP.",
                "# TYPE sciforecast_http_request_duration_seconds summary",
            ]
            for (svc, method, path), total in sorted(self.duration_sum.items()):
                cnt = self.duration_count[(svc, method, path)]
                lbl = (f'service="{_escape_label(svc)}",method="{_escape_label(method)}",'
                       f'path="{_escape_label(path)}"')
                lines.append(f"sciforecast_http_request_duration_seconds_sum{{{lbl}}} {total:.6f}")
                lines.append(f"sciforecast_http_request_duration_seconds_count{{{lbl}}} {cnt}")
            if self.breaker_states:
                lines += [
                    "# HELP sciforecast_circuit_breaker_state Etat du disjoncteur (0=closed, 1=half-open, 2=open).",
                    "# TYPE sciforecast_circuit_breaker_state gauge",
                ]
                for svc, state in sorted(self.breaker_states.items()):
                    lines.append(f'sciforecast_circuit_breaker_state{{service="{_escape_label(svc)}"}} {state}')
            if self.broker_events:
                lines += [
                    "# HELP sciforecast_broker_events_total Evenements publies vers le message broker.",
                    "# TYPE sciforecast_broker_events_total counter",
                ]
                for (svc, event, status), count in sorted(self.broker_events.items()):
                    lines.append(
                        f'sciforecast_broker_events_total{{service="{_escape_label(svc)}",'
                        f'event="{_escape_label(event)}",status="{_escape_label(status)}"}} {count}'
                    )
        return "\n".join(lines) + "\n"


REGISTRY = MetricsRegistry()


def new_traceparent() -> str:
    return f"00-{uuid.uuid4().hex}-{uuid.uuid4().hex[:16]}-01"


def current_trace_headers(request: Request | None = None) -> dict[str, str]:
    if request is None:
        return {TRACE_HEADER: new_traceparent(), REQUEST_ID_HEADER: uuid.uuid4().hex}
    tp = getattr(request.state, "traceparent", None) or new_traceparent()
    rid = getattr(request.state, "request_id", None) or uuid.uuid4().hex
    return {TRACE_HEADER: tp, REQUEST_ID_HEADER: rid}


def install_observability(app: FastAPI, service_name: str, registry: MetricsRegistry = REGISTRY) -> None:
    """Installe le middleware de latence/traces et la route publique /metrics sur une application FastAPI."""

    @app.middleware("http")
    async def observability_middleware(request: Request, call_next):
        tp = request.headers.get(TRACE_HEADER) or new_traceparent()
        rid = request.headers.get(REQUEST_ID_HEADER) or uuid.uuid4().hex
        request.state.traceparent = tp
        request.state.request_id = rid
        start = time.perf_counter()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
            response.headers[TRACE_HEADER] = tp
            response.headers[REQUEST_ID_HEADER] = rid
            return response
        finally:
            if request.url.path != "/metrics":
                registry.observe_request(service_name, request.method, request.url.path, status,
                                         time.perf_counter() - start)

    @app.get("/metrics", include_in_schema=False)
    def metrics() -> PlainTextResponse:
        return PlainTextResponse(registry.render_prometheus(), media_type="text/plain; version=0.0.4; charset=utf-8")
