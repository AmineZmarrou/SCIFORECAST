"""Même séparation observations/prévisions pour le web et les exports, y compris les sessions archivées."""

from datetime import date


def _enrich_denominator(points: list[dict], partial: set[int]) -> tuple[list[dict], list[int]]:
    """Calcule la variation du dénominateur et la part sur `all` pour les séries déjà enregistrées."""
    from .series import DENOMINATOR_JUMP

    enriched, flagged = [], []
    prev_ai = None
    for p in points:
        counts = p.get("counts") or {}
        ai = counts.get("ai")
        all_c = counts.get("all")
        xai = counts.get("xai")
        denom_change = p.get("denominator_change")
        if denom_change is None and prev_ai and ai:
            denom_change = ai / prev_ai - 1
        is_partial = p["year"] in partial
        denom_break = bool(not is_partial and denom_change is not None and abs(denom_change) > DENOMINATOR_JUMP)
        if denom_break and "denominator_break" not in p:
            flagged.append(p["year"])
        share_all = p.get("share_all")
        if share_all is None and all_c and xai is not None:
            share_all = xai / all_c
        enriched.append({
            **p,
            "coverage_break": False if is_partial else p.get("coverage_break", False),
            "denominator_change": denom_change,
            "denominator_break": denom_break,
            "share_all": share_all,
        })
        prev_ai = ai or None
    return enriched, flagged


def published_trends(report: dict, today: date | None = None) -> dict:
    year = (today or date.today()).year
    series = report["series"]
    points = series["points"]
    if report.get("horizon") and points and report.get("policy") != "strict-v1":
        from .strict import from_points
        report = {**report, **from_points(points, report["horizon"])}
    partial = {p["year"] for p in points if not p["complete"]}
    # Les versions précédentes comparaient parfois une année partielle à une année entière.
    points, denom_years = _enrich_denominator(points, partial)
    notes = [n for n in series.get("notes", [])
             if not any(n.startswith(f"{y} : total OpenAlex") for y in partial)
             and not any(n.startswith(f"{y} : dénominateur de référence") for y in partial)]
    for y in denom_years:
        pt = next(p for p in points if p["year"] == y)
        notes.append(f"{y} : dénominateur de référence {pt['denominator_change']:+.0%} sur un an, "
                     "variation forte de la sous-discipline qui peut fausser la part.")
    if report.get("policy") == "strict-v1":
        complete = [p for p in points if p["complete"]]
        if complete and (complete[-1].get("coverage_break") or complete[-1].get("denominator_break")):
            notes.append("Changement de couverture sur la dernière année complète. La projection dépend de cette base fragile.")
        if points and points[-1]["year"] in partial and points[-1].get("comparison"):
            p = points[-1]
            ref = p["comparison"]
            if p["share"] is not None and ref["previous_total"]:
                previous = ref["previous_subject"] / ref["previous_total"]
                notes.append(f"Du 1er janvier au {ref['until']} : {p['share']:.2%} contre {previous:.2%} "
                             f"sur la même période au {ref['previous_until']}. Les chiffres restent provisoires.")
    result = {**report, "series": {**series, "points": points, "notes": notes}}
    # Préserver l'horizon réel du modèle et ses intervalles. Ne jamais décaler les dates.
    for key in ("forecast", "baseline_forecast"):
        result[key] = [f for f in report.get(key, []) if f["year"] > year and f["year"] not in partial]
    if report.get("policy") == "strict-v1" and result.get("forecast"):
        models_used = list(dict.fromkeys(f.get("model") for f in result["forecast"] if f.get("model")))
        if len(models_used) > 1:
            notes.append("Les horizons utilisent des modèles différents ("
                         + ", ".join(f"{f['year']} : {f['model']}" for f in result["forecast"])
                         + ") ; la courbe relie ces estimations séparées.")
        complete = [p for p in points if p["complete"] and p.get("share") not in (None, 0)]
        if complete:
            base_share = complete[-1]["share"]
            extreme = [f for f in result["forecast"]
                       if f["value"] > base_share * 2.0 or f["value"] < base_share * 0.5]
            if extreme:
                detail = ", ".join(f"{f['year']} : {f['value']:.2%} ({f['value'] / base_share:.1f}×)" for f in extreme)
                notes.append(f"Extrapolation marquée par rapport à {complete[-1]['year']} ({base_share:.2%}) : {detail}. "
                             "L'intervalle additif a été estimé sur des niveaux passés possiblement plus faibles.")
    return result
