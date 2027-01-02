"""Sélection chronologique à horizon fixe, sans accès aux observations futures."""
from functools import lru_cache
from math import ceil, isfinite

import numpy as np

from .models import BASELINE, MIN_HISTORY, MODELS, RECENT_CUTOFFS, backtest

MIN_GAIN = .10
MIN_ERRORS = 8


def choose(rows, available):
    """Comparer chaque modèle à la référence sur exactement les mêmes dates."""
    ref = {r.target_year: r for r in rows if r.model == BASELINE}
    dates = sorted(ref)[-RECENT_CUTOFFS:]
    scores = []
    if not dates:
        return BASELINE, scores
    baseline = sum(ref[d].abs_error for d in dates) / len(dates)
    for model in available:
        observations = {r.target_year: r for r in rows if r.model == model}
        if not all(d in observations for d in dates):
            continue
        errors = [observations[d].abs_error for d in dates]
        mae = sum(errors) / len(errors)
        wins = sum(e < ref[d].abs_error for d, e in zip(dates, errors))
        eligible = (len(dates) == RECENT_CUTOFFS and baseline > 0 and mae <= baseline * (1 - MIN_GAIN)
                    and wins * 2 > len(dates))
        relative = [observations[d].rel_error for d in dates if observations[d].observed > 0]
        scores.append(dict(model=model, mae=mae, n=len(errors), wins=wins,
                           mape=sum(relative)/len(relative) if relative else None,
                           beats_baseline=mae < baseline, eligible=eligible))
    scores.sort(key=lambda s: s["mae"])
    eligible = [s for s in scores if s["eligible"]]
    if not eligible:
        return BASELINE, scores
    best_mae = eligible[0]["mae"]
    # Départage les quasi-ex æquo (écart relatif ≤ 1 % de la MAE) par nombre de victoires puis MAPE.
    near = [s for s in eligible if s["mae"] <= best_mae * 1.01]
    near.sort(key=lambda s: (-s["wins"], s["mape"] if s["mape"] is not None else float("inf"), s["mae"]))
    return near[0]["model"], scores


def interval(value, errors):
    # Erreurs de la procédure entière, obtenues avant la cible considérée.
    if len(errors) < MIN_ERRORS:
        return None, None
    radius = sorted(map(abs, errors))[ceil(.8 * (len(errors) + 1)) - 1]
    return max(0., value - radius), min(1., value + radius)


@lru_cache(maxsize=64)
def project(years: tuple[int, ...], shares: tuple[float, ...], horizon: int) -> dict:
    if len(years) != len(shares) or horizon < 1 or any(not 0 <= v <= 1 for v in shares):
        raise ValueError("Série de parts ou horizon invalide")
    if any(b != a + 1 for a, b in zip(years, years[1:])):
        raise ValueError("Années non consécutives")
    result = dict(policy="strict-v1", forecast=[], baseline_forecast=[], evaluation=[], scores=[], by_horizon={},
                  chosen_model=None, chosen_reason=f"Aucune prévision : il faut au moins {MIN_HISTORY} années "
                  "complètes consécutives exploitables, avec au moins 20 publications au départ.",
                  cutoffs=[], backtests=[], horizon=horizon)
    if len(years) < MIN_HISTORY:
        return result
    origins = list(years[MIN_HISTORY - 1:-1])
    rows = backtest(list(years), list(shares), origins, horizon, upper=1.)
    result.update(model_years=[years[0], years[-1]], cutoffs=origins[-RECENT_CUTOFFS:],
                  backtests=[r.model_dump() for r in rows])
    with np.errstate(all="ignore"):
        candidates = {name: fn(np.array(shares), horizon) for name, fn in MODELS.items()}
    for h in range(1, horizon + 1):
        same = [r for r in rows if r.horizon == h]
        errors = {"procedure": [], "baseline": []}
        hits = {method: [] for method in errors}
        for cutoff in origins:
            targets = {r.model: r for r in same if r.cutoff == cutoff}
            if BASELINE not in targets:
                continue
            # À la date c, une erreur n'est connue que si sa cible est déjà observée.
            selected, _ = choose([r for r in same if r.target_year <= cutoff], targets)
            for method, model in (("procedure", selected), ("baseline", BASELINE)):
                row = targets[model]
                low, high = interval(row.forecast, errors[method])
                if low is not None:
                    hits[method].append(low <= row.observed <= high)
                errors[method].append(row.forecast - row.observed)
        for method, values in errors.items():
            n = len(values)
            if n:
                result["evaluation"].append(dict(method=method, horizon=h, n=n, bias=sum(values)/n,
                    mae=sum(map(abs, values))/n, with_interval=len(hits[method]), in_interval=sum(hits[method])))
        available = {m: float(np.clip(v[h-1], 0, 1)) for m, v in candidates.items() if isfinite(v[h-1])}
        chosen, scores = choose(same, available)
        for key, model, method in (("forecast", chosen, "procedure"), ("baseline_forecast", BASELINE, "baseline")):
            value = available[model]
            low, high = interval(value, errors[method])
            result[key].append(dict(model=model, year=years[-1] + h, value=value, low=low, high=high,
                                    bias=None, horizon=h, error_count=len(errors[method])))
        reason = (f"À {h} an(s), {chosen} réduit l’erreur absolue moyenne d’au moins 10 % et gagne sur "
                  "la majorité des quatre dernières dates." if chosen != BASELINE else
                  f"À {h} an(s), aucun candidat ne satisfait les critères sur quatre dates. "
                  f"La référence reprend la dernière part complète ({years[-1]}).")
        cutoffs_h = sorted({r.cutoff for r in same})[-RECENT_CUTOFFS:]
        result["by_horizon"][str(h)] = dict(
            horizon=h, chosen_model=chosen, chosen_reason=reason, scores=scores, comparison_cutoffs=cutoffs_h,
        )
        result.update(chosen_model=chosen, chosen_reason=reason, scores=scores, comparison_cutoffs=cutoffs_h)
    return result


def from_points(points, horizon):
    # Ne pas comprimer un trou dans la série en deux années consécutives.
    years, values = [], []
    for p in points:
        if not p["complete"]:
            continue
        counts = p["counts"]
        num, den = counts["xai_in_ai"], counts["ai"]
        if not (0 <= num <= den and den > 0) or p["share"] is None:
            years, values = [], []
            continue
        if years and years[-1] + 1 != p["year"]:
            years, values = [], []
        if not years and num < 20:
            continue
        years.append(p["year"])
        values.append(num / den)
    return project(tuple(years), tuple(values), horizon)
