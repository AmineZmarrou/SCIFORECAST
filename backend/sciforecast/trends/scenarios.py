"""Scénarios prospectifs (J4, F15, T04) : datés, traçables, réfutables, sans probabilité.

Indicateur : part annuelle des travaux du sujet dans la discipline de référence (série de J4).
Les trois scénarios sont définis par le rythme de croissance annuel de cette part après la dernière année
complète. Leurs bandes ne se chevauchent pas et couvrent tous les cas : une mesure future donne raison à un seul
scénario et réfute les deux autres.

Seuil HIGH_RATIO : plus faible croissance annuelle observée depuis 2022 (la part a été multipliée chaque
année par 1,38, 1,27, 1,29 puis 1,48). Choisi d'après l'historique, avant toute mesure future.

Les hypothèses et leurs preuves sont écrites à la main (par l'assistant, à relire). Les preuves sont :
- des affirmations des fiches validées par audit humain (fiche-v5), citées par identifiant et vérifiées par le
  code ;
- des mesures de J4 (série, mots-clés) et de J5 (tests historiques).
La synthèse de J3 n'est pas utilisée comme preuve : elle n'est pas validée.
"""

from datetime import date

from pydantic import BaseModel

from .models import MODELS

HIGH_RATIO = 1.27   # croissance annuelle minimale observée depuis 2022
LOW_RATIO = 1.0     # pas de croissance
FORBIDDEN = ("probabilit", "chance", "likely to happen", "certain", "will certainly", "sûrement", "assurément")


class Evidence(BaseModel):
    ref: str            # « W3039995705#11 » (fiche-v5) ou « mesure : ... »
    note: str           # ce que la preuve établit, et ce qu'elle n'établit pas


class Scenario(BaseModel):
    key: str
    label: str
    ratio_min: float | None   # croissance annuelle moyenne (part), bornes de la bande
    ratio_max: float | None
    hypotheses: list[str]
    evidence: list[Evidence]
    indicators: list[str]
    bands: dict[int, tuple[float | None, float | None]] = {}   # année -> (part min exclue, part max incluse)
    models_in_band: list[str] = []


SCENARIOS = [
    Scenario(
        key="haut", label="Haut : la croissance garde son rythme récent", ratio_min=HIGH_RATIO, ratio_max=None,
        hypotheses=[
            "La XAI continue de s'étendre aux domaines d'application, en particulier la santé.",
            "Les nouvelles familles de modèles (grands modèles de langue, transformeurs) créent de nouvelles "
            "questions d'explication.",
            "Les problèmes ouverts (évaluation des explications) continuent d'appeler des travaux.",
        ],
        evidence=[
            Evidence(ref="W3039995705#11", note="anticipation d'auteurs (2020) que la pertinence de la XAI augmente ; "
                     "une prévision d'auteurs, pas une mesure"),
            Evidence(ref="W4220941667#05", note="anticipation d'auteurs (2022) d'un rôle croissant de la XAI en "
                     "recherche scientifique ; prévision d'auteurs"),
            Evidence(ref="W4399433746#06", note="opinion (2024) : la recherche en imagerie médicale suit la "
                     "littérature XAI en santé"),
            Evidence(ref="W3123487819#04", note="résultat (2021) : la quantification de l'explicabilité reste un "
                     "défi ouvert"),
            Evidence(ref="mesure : keywords.json", note="parts en forte hausse entre 2018-2020 et 2025 : "
                     "« large language models » ×5,9, « transformer models » ×4,3 ; sujet « Artificial "
                     "Intelligence in Healthcare » ×4,3"),
            Evidence(ref="mesure : J5", note="aux coupures 2022 à 2024, la baseline et drift ont sous-estimé la part "
                     "5 fois sur 5"),
        ],
        indicators=[
            "Part {y1} supérieure à {lo1} (part {y0} × 1,27), puis part {y2} supérieure à {lo2}.",
            "La part du mot-clé « large language models » dans le corpus XAI continue d'augmenter en 2026.",
        ]),
    Scenario(
        key="central", label="Central : la croissance continue mais ralentit", ratio_min=LOW_RATIO,
        ratio_max=HIGH_RATIO,
        hypotheses=[
            "Le sujet mûrit : les méthodes (SHAP, Grad-CAM) deviennent des outils courants, cités dans des "
            "travaux d'application sans que la XAI soit leur sujet principal.",
            "Le vocabulaire général du domaine perd du poids au profit des noms de méthodes.",
            "Des efforts de normalisation regroupent les travaux sous des cadres plus larges.",
        ],
        evidence=[
            Evidence(ref="mesure : keywords.json", note="parts en recul entre 2018-2020 et 2025 : « explainability » "
                     "×0,18, « model-agnostic explanation » ×0,21 ; en hausse : « SHAP » ×4,9, « Grad-CAM » ×6,6"),
            Evidence(ref="W4385059984#12", note="opinion (2023) : l'article vise à aider la normalisation de "
                     "l'IA digne de confiance ; ne dit rien du volume de publications"),
            Evidence(ref="mesure : trends.json", note="la croissance annuelle de la part a baissé de 2,01 (2020) à "
                     "1,27 (2023), avant de remonter à 1,48 en 2025, année de rupture de couverture"),
            Evidence(ref="mesure : J5", note="drift, modèle de croissance linéaire, a la plus faible erreur "
                     "(15 %) aux coupures 2022 à 2024 ; il prévoit 3,36 % en 2027"),
        ],
        indicators=[
            "Part {y1} comprise entre {lo1} (exclu) et {hi1} (inclus), puis part {y2} entre {lo2} (exclu) et {hi2} (inclus).",
            "La part du mot-clé « explainability » continue de baisser.",
        ]),
    Scenario(
        key="bas", label="Bas : la part stagne ou recule", ratio_min=None, ratio_max=LOW_RATIO,
        hypotheses=[
            "Le terme « explainable AI » est remplacé par d'autres étiquettes (IA digne de confiance, IA "
            "responsable) et sort de la requête du pilote.",
            "La production en IA (dénominateur) grandit plus vite que la recherche en XAI, portée par les "
            "grands modèles de langue.",
            "Une partie de la hausse récente vient de la couverture de la source, et non de l'activité.",
        ],
        evidence=[
            Evidence(ref="W4385059984#12", note="opinion (2023) : normalisation de l'IA digne de confiance, cadre plus "
                     "large que la XAI"),
            Evidence(ref="W4386142022#07", note="opinion (2023) sur l'IA responsable, autre étiquette voisine ; "
                     "ne mesure aucun déplacement des publications"),
            Evidence(ref="mesure : trends.json", note="travaux en IA : 78 575 en 2024, 108 621 en 2025 (+38 %) ; "
                     "rupture de couverture de la source en 2025 (+16 % de travaux indexés)"),
            Evidence(ref="mesure : trends.json", note="2026, année incomplète : part provisoire de 2,18 %, sous les "
                     "2,64 % de 2025 ; non probant (indexation en cours)"),
        ],
        indicators=[
            "Part {y1} inférieure ou égale à {hi1} (niveau de {y0}), puis part {y2} inférieure ou égale à {hi2}.",
            "Les mots-clés « trustworthy AI » ou « responsible AI » gagnent du poids dans les travaux d'IA "
            "(indicateur non encore mesuré par le code).",
        ]),
]


def compute(last_year: int, last_share: float, years: list[int], shares: list[float], horizon: int = 2,
            made_on: date | None = None) -> dict:
    """Bandes de part par année et modèles de J4 qui tombent dans chaque bande."""
    import numpy as np

    preds = {m: f(np.array(shares), horizon) for m, f in MODELS.items()}
    out = []
    for s in SCENARIOS:
        sc = s.model_copy(deep=True)
        for k in range(1, horizon + 1):
            lo = None if sc.ratio_min is None else last_share * sc.ratio_min ** k
            hi = None if sc.ratio_max is None else last_share * sc.ratio_max ** k
            sc.bands[last_year + k] = (lo, hi)
        lo, hi = sc.bands[last_year + horizon]
        sc.models_in_band = [m for m, p in preds.items()
                             if (lo is None or p[-1] > lo) and (hi is None or p[-1] <= hi)]
        fmt = lambda v: "—" if v is None else f"{v * 100:.2f} %".replace(".", ",")  # noqa: E731
        values = {"y0": last_year}
        for k in (1, 2):
            if last_year + k in sc.bands:
                values |= {f"y{k}": last_year + k, f"lo{k}": fmt(sc.bands[last_year + k][0]),
                           f"hi{k}": fmt(sc.bands[last_year + k][1])}
        sc.indicators = [i.format(**values) if "{y1}" in i else i for i in sc.indicators]
        out.append(sc)
    return {"made_on": (made_on or date.today()).isoformat(), "base_year": last_year, "base_share": last_share,
            "horizon": horizon, "model_forecasts": {m: [float(v) for v in p] for m, p in preds.items()},
            "check_dates": {last_year + k: f"{last_year + k + 1}-07-01" for k in range(1, horizon + 1)},
            "scenarios": [s.model_dump() for s in out]}


def which(result: dict, year: int, share: float) -> str:
    """Scénario confirmé par une part mesurée (les autres sont réfutés pour cette année)."""
    for s in result["scenarios"]:
        lo, hi = s["bands"][year] if year in s["bands"] else s["bands"][str(year)]
        if (lo is None or share > lo) and (hi is None or share <= hi):
            return s["key"]
    raise ValueError("aucune bande ne couvre cette valeur")  # impossible si les bandes sont complètes


def check_evidence(claim_ids: set[str]) -> list[str]:
    """Identifiants d'affirmations cités en preuve mais absents des fiches de référence."""
    return [e.ref for s in SCENARIOS for e in s.evidence if not e.ref.startswith("mesure") and e.ref not in claim_ids]


def check_wording() -> list[str]:
    texts = [x for s in SCENARIOS for x in [s.label, *s.hypotheses, *s.indicators, *(e.note for e in s.evidence)]]
    return [t for t in texts if any(w in t.lower() for w in FORBIDDEN)]
