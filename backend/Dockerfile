# Image de l'API SciForecast AI (J6). Construite depuis la racine du dépôt :
#   docker compose build api
FROM python:3.12.16-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DEFAULT_TIMEOUT=120 \
    HF_HUB_DISABLE_SYMLINKS_WARNING=1

WORKDIR /app
COPY backend/pyproject.toml backend/requirements.lock backend/
COPY backend/sciforecast backend/sciforecast
# Versions exactes (requirements.lock) : l'image ne change pas quand une bibliothèque publie une nouvelle version.
RUN pip install --retries 10 -c backend/requirements.lock ./backend

# Utilisateur sans privilèges (moindre privilège) ; les données sont montées dans /data.
RUN useradd --create-home --uid 10001 sciforecast && mkdir -p /data && chown sciforecast /data
USER sciforecast

ENV SCIFORECAST_DATA_DIR=/data \
    SCIFORECAST_API_HOST=0.0.0.0 \
    SCIFORECAST_API_PORT=8077
EXPOSE 8077
HEALTHCHECK --interval=15s --timeout=5s --retries=5 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8077/health', timeout=4)"
CMD ["python", "-m", "sciforecast.api.app"]
