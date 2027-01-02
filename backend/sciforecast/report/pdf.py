"""Rapport final exportable en PDF (cahier des charges, « Rapport final » ; NF09).

Contenu : paramètres de recherche, sources interrogées, corpus retenu et exclusions, fiches par article, thèmes,
points partagés et divergences, tendances, scénarios, hypothèses, limites, bibliographie et date de génération.

Règles :
- chaque partie porte son statut de validation (VALIDATION) : une partie non auditée est signalée comme telle ;
- tout texte venant des articles, du LLM ou d'OpenAlex est échappé avant d'entrer dans le HTML (NF08) ;
- les citations sont tronquées (NF02 : limiter la reproduction des textes) ;
- une partie absente (synthèse ou prévision pas encore produite) est annoncée, pas omise en silence.
PDF produit avec PyMuPDF (HTML -> PDF), déjà utilisé pour l'extraction : aucune dépendance supplémentaire.
"""

import io
import json
import re
from datetime import datetime, timezone
from html import escape
from pathlib import Path

import pymupdf

from ..models import session_expression

SESSION_RE = re.compile(r"^\d{8}T\d{6}Z-[0-9a-f]{6}$")
QUOTE_MAX = 220
FIELDS = [("objective", "Objectif"), ("method", "Méthode"), ("data_context", "Données / contexte"),
          ("results", "Résultats"), ("limitations", "Limites"), ("perspectives", "Perspectives")]
KIND = {"result": "résultat", "opinion": "opinion", "prediction": "prédiction", "description": "description"}
ACCESS = {"full_text": "texte intégral", "abstract_only": "résumé seul", "metadata_only": "métadonnées seules",
          "retrieval_failed": "échec de récupération"}

# Statut des versions, tel qu'établi par les audits humains (docs/J2_rapport.md, docs/J3/J3_*). Mis à jour à la main
# après chaque audit ; une version absente de cette table est « non auditée ».
VALIDATION = {
    "fiche-v4": "validée par audit humain (T02 : 38/40, 95 %)",
    "fiche-v5": "validée : fiche-v4 (T02 95 %) complétée, audit de contrôle des affirmations ajoutées 20/20",
    "synthesis-v1": "non validée (run 1 : base de référence, T03 non atteint)",
    "synthesis-v2": "non validée : T03 non atteint (couverture 14/20)",
    "synthesis-v3": ("non validée : T03 non atteint (run 3 : 19/20 articles cités ; fidélité 12/20, seuil 18 ; "
                     "omissions 3 relations sur 5 ; relecture assistée par IA, non aveugle)"),
    "synthesis-v4": ("non validée : T03 non atteint. Pilote, run 4 : 20/20 articles cités, fidélité 16/20 (relecture "
                     "par IA), aucune divergence conservée. Second corpus (federated learning) : 20/27 articles cités, "
                     "fidélité 15/20 pour un seuil de 18 (relecture humaine sans IA)"),
    "synthesis-v6": "contrôles automatiques sur les résumés et leurs citations",
    "synthesis-v5": ("non validée : T03 non atteint (dernier essai, GNN et médicaments : 23/26 articles cités, "
                     "fidélité 17/20 pour un seuil de 18, relecture humaine ; aucun point partagé ni relation conservé)"),
}

CSS = """
body { font-family: sans-serif; font-size: 9.5pt; line-height: 1.35; color: #1d2430; }
h1 { font-size: 18pt; margin: 0 0 4pt 0; }
h2 { font-size: 13pt; margin: 16pt 0 5pt 0; color: #1f4e9c; }
h3 { font-size: 10.5pt; margin: 10pt 0 3pt 0; }
p { margin: 2pt 0 4pt 0; }
table { border-collapse: collapse; width: 100%; margin: 4pt 0 6pt 0; }
th, td { border: 0.5pt solid #b8c0cc; padding: 2pt 4pt; font-size: 8.5pt; text-align: left; }
th { font-weight: bold; }
.muted { color: #5d6675; font-size: 8.5pt; }
.status { color: #9a6200; font-size: 9pt; }
.quote { color: #5d6675; font-size: 8.5pt; margin-left: 10pt; }
.ref { color: #5d6675; font-size: 8pt; }
li { margin-bottom: 2pt; }
"""


def e(x) -> str:
    return escape("" if x is None else str(x))


def status_of(version: str | None) -> str:
    return VALIDATION.get(version or "", "non auditée")


def _read(path: Path):
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def load_inputs(data_dir: Path, session_id: str, fiches_version: str) -> dict:
    """Charge ce qui existe pour la session. Les parties absentes valent None."""
    if not SESSION_RE.match(session_id):
        raise ValueError("identifiant de session invalide")
    corpus = data_dir / "corpus" / session_id
    session = _read(corpus / "session.json")
    if session is None:
        raise FileNotFoundError("session introuvable")
    fiches_dir = data_dir / "fiches" / session_id / fiches_version
    fiches = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(fiches_dir.glob("*.json"))] \
        if fiches_dir.is_dir() else []
    own = data_dir / "trends" / session_id  # tendances propres à la session (étape « Tendances » de l'API)
    trends_dir = own if (own / "trends.json").is_file() else data_dir / "trends"
    trends = _read(trends_dir / "trends.json")
    if trends:
        from ..trends.presentation import published_trends
        trends = published_trends(trends)
    if trends and trends.get("series", {}).get("query") != session_expression(session["filters"]):
        trends = {**trends, "_other_query": True}
    profile = _read(trends_dir / "profile.json")
    return {
        "session": session,
        "papers": _read(corpus / "papers.json") or [],
        "exclusions": _read(corpus / "exclusions.json") or [],
        "duplicates": _read(corpus / "duplicates.json") or [],
        "fiches": fiches, "fiches_version": fiches_version if fiches else None,
        "synthesis": _read(data_dir / "synthesis" / session_id / "synthesis.json"),
        "coverage": _read(data_dir / "synthesis" / session_id / "coverage.json"),
        "trends": trends,
        "keywords": _read(trends_dir / "keywords.json"),
        "trend_profile": profile,
        "networks": _read(data_dir / "trends" / session_id / "networks.json"),
        "verification": _read(data_dir / "verification" / session_id / "verification.json"),
        # scénarios écrits à la main pour le pilote : seulement avec les tendances du pilote
        "scenarios": _read(data_dir / "trends" / "scenarios.json") if trends_dir != own else None,
    }


# --- sections ------------------------------------------------------------------------

def _parameters(s: dict) -> str:
    f = s["filters"]
    if s.get("rules_version", 1) >= 2:
        criteria = [("Mots-clés", ", ".join(f.get("keywords") or []) or "aucun"),
                    ("Critères obligatoires", "résumé valide et au moins 1 citation ; analyse sur les résumés"),
                    ("Classement", "citations décroissantes, puis le plus récent"),
                    ("Citations minimum", max(1, f.get("min_citations") or 0))]
    else:
        criteria = [("Accès demandé", f.get("access")),
                    ("Citations minimum", f.get("min_citations") or "aucun seuil")]
    rows = [("Requête", f["query"]), ("Période", f"{f['year_start']}–{f['year_end']}"),
            ("Types", ", ".join(f.get("types") or [])), ("Langues", ", ".join(f.get("languages") or [])), *criteria,
            ("Articles maximum", f.get("max_results")), ("Source interrogée", s.get("source")),
            ("Filtre exact envoyé", s.get("request_filter")), ("Paramètres supplémentaires",
             ", ".join(f"{k}={v}" for k, v in (s.get("request_params") or {}).items()) or "aucun"),
            ("Date de collecte", s.get("started_at")), ("Statut de la collecte", s.get("status"))]
    out = "<h2>1. Paramètres et sources</h2><table>" + "".join(f"<tr><th>{e(k)}</th><td>{e(v)}</td></tr>" for k, v in rows)
    out += "</table>"
    if s.get("errors"):
        out += "<p class='status'>Incidents de collecte : " + e(" ; ".join(s["errors"])) + "</p>"
    return out


def _corpus(d: dict) -> str:
    st = d["session"]["stats"]
    acc = st.get("by_access_status") or {}
    out = "<h2>2. Corpus retenu et exclusions</h2>"
    out += (f"<p>{e(st.get('source_total_count'))} travaux correspondent au filtre dans la source ; "
            f"{e(st.get('raw_records'))} lus, <b>{e(st.get('retained'))} retenus</b>, "
            f"{e(st.get('duplicates'))} doublons retirés, {e(st.get('excluded'))} exclus.</p>")
    out += "<table><tr><th>Accès au contenu</th><th>Articles</th></tr>" + "".join(
        f"<tr><td>{e(ACCESS.get(k, k))}</td><td>{e(v)}</td></tr>" for k, v in acc.items()) + "</table>"
    if d["exclusions"]:
        out += "<h3>Exclusions</h3><ul>" + "".join(
            f"<li>{e(x.get('openalex_id'))} : {e(x.get('reason'))}</li>" for x in d["exclusions"][:40]) + "</ul>"
    if d["duplicates"]:
        out += "<h3>Doublons</h3><ul>" + "".join(
            f"<li>{e(x['removed_id'])} → {e(x['kept_id'])} ({e(x['reason'])})</li>" for x in d["duplicates"]) + "</ul>"
    return out + _verification(d)


def _verification(d: dict) -> str:
    v = d.get("verification")
    out = "<h3>Contrôle des preuves (F16)</h3>"
    if not v:
        return out + "<p class='status'>Contrôle non lancé (python -m sciforecast.cli verify).</p>"
    refs = v["references"]["counts"]
    out += ("<p>Références contrôlées auprès de Crossref et doi.org : "
            + e(" ; ".join(f"{k} {n}" for k, n in refs.items())) + ".</p>")
    odd = [r for r in v["references"]["items"] if r["status"] in ("métadonnées différentes", "introuvable", "erreur")]
    if odd:
        out += "<ul>" + "".join(f"<li>{e(r['openalex_id'])} ({e(r['doi'])}) : {e(r['status'])} — {e(r['detail'])}</li>"
                                for r in odd) + "</ul>"
    out += (f"<p>Rétractations ou avis graves : {len(v['retractions'])}"
            + (f" ({e(', '.join(v['retractions']))})" if v["retractions"] else "") + ".</p>")
    sup = v["support"]["counts"]
    out += (f"<p>Soutien textuel des affirmations ({e(v['fiches_version'])}), revérifié par le code : "
            + e(" ; ".join(f"{k} {n}" for k, n in sup.items())) + ". Identifiants de la synthèse sans affirmation : "
            + e(", ".join(v["synthesis_unknown_ids"]) or "aucun") + ".</p>")
    return out


def _claim_html(c: dict) -> str:
    quotes = "".join(f"<p class='quote'>« {e(q[:QUOTE_MAX])}{'…' if len(q) > QUOTE_MAX else ''} »</p>"
                     for q in c.get("quotes") or [])
    return (f"<li>{e(c.get('statement'))} <span class='ref'>[{e(KIND.get(c.get('kind'), c.get('kind')))} ; "
            f"{e(', '.join(c.get('chunk_ids') or []))}]</span>{quotes}</li>")


def _fiches(d: dict) -> str:
    out = "<h2>7. Fiches par article</h2>"
    if not d["fiches"]:
        return out + "<p class='status'>Aucune fiche n'a été produite pour cette session.</p>"
    out += (f"<p class='status'>Version {e(d['fiches_version'])} : {e(status_of(d['fiches_version']))}.</p>"
            f"<p class='muted'>{len(d['fiches'])} fiche(s). Chaque affirmation cite des passages retrouvés dans le texte "
            "source par le code ; « non disponible » signale un champ absent des fragments analysés.</p>")
    for f in d["fiches"]:
        c = f.get("content") or {}
        out += (f"<h3>{e(f.get('title'))} ({e(f.get('year'))})</h3>"
                f"<p class='muted'>{e(', '.join((f.get('authors') or [])[:5]))}{' et al.' if len(f.get('authors') or []) > 5 else ''}"
                f" · DOI {e(f.get('doi') or 'non disponible')} · contenu analysé : {e(f.get('content_level'))}</p>")
        review = {"done": "effectuée", "failed": "échec", "not_run": "non effectuée"}
        out += f"<p>Relecture indépendante : {review.get(f.get('critic_status'), 'non confirmée')}.</p>"
        if f.get("warning"):
            out += f"<p class='status'>{e(f['warning'])}</p>"
        for key, label in FIELDS:
            items = c.get(key)
            items = [items] if isinstance(items, dict) else (items or [])
            out += f"<p><b>{e(label)} :</b>" + (" non disponible</p>" if not items else
                                               "</p><ul>" + "".join(_claim_html(x) for x in items) + "</ul>")
    return out


def _relation_html(r: dict) -> str:
    label = "Contradiction" if r.get("kind") == "contradiction" else "Nuance"
    return (f"<li><b>{label} : {e(r.get('topic'))}</b> — côté A {e(', '.join(r.get('side_a') or []))} ; "
            f"côté B {e(', '.join(r.get('side_b') or []))}. {e(r.get('explanation'))} "
            f"<i>Conditions de comparabilité :</i> {e(r.get('conditions') or 'non précisées')}.</li>")


def _synthesis(d: dict) -> str:
    out = "<h2>3. Synthèse : thèmes, points partagés et divergences</h2>"
    s = d["synthesis"]
    if not s:
        return out + "<p class='status'>La synthèse n'a pas encore été produite pour cette session.</p>"
    if s.get("selected_paper_ids"):
        out += (f"<p>Synthèse des <b>{len(s['selected_paper_ids'])} articles sélectionnés</b> : "
                f"{e(', '.join(s['selected_paper_ids']))}.</p>")
    out += (f"<p class='status'>Version {e(s.get('version'))} : {e(status_of(s.get('version')))}.</p>"
            "<p class='muted'>Le nombre d'articles qui soutiennent un point mesure l'attention qu'il reçoit dans ce "
            "corpus, pas un consensus scientifique. Une « opinion » est un jugement d'auteurs, pas un résultat. "
            "Identifiants entre crochets : affirmations des fiches (article#rang).</p>")
    if d["coverage"]:
        cited = sum(r["status"] == "cité" for r in d["coverage"])
        out += f"<p>Articles cités dans la synthèse : <b>{cited} sur {len(d['coverage'])}</b>.</p>"
    for i, t in enumerate(s.get("themes") or [], start=1):
        th = t["theme"]
        out += (f"<h3>3.{i} {e(th['label'])}</h3><p class='muted'>{e(th.get('definition'))} — {e(t.get('n_papers'))} "
                f"articles ; {e(', '.join(f'{v} {KIND.get(k, k)}' for k, v in (t.get('evidence') or {}).items()))}</p>")
        for key, label in (("summary", "Synthèse"), ("shared_points", "Points partagés"), ("gaps", "Lacunes"),
                           ("contributions", "Autres apports d'articles")):
            if t.get(key):
                out += f"<p><b>{label}</b></p><ul>" + "".join(
                    f"<li>{e(x['text'])} <span class='ref'>[{e(', '.join(x['claim_ids']))}]</span></li>" for x in t[key]) + "</ul>"
        if t.get("relations"):
            out += "<p><b>Divergences et nuances</b></p><ul>" + "".join(_relation_html(r) for r in t["relations"]) + "</ul>"
    if s.get("cross_relations"):
        out += "<h3>Tensions entre thèmes</h3><ul>" + "".join(_relation_html(r) for r in s["cross_relations"]) + "</ul>"
    return out


def _trends(d: dict) -> str:
    out = "<h2>4. Tendances et prévision</h2>"
    t = d["trends"]
    if not t:
        return out + "<p class='status'>Les tendances n'ont pas encore été calculées.</p>" + _networks(d)
    if t.get("_other_query"):
        return out + "<p class='status'>Les tendances de cette étude ne sont pas disponibles.</p>" + _networks(d)
    pts = [p for p in t["series"]["points"] if p.get("share") is not None]
    prof = d.get("trend_profile")
    ref = (f"« {e(prof['reference_label'])} » (sous-discipline OpenAlex {e(prof['reference_subfield'])}, la plus "
           "fréquente parmi les travaux de la requête, choisie automatiquement)") if prof else "de référence"
    out += (f"<p>Indicateur : part des travaux du sujet dans la sous-discipline {ref} (normalisation de la "
            "couverture de la source). Il mesure l'activité de publication, ni l'adoption ni une causalité.</p>"
            "<p>Le filtre des articles limite le corpus. Les tendances utilisent l’historique OpenAlex du sujet. "
            "Seules les années complètes servent au calcul des prévisions.</p>"
            "<table><tr><th>Année</th><th>Travaux du sujet dans la discipline</th><th>Part (discipline)</th><th>Part (total OpenAlex)</th><th>Remarque</th></tr>")
    for p in pts:
        flags = []
        if not p["complete"]:
            flags.append("année incomplète")
        if p.get("coverage_break"):
            flags.append("rupture de couverture")
        if p.get("denominator_break"):
            flags.append(f"dénominateur {p['denominator_change']:+.0%}")
        share_all = f"{p['share_all'] * 100:.2f} %" if p.get("share_all") is not None else "—"
        out += (f"<tr><td>{p['year']}</td><td>{e(p['counts'].get('xai_in_ai'))}</td>"
                f"<td>{p['share'] * 100:.2f} %</td><td>{share_all}</td><td>{e(' ; '.join(flags))}</td></tr>")
    out += "</table><p><b>Modèles comparés à la baseline</b> (" + e(t.get("chosen_reason")) + ")</p><table>"
    is_strict = t.get("policy") == "strict-v1"
    if is_strict:
        out += "<tr><th>Modèle</th><th>Erreur absolue moyenne (points)</th><th>Victoires / tests</th><th>Retenu (critère strict)</th></tr>"
        out += "".join(
            f"<tr><td>{e(s['model'])}</td><td>{s['mae'] * 100:.4f}</td><td>{e(s.get('wins', '—'))} / {e(s['n'])}</td>"
            f"<td>{'baseline' if s['model'] == 'naive' else ('oui' if s.get('eligible') else 'non')}</td></tr>"
            for s in t["scores"]) + "</table>"
    else:
        out += "<tr><th>Modèle</th><th>Erreur absolue moyenne (points)</th><th>Prévisions testées</th><th>Bat la baseline</th></tr>"
        out += "".join(
            f"<tr><td>{e(s['model'])}</td><td>{s['mae'] * 100:.4f}</td><td>{s['n']}</td>"
            f"<td>{'baseline' if s['model'] == 'naive' else ('oui' if s['beats_baseline'] else 'non')}</td></tr>"
            for s in t["scores"]) + "</table>"
    by_h = t.get("by_horizon") or {}
    if len(by_h) > 1:
        out += "<ul>" + "".join(
            f"<li><b>Horizon {e(h['horizon'])} an(s) :</b> {e(h['chosen_model'])} — {e(h['chosen_reason'])}</li>"
            for h in sorted(by_h.values(), key=lambda x: x["horizon"])) + "</ul>"
    out += ("<table><tr><th>Année</th><th>Modèle</th><th>Part prévue</th><th>Intervalle empirique 80 %</th></tr>" + "".join(
        f"<tr><td>{f['year']}</td><td>{e(f.get('model') or t.get('chosen_model') or '—')}</td>"
        f"<td>{f['value'] * 100:.2f} %</td><td>"
        + (f"{f['low'] * 100:.2f} – {f['high'] * 100:.2f} %" if f.get("low") is not None else "non estimable") + "</td></tr>"
        for f in t["forecast"]) + "</table>") if t["forecast"] else (
        "<p class='status'>Aucune année future dans cet horizon. Actualisez les tendances.</p>" if t.get("chosen_model")
        else "<p class='status'>Aucune prévision : historique trop court (moins de 5 années utilisables).</p>")
    bias = next((f.get("bias") for f in t["forecast"] if f.get("bias")), None)
    eval_rows = [r for r in (t.get("evaluation") or []) if r.get("method") == "procedure" and r.get("n")]
    if bias:
        out += ("<p class='status'>Sur les années testées, ce modèle a toujours "
                + ("sous-estimé la part : valeur réelle plutôt dans le haut" if bias == "under"
                   else "surestimé la part : valeur réelle plutôt dans le bas") + " de l'intervalle.</p>")
    elif eval_rows:
        out += ("<p class='muted'>Biais moyen de la procédure sur l’historique : "
                + e(" ; ".join(f"{r['horizon']} an(s) : {r['bias'] * 100:+.2f} pt (n={r['n']})" for r in eval_rows))
                + ".</p>")
    if t["forecast"]:
        out += "<p class='muted'>Intervalle empirique indicatif, uniquement à partir de huit erreurs historiques au même horizon. La couverture future reste inconnue.</p>"
    kw = (d["keywords"] or {}).get("keywords")
    if kw:
        from ..trends.keywords import MIN_DECLINE_COUNT

        p_info = ""
        if kw.get("periods"):
            p0, p1 = kw["periods"][0], kw["periods"][-1]
            p_info = f" (parts relatives : {p0['start']}–{p0['end']} vs {p1['start']}–{p1['end']})"
        em = [f"{k['label']} (×{k['growth']:.1f})" if k.get("growth") else f"{k['label']} (nouveau)"
              for k in kw["emerging"][:8]]
        dec = [f"{k['label']} (×{k['decline']:.2f})"
               for k in kw["declining"] if (k.get("start_count") is None or k["start_count"] >= MIN_DECLINE_COUNT)][:8]
        out += f"<p><b>Mots-clés en forte hausse{e(p_info)}</b> : " + e(", ".join(em) or "aucun")
        out += "</p><p><b>En recul (part relative)</b> : " + e(", ".join(dec) or "aucun") + "</p>"
    return out + _networks(d)


def _networks(d: dict) -> str:
    n = d.get("networks")
    if not n:
        return ("<p><b>Réseaux de citations et de collaboration</b> : non calculés "
                "(python -m sciforecast.cli networks --session &lt;id&gt;).</p>")
    out = (f"<p><b>Réseau de citations</b> : {n['citation_edges']} citations entre articles du corpus "
           f"({n['papers_with_references']} articles sur {n['papers']} ont des références dans OpenAlex) ; "
           f"{n['isolated_papers']} article(s) ni cité(s) ni citant(s) dans le corpus.</p>")
    if n["most_cited_in_corpus"]:
        out += "<table><tr><th>Le plus cité par le corpus</th><th>Année</th><th>Citations</th></tr>" + "".join(
            f"<tr><td>{e(p['title'])}</td><td>{e(p['year'])}</td><td>{e(p['cited_by_corpus'])}</td></tr>"
            for p in n["most_cited_in_corpus"][:5]) + "</table>"
    if n["common_references"]:
        out += "<table><tr><th>Référence commune (hors corpus)</th><th>Année</th><th>Articles</th></tr>" + "".join(
            f"<tr><td>{e(p['title'] or p['id'])}</td><td>{e(p['year'])}</td><td>{e(p['cited_by_corpus'])}</td></tr>"
            for p in n["common_references"][:5]) + "</table>"
    share = n.get("international_share")
    out += (f"<p><b>Collaboration</b> : {n['authors']} auteurs, {n['collaboration_components']} groupes "
            f"(le plus grand : {n['largest_component_authors']} auteurs) ; articles associant plusieurs pays : "
            + (f"{share * 100:.0f} %" if share is not None else "inconnu") + ". Pays : "
            + e(", ".join(f"{c['country']} {c['papers']}" for c in n["countries"][:8])) + ".</p>"
            "<p class='muted'>Le réseau décrit ce corpus, pas le domaine ; un auteur peut avoir plusieurs "
            "identifiants OpenAlex.</p>")
    return out + "".join(f"<p class='muted'>{e(x)}</p>" for x in n.get("notes") or [])


def _scenarios_and_limits(d: dict) -> str:
    out = "<h2>5. Scénarios et hypothèses</h2>"
    sc = d.get("scenarios")
    if not sc or (d["trends"] or {}).get("_other_query"):
        out += ("<p class='status'>Scénarios non produits pour ce sujet : leurs hypothèses et leurs preuves sont "
                "rédigées à la main, et seul le sujet pilote en a.</p>")
    else:
        fmt = lambda v: "—" if v is None else f"{v * 100:.2f} %"  # noqa: E731
        out += (f"<p class='status'>Établis le {e(sc['made_on'])} ; hypothèses rédigées par l'assistant, non "
                "relues par une personne. Preuves : affirmations des fiches validées et mesures de J4/J5 ; la "
                "synthèse, non validée, n'est pas utilisée.</p>"
                f"<p>Base : part {e(sc['base_year'])} = {fmt(sc['base_share'])}. Les bandes ne se chevauchent pas : "
                "chaque mesure future confirme un seul scénario et réfute les deux autres. Aucune probabilité "
                "n'est attribuée. Dates de vérification : "
                + e(", ".join(f"part {y} le {dt}" for y, dt in sc["check_dates"].items())) + ".</p>")
        for s in sc["scenarios"]:
            bands = " ; ".join(f"{y} : ]{fmt(lo)} ; {fmt(hi)}]" for y, (lo, hi) in s["bands"].items())
            out += (f"<h3>{e(s['label'])}</h3><p class='muted'>Bandes de part : {e(bands)}. Modèles de J4 dans la "
                    f"bande : {e(', '.join(s['models_in_band']) or 'aucun')}.</p>"
                    "<p><b>Hypothèses</b></p><ul>" + "".join(f"<li>{e(h)}</li>" for h in s["hypotheses"]) + "</ul>"
                    "<p><b>Preuves</b></p><ul>" + "".join(f"<li>{e(x['ref'])} : {e(x['note'])}</li>" for x in s["evidence"])
                    + "</ul><p><b>Indicateurs observables</b></p><ul>"
                    + "".join(f"<li>{e(i)}</li>" for i in s["indicators"]) + "</ul>")
    limits = [
        "Source unique : OpenAlex. Biais de sélection possible ; couverture variable selon les années.",
        "Les nouvelles analyses utilisent uniquement les résumés. La disponibilité d’une copie ouverte est une métadonnée.",
        "Les fiches et la synthèse sont produites par des modèles de langage puis contrôlées ; seules les versions "
        "marquées « validée » ont passé un audit humain.",
        "Les comptages sont ceux visibles aujourd'hui : la source révise ses données.",
        "Le volume de publications mesure l'activité scientifique, pas l'adoption réelle ni une causalité.",
    ]
    if d["trends"] and not d["trends"].get("_other_query"):
        limits.extend(d["trends"].get("series", {}).get("notes", []))
    return out + "<h2>6. Limites</h2><ul>" + "".join(f"<li>{e(x)}</li>" for x in limits) + "</ul>"


def _bibliography(d: dict) -> str:
    rows = []
    for p in sorted(d["papers"], key=lambda p: p.get("rank", 0)):
        authors = p.get("authors") or []
        who = ", ".join(authors[:3]) + (" et al." if len(authors) > 3 else "")
        retracted = " <b>[rétracté]</b>" if p.get("is_retracted") else ""
        rows.append(f"<li>{e(who)} ({e(p.get('publication_year'))}). {e(p.get('title'))}. "
                    + (f"<i>{e(p['venue'])}</i>. " if p.get("venue") else "") + f"DOI {e(p.get('doi') or 'non disponible')} · "
                    f"{e(p.get('openalex_id'))} · {e(ACCESS.get(p.get('access_status'), p.get('access_status')))}{retracted}</li>")
    return f"<h2>8. Bibliographie ({len(rows)} articles)</h2><ol>" + "".join(rows) + "</ol>"


def build_html(d: dict, generated_at: datetime | None = None) -> str:
    generated_at = generated_at or datetime.now(timezone.utc)
    s = d["session"]
    head = (f"<h1>SciForecast AI — rapport de session</h1>"
            f"<p class='muted'>Session {e(s['id'])} · requête {e(s['filters']['query'])} · "
            f"généré le {generated_at:%Y-%m-%d %H:%M} UTC</p>"
            "<p class='muted'>Statuts de validation : fiches " + e(status_of(d['fiches_version'])) + " ; synthèse "
            + e(status_of((d['synthesis'] or {}).get('version'))) + ".</p>")
    return "".join([head, _parameters(s), _corpus(d), _synthesis(d), _trends(d), _scenarios_and_limits(d),
                    _fiches(d), _bibliography(d)])


def html_to_pdf(html: str) -> bytes:
    buf = io.BytesIO()
    story = pymupdf.Story(html=html, user_css=CSS)
    writer = pymupdf.DocumentWriter(buf)
    mediabox = pymupdf.paper_rect("a4")
    where = mediabox + (42, 42, -42, -50)
    more = True
    while more:
        dev = writer.begin_page(mediabox)
        more, _ = story.place(where)
        story.draw(dev)
        writer.end_page()
    writer.close()
    doc = pymupdf.open(stream=buf.getvalue(), filetype="pdf")
    for i, page in enumerate(doc, start=1):  # numéros de page
        page.insert_text((mediabox.width - 110, mediabox.height - 25), f"page {i} / {doc.page_count}",
                         fontsize=8, color=(0.4, 0.4, 0.45))
    doc.set_metadata({"title": "SciForecast AI — rapport de session", "producer": "SciForecast AI"})
    out = doc.tobytes(garbage=3, deflate=True)
    doc.close()
    return out


def build_pdf(data_dir: Path, session_id: str, fiches_version: str) -> bytes:
    return html_to_pdf(build_html(load_inputs(data_dir, session_id, fiches_version)))
