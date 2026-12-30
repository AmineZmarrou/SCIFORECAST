"""Tests des briques d'architecture (observabilité Prometheus, traceparent, RabbitMQ HTTP, Traefik rate limit)."""

import json
import pathlib

import httpx
from fastapi.testclient import TestClient
from pydantic import SecretStr

from sciforecast.api.app import create_app
from sciforecast.config import Settings
from sciforecast.observability import MetricsRegistry, normalize_path
from sciforecast.services.broker import EXCHANGE, QUEUE, EventBroker
from sciforecast.services.common import make_service


def test_normalize_path_collapses_ids():
    assert normalize_path("/sessions/20261229T213704Z-3b3b18/forecasts") == "/sessions/{id}/forecasts"
    assert normalize_path("/papers/W4391212648/analysis") == "/papers/{id}/analysis"
    assert normalize_path("/jobs/123e4567-e89b-12d3-a456-426614174000/cancel") == "/jobs/{id}/cancel"


def test_metrics_registry_renders_prometheus_format():
    reg = MetricsRegistry()
    reg.observe_request("orchestrator", "GET", "/sessions/20261229T213704Z-3b3b18/forecasts", 200, 0.12)
    reg.set_breaker_state("rag", "open")
    reg.inc_broker_event("orchestrator", "step.completed", "ok")
    text = reg.render_prometheus()
    assert 'sciforecast_http_requests_total{service="orchestrator",method="GET",path="/sessions/{id}/forecasts",status="200"} 1' in text
    assert 'sciforecast_circuit_breaker_state{service="rag"} 2' in text
    assert 'sciforecast_broker_events_total{service="orchestrator",event="step.completed",status="ok"} 1' in text


def test_api_and_microservice_expose_metrics_and_propagate_traceparent(tmp_path):
    s = Settings(sciforecast_data_dir=tmp_path, openalex_api_key=SecretStr("k"), _env_file=None)
    client = TestClient(create_app(s))
    tp = "00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01"
    r = client.get("/health", headers={"traceparent": tp, "X-Request-ID": "req-1"})
    assert r.status_code == 200
    assert r.headers["traceparent"] == tp
    assert r.headers["X-Request-ID"] == "req-1"
    m = client.get("/metrics")
    assert m.status_code == 200
    assert "sciforecast_http_requests_total" in m.text

    svc_app, _ = make_service("demo", "secret")
    sc = TestClient(svc_app)
    assert sc.get("/metrics").status_code == 200
    assert sc.get("/health").headers.get("traceparent", "").startswith("00-")


def test_event_broker_declares_topology_and_publishes():
    seen = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append((req.method, req.url.raw_path.decode("ascii"), json.loads(req.content) if req.content else None))
        if req.url.path.endswith("/publish"):
            return httpx.Response(200, json={"routed": True})
        return httpx.Response(201, json={})

    broker = EventBroker("http://rabbitmq:15672", "u", "p", transport=httpx.MockTransport(handler))
    assert broker.publish("step.completed", {"session_id": "S1", "step": "trends"}) is True
    assert broker.publish("job.completed", {"session_id": "S1"}) is True
    assert [m for m, _, _ in seen[:3]] == ["PUT", "PUT", "POST"]
    assert f"/api/exchanges/%2f/{EXCHANGE}" in seen[0][1]
    assert f"/api/queues/%2f/{QUEUE}" in seen[1][1]
    assert json.loads(seen[3][2]["payload"])["event"] == "step.completed"
    # Deuxième publication : la topologie n'est pas redéclarée
    assert len(seen) == 5


def test_event_broker_disabled_or_unreachable_fails_safely():
    disabled = EventBroker(None)
    assert disabled.publish("job.started", {}) is False

    def fail(_req):
        raise httpx.ConnectError("down")

    down = EventBroker("http://rabbitmq:15672", transport=httpx.MockTransport(fail))
    assert down.publish("job.started", {}) is False


def test_traefik_and_compose_configs_present():
    root = pathlib.Path(__file__).resolve().parents[2]
    traefik_yml = (root / "traefik" / "dynamic.yml").read_text(encoding="utf-8")
    assert "rate-limit" in traefik_yml and "rateLimit:" in traefik_yml
    compose_yml = (root / "docker-compose.yml").read_text(encoding="utf-8")
    for svc in ("rabbitmq:", "prometheus:", "grafana:", "--metrics.prometheus=true"):
        assert svc in compose_yml
    assert (root / "observability" / "prometheus.yml").is_file()
    assert (root / "observability" / "grafana" / "dashboards" / "sciforecast.json").is_file()
    assert (root / "k8s" / "gateway-and-api.yaml").is_file()
