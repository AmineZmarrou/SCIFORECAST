"""report-service : génération du rapport PDF d'une session (module report/).

Lancement : uvicorn sciforecast.services.report:create_app --factory --host 0.0.0.0 --port 8090
Lit /data en lecture seule ; ne contacte aucun service externe.
"""

from fastapi import HTTPException, Response

from ..api.store import SESSION_RE
from ..config import Settings, get_settings
from ..report.pdf import build_pdf
from .common import make_service

VERSION_RE = r"^fiche-v\d+$"


def create_app(settings: Settings | None = None):
    settings = settings or get_settings()
    token = settings.internal_token.get_secret_value() if settings.internal_token else None
    app, protected = make_service("report", token)

    @app.get("/reports/{session_id}.pdf", dependencies=protected, response_class=Response)
    def report_pdf(session_id: str, fiches_version: str) -> Response:
        import re

        if not SESSION_RE.match(session_id) or not re.match(VERSION_RE, fiches_version):
            raise HTTPException(422, "identifiant de session ou version de fiches invalide")
        try:
            pdf = build_pdf(settings.sciforecast_data_dir, session_id, fiches_version)
        except FileNotFoundError:
            raise HTTPException(404, "session introuvable")
        return Response(pdf, media_type="application/pdf")

    return app
