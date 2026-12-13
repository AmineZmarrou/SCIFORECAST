"""Tendances d'une session lancée depuis l'API : profil déduit d'OpenAlex, puis séries et mots-clés dans
data/trends/<session>/. Même code pour l'orchestrateur (repli monolithique) et pour forecast-service."""

from collections.abc import Callable
from pathlib import Path


def compute_session_trends(data_dir: Path, session: dict, make_client: Callable,
                           run_step: Callable[[list[str]], tuple[int, str]]) -> tuple[int, str]:
    from ..topics import infer_profile

    try:
        with make_client() as client:
            profile = infer_profile(client, session)
    except Exception as exc:  # noqa: BLE001 - rapporté dans le traitement
        return 1, f"profil de sujet impossible : {type(exc).__name__} : {str(exc)[:200]}"
    out = data_dir / "trends" / session["id"]
    out.mkdir(parents=True, exist_ok=True)
    path = out / "profile.json"
    path.write_text(profile.model_dump_json(indent=1), encoding="utf-8")
    errors = ""
    for cmd in ("trends", "keywords"):
        res = run_step([cmd, "--topic", str(path), "--out-dir", str(out)])
        code, err = res if isinstance(res, tuple) else (res, "")
        errors += err
        if code != 0:
            return code, errors
    return 0, errors
