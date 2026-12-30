"""Tests historiques de la procédure de prévision (J5 ; F17, T05). Protocole : docs/J5_protocole_backtesting.md.

À chaque coupure c, la procédure de J4 est rejouée avec les seules années ≤ c : choix du modèle par ses
propres tests internes (cibles ≤ c), baseline si aucun modèle ne la bat, prévision de c+1..c+h avec
l'intervalle empirique. On la compare à la baseline et aux modèles fixes, sur les mêmes cibles.
"""

from pydantic import BaseModel

from .models import BASELINE, MIN_HISTORY, MODELS, backtest, forecast, score


class Choice(BaseModel):
    cutoff: int
    history_years: int
    predictable: bool                 # garde-fou F14 respecté
    chosen_model: str | None = None
    reason: str
    internal_cutoffs: list[int] = []


class Prediction(BaseModel):
    method: str                       # "procedure", "baseline" ou nom du modèle fixe
    model: str
    cutoff: int
    horizon: int
    target_year: int
    forecast: float
    observed: float
    low: float | None = None
    high: float | None = None

    @property
    def rel_error(self) -> float:
        return abs(self.forecast - self.observed) / self.observed

    @property
    def in_interval(self) -> bool | None:
        return None if self.low is None else self.low <= self.observed <= self.high


def internal_cutoffs(hist_years: list[int], min_history: int) -> list[int]:
    """Coupures internes à la J4 : au moins `min_history` années avant, au moins une cible dans l'historique."""
    return [y for y in hist_years if hist_years[0] + min_history - 1 <= y <= hist_years[-1] - 1]


def replay(years: list[int], values: list[float], cutoff: int, horizon: int,
           min_history: int = MIN_HISTORY, *, current: bool = False) -> tuple[Choice, list[Prediction]]:
    series = dict(zip(years, values))
    hy = [y for y in years if y <= cutoff]
    hv = [series[y] for y in hy]
    targets = [cutoff + k for k in range(1, horizon + 1) if cutoff + k in series]
    if len(hy) < min_history:
        return Choice(cutoff=cutoff, history_years=len(hy), predictable=False,
                      reason=f"{len(hy)} années d'historique, minimum {min_history} (F14) : pas de prévision"), []
    inner = internal_cutoffs(hy, min_history)
    if current:
        from .strict import project
        if min_history != MIN_HISTORY:
            raise ValueError("La procédure actuelle utilise un minimum fixe de cinq années")
        result = project(tuple(hy), tuple(hv), horizon)
        choice = Choice(cutoff=cutoff, history_years=len(hy), predictable=True,
                        chosen_model=result["chosen_model"], reason=result["chosen_reason"],
                        internal_cutoffs=result.get("comparison_cutoffs", []))
        rows = [Prediction(method=method, model=f["model"], cutoff=cutoff, horizon=f["horizon"],
                           target_year=f["year"], forecast=f["value"], observed=series[f["year"]],
                           low=f["low"], high=f["high"])
                for method, key in (("procedure", "forecast"), ("baseline", "baseline_forecast"))
                for f in result[key] if f["year"] in targets]
        return choice, rows
    scores = score(backtest(hy, hv, inner, horizon, min_history)) if inner else []
    best = next((s for s in scores if s.beats_baseline), None)
    chosen = best.model if best else BASELINE
    reason = (f"{chosen} bat la baseline sur {best.n} prévisions internes" if best
              else "aucun test interne possible : baseline" if not scores
              else "aucun modèle ne bat la baseline en interne : baseline")
    choice = Choice(cutoff=cutoff, history_years=len(hy), predictable=True, chosen_model=chosen, reason=reason,
                    internal_cutoffs=inner)
    preds = []
    for method, model in [("procedure", chosen), ("baseline", BASELINE)] + [(m, m) for m in MODELS]:
        # min_errors=2 : protocole J5 tel qu'écrit avant le calcul (résultats publiés reproductibles)
        fc = forecast(hy, hv, model, horizon, interval_cutoffs=inner, min_history=min_history,
                      min_errors=2)
        for f in fc:
            if f.year in targets:
                preds.append(Prediction(method=method, model=model, cutoff=cutoff, horizon=f.year - cutoff,
                                        target_year=f.year, forecast=f.value, observed=series[f.year],
                                        low=f.low, high=f.high))
    return choice, preds


def evaluate_current(years: list[int], shares: list[float], horizon: int) -> list[dict]:
    from .strict import project
    return project(tuple(years), tuple(shares), horizon)["evaluation"]


class MethodScore(BaseModel):
    method: str
    n: int
    mape: float
    in_interval: int | None = None    # valeurs observées dans l'intervalle
    with_interval: int = 0


def summarize(preds: list[Prediction]) -> list[MethodScore]:
    out = []
    for m in dict.fromkeys(p.method for p in preds):
        ps = [p for p in preds if p.method == m]
        iv = [p for p in ps if p.in_interval is not None]
        out.append(MethodScore(method=m, n=len(ps), mape=sum(p.rel_error for p in ps) / len(ps),
                               in_interval=sum(p.in_interval for p in iv) if iv else None, with_interval=len(iv)))
    return out
