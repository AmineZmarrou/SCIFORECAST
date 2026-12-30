"""Prévision statistique de la part annuelle (module 7, partie quantitative ; F14).

Modèles (numpy seul, pas de dépendance lourde) :
- `naive`      : dernière valeur observée (baseline imposée par F14) ;
- `drift`      : marche aléatoire avec dérive (pente moyenne de l'historique) ;
- `log_linear` : tendance exponentielle ajustée sur les K dernières années (régression sur le logarithme) ;
- `holt_damped`: lissage exponentiel de Holt à tendance amortie, sur le logarithme (paramètres choisis
                 par minimisation de l'erreur à un pas sur l'historique).

Évaluation à origine glissante : pour chaque date de coupure, on ne garde que les années ≤ coupure, on
prévoit les `horizon` années suivantes et on compare aux valeurs observées. Erreur : MAE et erreur relative
moyenne absolue (MAPE). Un modèle n'est retenu que s'il bat la baseline ; sinon on le dit (F14, définition de
terminé : « conserver le résultat négatif »).

Intervalle d'incertitude : quantiles empiriques des erreurs relatives des prévisions passées à même horizon
(origine glissante sur l'historique), appliqués à la prévision. Pas de probabilité annoncée au-delà.

Garde-fou : pas de prévision avec moins de MIN_HISTORY années complètes (F14).

Règles ajoutées après vérification sur les sessions réelles (2026-12-29) :
- un modèle ne remplace la baseline que s'il la bat sur au moins MIN_TESTS prévisions testées (une seule
  prévision ne suffit pas : J5 a montré qu'un tel choix fait pire que la baseline) ;
- le choix se fait sur les RECENT_CUTOFFS coupures les plus récentes : il reflète la dynamique actuelle du
  sujet (un plateau récent, par exemple) plutôt qu'une croissance passée ;
- une part reste entre 0 et 1 : les prévisions et les intervalles sont bornés ;
- l'intervalle demande au moins MIN_INTERVAL_ERRORS erreurs passées au même horizon (avec 2, les quantiles à
  10 et 90 % sont le minimum et le maximum : J5 l'a trouvé beaucoup trop étroit) ; il contient toujours la
  prévision, et quand toutes les erreurs passées vont dans le même sens, ce biais est signalé.
"""

from collections.abc import Callable

import numpy as np
from pydantic import BaseModel

MIN_HISTORY = 5
LOG_LINEAR_WINDOW = 5
MIN_TESTS = 3             # prévisions testées pour qu'un modèle remplace la baseline
RECENT_CUTOFFS = 4        # coupures les plus récentes utilisées pour choisir le modèle
MIN_INTERVAL_ERRORS = 3   # erreurs passées au même horizon pour estimer un intervalle
Model = Callable[[np.ndarray, int], np.ndarray]


def naive(y: np.ndarray, h: int) -> np.ndarray:
    return np.repeat(y[-1], h)


def drift(y: np.ndarray, h: int) -> np.ndarray:
    slope = (y[-1] - y[0]) / (len(y) - 1)
    return y[-1] + slope * np.arange(1, h + 1)


def log_linear(y: np.ndarray, h: int) -> np.ndarray:
    w = y[-LOG_LINEAR_WINDOW:]
    x = np.arange(len(w))
    b, a = np.polyfit(x, np.log(w), 1)
    return np.exp(a + b * (len(w) - 1 + np.arange(1, h + 1)))


def _holt_fit(ly: np.ndarray, alpha: float, beta: float, phi: float) -> tuple[float, float, float]:
    level, trend, sse = ly[0], ly[1] - ly[0], 0.0
    for t in range(1, len(ly)):
        pred = level + phi * trend
        sse += (ly[t] - pred) ** 2
        new_level = alpha * ly[t] + (1 - alpha) * pred
        trend = beta * (new_level - level) + (1 - beta) * phi * trend
        level = new_level
    return level, trend, sse


def holt_damped(y: np.ndarray, h: int) -> np.ndarray:
    ly = np.log(y)
    best = None
    for alpha in np.linspace(0.1, 1.0, 10):
        # beta plafonné à 0,5 pour éviter de sur-ajuster la pente sur des historiques courts/bruités
        for beta in np.linspace(0.05, 0.5, 10):
            for phi in (0.8, 0.9, 0.98):
                level, trend, sse = _holt_fit(ly, alpha, beta, phi)
                if best is None or sse < best[0]:
                    best = (sse, level, trend, phi)
    _, level, trend, phi = best
    steps = np.cumsum(phi ** np.arange(1, h + 1))
    return np.exp(level + steps * trend)


MODELS: dict[str, Model] = {"naive": naive, "drift": drift, "log_linear": log_linear, "holt_damped": holt_damped}
BASELINE = "naive"


class Backtest(BaseModel):
    model: str
    cutoff: int
    horizon: int
    target_year: int
    forecast: float
    observed: float

    @property
    def abs_error(self) -> float:
        return abs(self.forecast - self.observed)

    @property
    def rel_error(self) -> float:
        return abs(self.forecast - self.observed) / self.observed


class ModelScore(BaseModel):
    model: str
    n: int
    mae: float
    mape: float
    beats_baseline: bool


class Forecast(BaseModel):
    model: str
    year: int
    value: float
    low: float | None
    high: float | None
    # « under » : les prévisions passées de ce modèle ont toutes sous-estimé ; « over » : toutes surestimé.
    bias: str | None = None


def backtest(years: list[int], values: list[float], cutoffs: list[int], horizon: int,
             min_history: int = MIN_HISTORY, upper: float | None = None) -> list[Backtest]:
    """`upper=1.0` pour une part : les prévisions sont bornées à [0, upper] (sans borne haute sinon)."""
    out = []
    series = dict(zip(years, values))
    for cutoff in cutoffs:
        hist = np.array([series[y] for y in years if y <= cutoff])
        if len(hist) < min_history:
            continue
        for name, model in MODELS.items():
            with np.errstate(all="ignore"):
                pred = _bounded(model(hist, horizon), upper)
            if not np.all(np.isfinite(pred)):
                continue  # modèle sur logarithme et part nulle dans l'historique : non applicable
            for k in range(horizon):
                target = cutoff + k + 1
                if target in series:
                    out.append(Backtest(model=name, cutoff=cutoff, horizon=k + 1, target_year=target,
                                        forecast=float(pred[k]), observed=float(series[target])))
    return out


def score(results: list[Backtest]) -> list[ModelScore]:
    by = {}
    for r in results:
        by.setdefault(r.model, []).append(r)
    base = by.get(BASELINE, [])
    base_mae = float(np.mean([r.abs_error for r in base])) if base else None
    scores = []
    for name, rs in by.items():
        mae = float(np.mean([r.abs_error for r in rs]))
        scores.append(ModelScore(model=name, n=len(rs), mae=mae, mape=float(np.mean([r.rel_error for r in rs])),
                                 beats_baseline=bool(base_mae is not None and name != BASELINE and mae < base_mae)))
    return sorted(scores, key=lambda s: s.mae)


def _bounded(pred: np.ndarray, upper: float | None) -> np.ndarray:
    """Pas de valeur négative (la dérive d'un sujet en recul passerait sinon sous zéro) ; une part reste ≤ 1."""
    return np.clip(pred, 0.0, upper)


def forecast(years: list[int], values: list[float], model: str, horizon: int,
             interval_cutoffs: list[int], coverage: float = 0.8, min_history: int = MIN_HISTORY,
             min_errors: int = MIN_INTERVAL_ERRORS, upper: float | None = None) -> list[Forecast]:
    """Prévision + intervalle empirique (quantiles des erreurs relatives passées, à même horizon).
    `min_errors=2` reproduit le protocole J5 (docs/J5_protocole_backtesting.md)."""
    y = np.array(values)
    if len(y) < min_history:
        raise ValueError(f"historique insuffisant ({len(y)} années, minimum {min_history}) : pas d'extrapolation")
    with np.errstate(all="ignore"):
        pred = _bounded(MODELS[model](y, horizon), upper)
    if not np.all(np.isfinite(pred)):
        raise ValueError(f"modèle {model} non applicable à cette série (part nulle)")
    past = [r for r in backtest(years, values, interval_cutoffs, horizon, min_history, upper) if r.model == model]
    cap = upper if upper is not None else float("inf")
    out = []
    for k in range(horizon):
        errs = [(r.forecast - r.observed) / r.observed for r in past if r.horizon == k + 1 and r.observed > 0]
        low = high = bias = None
        if len(errs) >= max(2, min_errors):
            lo_q, hi_q = np.quantile(errs, [(1 - coverage) / 2, 1 - (1 - coverage) / 2])
            # observé = prévu / (1 + erreur relative) ; une erreur de -100 % (prévision nulle) n'a pas de borne
            low = float(pred[k] / (1 + hi_q)) if 1 + hi_q > 0 else None
            high = float(pred[k] / (1 + lo_q)) if 1 + lo_q > 0 else cap
            if low is not None:
                # L'intervalle contient toujours la prévision ; un biais systématique est signalé à part.
                low, high = min(low, float(pred[k])), min(cap, max(high, float(pred[k])))
            bias = "under" if all(e < 0 for e in errs) else "over" if all(e > 0 for e in errs) else None
        out.append(Forecast(model=model, year=years[-1] + k + 1, value=float(pred[k]), low=low, high=high, bias=bias))
    return out


def select_model(scores: list["ModelScore"], min_tests: int = MIN_TESTS) -> tuple[str, "ModelScore | None",
                                                                                   "ModelScore | None"]:
    """(modèle retenu, score qui le justifie, meilleur candidat écarté faute de tests)."""
    best = next((s for s in scores if s.beats_baseline and s.n >= min_tests), None)
    weak = next((s for s in scores if s.beats_baseline and s.n < min_tests), None) if best is None else None
    return (best.model if best else BASELINE), best, weak


def choice_reason(chosen: str | None, beats: bool, model_years: list[int] | None, cutoffs: list[int],
                  weak: "ModelScore | None" = None) -> str:
    """Raison du modèle retenu. Sans coupure possible, aucun modèle n'a été testé : on le dit, au lieu
    d'annoncer qu'aucun ne bat la baseline. `chosen` None : historique trop court pour toute prévision (F14)."""
    if chosen is None:
        span = (f"{model_years[1] - model_years[0] + 1} année(s) utilisable(s) ({model_years[0]}-{model_years[1]})"
                if model_years else "aucune année utilisable")
        return (f"historique trop court : {span}, il en faut au moins {MIN_HISTORY} pour une prévision. "
                "Aucune prévision n'est faite (pas d'extrapolation, F14)")
    if beats:
        return f"{chosen} bat la baseline ({BASELINE}) sur les tests historiques"
    if weak is not None:
        return (f"{weak.model} bat la baseline, mais sur {weak.n} prévision(s) testée(s) seulement : il en faut au "
                f"moins {MIN_TESTS} pour le préférer. Prévision = dernière valeur observée ({BASELINE})")
    if not cutoffs:
        span = (f"{model_years[1] - model_years[0] + 1} années utilisables ({model_years[0]}-{model_years[1]})"
                if model_years else "trop peu d'années utilisables")
        return (f"historique trop court : {span}, il en faut au moins 6 pour tester un modèle sur le passé. "
                f"Aucun modèle n'a pu être testé : prévision = dernière valeur observée ({BASELINE}), "
                "sans extrapoler la croissance")
    return f"aucun modèle ne bat la baseline sur les tests historiques : prévision = baseline ({BASELINE})"
