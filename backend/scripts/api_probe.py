"""Vérification rapide de l'API en marche sur les vraies données (aucun secret affiché).

Usage : python scripts/api_probe.py [url=http://127.0.0.1:8077]
"""

import re
import sys

import httpx

from sciforecast.config import PILOT_SESSION_ID, get_settings

base = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8077"
s = get_settings()
secrets = [v.get_secret_value() for v in (s.openalex_api_key, s.llm_api_key, s.database_url, s.api_token) if v]
headers = {"Authorization": f"Bearer {s.api_token.get_secret_value()}"} if s.api_token else {}
c = httpx.Client(base_url=base, headers=headers, timeout=60)

print("sessions :", [x["id"] for x in c.get("/research-sessions").json()])
a = c.get("/papers/W2995523160/analysis").json()
print("fiche :", a["status"], "| session :", a["session_id"], "| version :", a["fiches_version"])
cov = c.get(f"/sessions/{PILOT_SESSION_ID}/synthesis").json()["coverage"]
print("couverture :", sum(r["status"] == "cité" for r in cov), "/", len(cov))
leaks = 0
for path in ("/health", "/research-sessions", f"/sessions/{PILOT_SESSION_ID}/report",
             f"/sessions/{PILOT_SESSION_ID}/forecasts", "/papers/W2995523160/analysis"):
    body = c.get(path).text
    found = [i for i, v in enumerate(secrets) if v and v in body]
    leaks += len(found)
    words = sorted({m.lower() for m in re.findall(r"api_key|password|neondb|secret", body, re.I)})
    print(f"{path:55} secrets réels : {len(found)} | mots sensibles : {words}")
print("FUITE" if leaks else "aucune valeur secrète dans les réponses")
