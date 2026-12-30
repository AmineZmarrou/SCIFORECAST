"""Sensibilité du choix de modèle J4 : résultat avec et sans l'année 2025 (rupture de couverture).

Usage : python scripts/trends/trends_sensitivity.py  (lit data/trends/trends.json, aucun appel réseau)
"""

import json

from sciforecast.config import REPO_ROOT
from sciforecast.trends.models import backtest, score

r = json.loads((REPO_ROOT / "data" / "trends" / "trends.json").read_text(encoding="utf-8"))
pts = [p for p in r["series"]["points"] if p["complete"] and p["year"] >= r["model_years"][0]]
for label, keep in (("avec 2025", pts), ("sans 2025 (rupture)", [p for p in pts if p["year"] != 2025])):
    years, vals = [p["year"] for p in keep], [p["share"] for p in keep]
    cut = [y for y in years if years[0] + 4 <= y <= years[-1] - 1]
    print(f"--- {label} : années {years[0]}-{years[-1]}, coupures {cut}")
    for s in score(backtest(years, vals, cut, r["horizon"])):
        print(f"  {s.model:<12} MAE={s.mae:.5f} MAPE={s.mape:.1%} n={s.n} bat la baseline : {s.beats_baseline}")
