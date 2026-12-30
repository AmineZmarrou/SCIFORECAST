# Déploiement Kubernetes — SciForecast AI

Manifestes cibles alignés sur l'architecture **FastAPI Microservices** (sans application mobile) :
- `namespace.yaml` : espace de noms `sciforecast` ;
- `config.yaml` : `ConfigMap` et modèle de `Secret` (remplacer `CHANGE_ME` hors Git) ;
- `gateway-and-api.yaml` : `api` (2 réplicas), `web` (2 réplicas), `Ingress` Traefik ;
- `microservices.yaml` : `report`, `forecast`, `collection`, `rag`, `analysis`, `synthesis`.

En développement local / soutenance, `docker compose up -d` reste le mode recommandé (inclut PostgreSQL, Qdrant, RabbitMQ, Prometheus, Grafana et Traefik prêts à l'emploi).
