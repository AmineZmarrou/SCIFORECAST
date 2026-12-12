"""Tendances d'une session lancée depuis l'API, en ligne de commande (même chose que l'étape « Tendances »).
Usage : python scripts/session_trends.py <session_id>
"""
import json
import sys

from sciforecast.cli import main
from sciforecast.config import REPO_ROOT, get_settings
from sciforecast.connectors.openalex import OpenAlexClient
from sciforecast.topics import infer_profile

sid = sys.argv[1]
s = get_settings()
session = json.loads((s.sciforecast_data_dir / "corpus" / sid / "session.json").read_text(encoding="utf-8"))
with OpenAlexClient(base_url=s.openalex_base_url,
                    api_key=s.openalex_api_key.get_secret_value() if s.openalex_api_key else None,
                    mailto=s.openalex_mailto, timeout_s=s.openalex_timeout_s, max_retries=s.openalex_max_retries) as c:
    profile = infer_profile(c, session)
out = s.sciforecast_data_dir / "trends" / sid
out.mkdir(parents=True, exist_ok=True)
(out / "profile.json").write_text(profile.model_dump_json(indent=1), encoding="utf-8")
print(f"Profil : référence {profile.reference_label} ({profile.reference_subfield}) ; mots-clés exclus "
      f"{profile.excluded_keywords} ; sujets exclus {profile.excluded_topics}")
for cmd in ("trends", "keywords"):
    code = main([cmd, "--topic", str(out / "profile.json"), "--out-dir", str(out)])
    if code:
        raise SystemExit(code)
