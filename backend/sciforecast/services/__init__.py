"""Microservices de SciForecast AI. Chaque service est une petite application FastAPI qui réutilise les modules
métier existants sans les modifier ; l'orchestrateur (api/) les appelle en HTTP (httpx.AsyncClient), à travers
un disjoncteur (common.CircuitBreaker)."""
