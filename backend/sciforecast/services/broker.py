"""Client léger pour publier les événements du pipeline vers RabbitMQ (via l'API HTTP Management).

Zéro dépendance Python supplémentaire (réutilise httpx). La publication est non bloquante et tolérante
aux pannes : si le broker n'est pas configuré ou momentanément indisponible, le pipeline continue.
"""

import json
import logging
import threading
from datetime import datetime, timezone
from typing import Any

import httpx

from ..observability import REGISTRY

log = logging.getLogger(__name__)
EXCHANGE = "sciforecast.events"
QUEUE = "sciforecast.pipeline.events"


class EventBroker:
    def __init__(self, management_url: str | None, user: str = "guest", password: str = "guest",
                 service_name: str = "orchestrator", transport: httpx.BaseTransport | None = None,
                 timeout_s: float = 2.0) -> None:
        self.management_url = management_url.rstrip("/") if management_url else None
        self.auth = (user, password)
        self.service_name = service_name
        self.transport = transport
        self.timeout_s = timeout_s
        self._declared = False
        self._guard = threading.Lock()

    @property
    def enabled(self) -> bool:
        return bool(self.management_url)

    def _ensure_topology(self, client: httpx.Client) -> None:
        if self._declared:
            return
        with self._guard:
            if self._declared:
                return
            client.put(
                f"/api/exchanges/%2f/{EXCHANGE}",
                json={"type": "topic", "durable": True, "auto_delete": False},
            )
            client.put(
                f"/api/queues/%2f/{QUEUE}",
                json={"durable": True, "auto_delete": False},
            )
            client.post(
                f"/api/bindings/%2f/e/{EXCHANGE}/q/{QUEUE}",
                json={"routing_key": "#"},
            )
            self._declared = True

    def publish(self, routing_key: str, payload: dict[str, Any]) -> bool:
        if not self.enabled:
            return False
        event = {
            "event": routing_key,
            "service": self.service_name,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            **payload,
        }
        try:
            with httpx.Client(
                base_url=self.management_url,
                auth=self.auth,
                timeout=self.timeout_s,
                transport=self.transport,
            ) as client:
                self._ensure_topology(client)
                resp = client.post(
                    f"/api/exchanges/%2f/{EXCHANGE}/publish",
                    json={
                        "properties": {"content_type": "application/json", "delivery_mode": 2},
                        "routing_key": routing_key,
                        "payload": json.dumps(event, ensure_ascii=False),
                        "payload_encoding": "string",
                    },
                )
                ok = resp.status_code == 200 and bool(resp.json().get("routed", True))
                REGISTRY.inc_broker_event(self.service_name, routing_key, "ok" if ok else "failed")
                return ok
        except (httpx.HTTPError, ValueError) as exc:
            log.debug("Publication RabbitMQ ignorée (%s) : %s", routing_key, exc)
            REGISTRY.inc_broker_event(self.service_name, routing_key, "error")
            return False
