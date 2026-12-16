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
"""

from collections.abc import Callable

import numpy as np
from pydantic import BaseModel

MIN_HISTORY = 5
LOG_LINEAR_WINDOW = 5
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
        for beta in np.linspace(0.05, 1.0, 10):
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


def backtest(years: list[int], values: list[float], cutoffs: list[int], horizon: int,
             min_history: int = MIN_HISTORY) -> list[Backtest]:
    out = []
    series = dict(zip(years, values))
    for cutoff in cutoffs:
        hist = np.array([series[y] for y in years if y <= cutoff])
        if len(hist) < min_history:
            continue
        for name, model in MODELS.items():
            pred = model(hist, horizon)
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


def forecast(years: list[int], values: list[float], model: str, horizon: int,
             interval_cutoffs: list[int], coverage: float = 0.8, min_history: int = MIN_HISTORY) -> list[Forecast]:
    """Prévision + intervalle empirique (quantiles des erreurs relatives passées, à même horizon)."""
    y = np.array(values)
    if len(y) < min_history:
        raise ValueError(f"historique insuffisant ({len(y)} années, minimum {min_history}) : pas d'extrapolation")
    pred = MODELS[model](y, horizon)
    past = [r for r in backtest(years, values, interval_cutoffs, horizon, min_history) if r.model == model]
    out = []
    for k in range(horizon):
        errs = [(r.forecast - r.observed) / r.observed for r in past if r.horizon == k + 1]
        if len(errs) >= 2:
            lo_q, hi_q = np.quantile(errs, [(1 - coverage) / 2, 1 - (1 - coverage) / 2])
            low, high = float(pred[k] / (1 + hi_q)), float(pred[k] / (1 + lo_q))
        else:
            low = high = None
        out.append(Forecast(model=model, year=years[-1] + k + 1, value=float(pred[k]), low=low, high=high))
    return out


def choice_reason(chosen: str, beats: bool, model_years: list[int] | None, cutoffs: list[int]) -> str:
    """Raison du modèle retenu. Sans coupure possible, aucun modèle n'a été testé : on le dit, au lieu
    d'annoncer qu'aucun ne bat la baseline."""
    if beats:
        return f"{chosen} bat la baseline ({BASELINE}) sur les tests historiques"
    if not cutoffs:
        span = (f"{model_years[1] - model_years[0] + 1} années utilisables ({model_years[0]}-{model_years[1]})"
                if model_years else "trop peu d'années utilisables")
        return (f"historique trop court : {span}, il en faut au moins 6 pour tester un modèle sur le passé. "
                f"Aucun modèle n'a pu être testé : prévision = dernière valeur observée ({BASELINE}), "
                "sans extrapoler la croissance")
    return f"aucun modèle ne bat la baseline sur les tests historiques : prévision = baseline ({BASELINE})"
