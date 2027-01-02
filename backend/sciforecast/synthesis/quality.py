"""Contrôles après relecture. Le contenu affiché détermine la couverture finale."""

import re
from collections import Counter

from .claims import ClaimRecord
from .fusion import SENTENCE_KEYS, Rejected, Synthesis, ThemeSynthesis, _numbers as _norm_numbers, source_overview

REFERENCE = re.compile(r"\bW\d+(?:#\d+)?\b")
PRIORITY = re.compile(r"\b(?:first|only)\b", re.I)
QUALIFIED = re.compile(r"\b(?:to the best of (?:our|their) knowledge|as far as we know)\b", re.I)
_UNSAFE_LABEL = re.compile(
    r"\b(always|never|best|better|worst|consensus|consensual|widely|proven|settled|undisputed|"
    r"all studies|most studies|everyone|universally)\b", re.I)
_LABEL_STOP = set("""a an the and or of to in on for with by from as at is are was were be been being
it its this that these those across among between into over under about study studies paper papers
review reviews article articles approach approaches method methods model models""".split())


def numbers(text: str) -> set[str]:
    return _norm_numbers(text)


def _short_paper_label(record: ClaimRecord) -> str:
    title = " ".join(record.title.split())
    head = title.split(":", 1)[0].strip() if ":" in title else title
    if len(head) < 10 or len(head) > 52:
        words = title.split()
        head = " ".join(words[:5]) + ("…" if len(words) > 5 else "")
    return f"“{head}” ({record.year})"


def _clean_prose_ids(text: str, sources: dict[str, ClaimRecord]) -> str:
    """Retire les identifiants entre crochets/parenthèses et remplace les IDs bruts par un libellé lisible."""
    cleaned = re.sub(r'''\s*\[["']?W\d+(?:#\d+)?(?:\s*,\s*["']?W\d+(?:#\d+)?)*["']?\]''', "", text)
    cleaned = re.sub(r'''\s*\(["']?W\d+(?:#\d+)?(?:\s*,\s*["']?W\d+(?:#\d+)?)*["']?\)''', "", cleaned)
    by_paper = {c.paper_id: c for c in sources.values()}
    # Remplacer uniquement les IDs connus, des plus longs (W123#04) aux plus courts (W123).
    keys = sorted({*sources.keys(), *by_paper.keys()}, key=len, reverse=True)
    for key in keys:
        rec = sources.get(key) or by_paper.get(key)
        if rec is None:
            continue
        cleaned = re.sub(rf"\b{re.escape(key)}\b", _short_paper_label(rec), cleaned)
    # Éviter les répétitions immédiates du même libellé (« “Titre” (2026), “Titre” (2026) »).
    cleaned = re.sub(r"(“[^”]+” \(\d{4}\))(?:\s*(?:,|and|et)\s*\1)+", r"\1", cleaned)
    return " ".join(cleaned.split())


def _label_is_safe(label: str, records: list[ClaimRecord]) -> bool:
    """Garde l'intitulé proposé par le LLM s'il est neutre, concis et ancré dans les affirmations conservées."""
    clean = " ".join((label or "").split())
    if len(clean) < 4 or len(clean) > 120 or _UNSAFE_LABEL.search(clean):
        return False
    words = [w.casefold() for w in re.findall(r"[A-Za-zÀ-ÖØ-öø-ÿ]{4,}", clean) if w.casefold() not in _LABEL_STOP]
    if not words:
        return False
    corpus = " ".join(f"{r.statement} {' '.join(r.quotes)} {r.title}" for r in records).casefold()
    prefixes = {w[:4] for w in re.findall(r"[A-Za-zÀ-ÖØ-öø-ÿ]{4,}", corpus)}
    return any(w[:4] in prefixes for w in words)


def unsupported(text: str, ids: list[str], sources: dict[str, ClaimRecord],
                *, allowed_numbers: set[str] | None = None) -> str | None:
    if not text.strip() or not ids or any(i not in sources for i in ids):
        return "texte ou preuve manquante"
    papers = {sources[i].paper_id for i in ids}
    if set(REFERENCE.findall(text)) - set(ids) - papers:
        return "référence dans la phrase absente des preuves"
    quotes = " ".join(q for i in ids for q in sources[i].quotes)
    if numbers(text) - (numbers(quotes) | (allowed_numbers or set())):
        return "nombre ou pourcentage absent des citations"
    return None


def heading(t: ThemeSynthesis, records: list[ClaimRecord]) -> str:
    """Un intitulé proposé avant la relecture ne peut pas servir de conclusion."""
    if t.n_papers == 1:
        return records[0].title
    if t.shared_points:
        return "Points communs documentés"
    if t.relations:
        return "Comparaisons et différences entre les études"
    comparisons = {c.paper_id for c in records if re.search(
        r"\b(compar\w*|outperform\w*|versus|better than)\b", " ".join(c.quotes), re.I)}
    if len(comparisons) == t.n_papers:
        return "Comparaisons rapportées dans chaque étude"
    if all(c.kind != "result" for c in records):
        return "Objectifs et perspectives des auteurs"
    if any(c.field == "limitations" for c in records):
        return "Résultats et limites rapportées"
    return "Applications et résultats par étude"


def finalize(s: Synthesis, claims: list[ClaimRecord]) -> None:
    by_id = {c.claim_id: c for c in claims if c.claim_id not in s.duplicate_claim_ids}
    kept: list[ThemeSynthesis] = []
    assigned = set()

    def relations(items, rejected):
        valid = []
        for r in items:
            ids = r.side_a + r.side_b
            years = {str(by_id[i].year) for i in ids if i in by_id}
            reason = (unsupported(f"{r.topic} {r.explanation}", ids, by_id)
                      or unsupported(r.conditions, ids, by_id, allowed_numbers=years) if r.conditions.strip() else
                      unsupported(f"{r.topic} {r.explanation}", ids, by_id))
            a, b = ({i.split("#")[0] for i in side} for side in (r.side_a, r.side_b))
            if not a or not b or a & b or r.explanation_check != "supported" or r.validation != r.kind:
                reason = "comparaison non validée entre sources distinctes"
            if reason:
                rejected.append(Rejected(item=r.model_dump(), reason=reason))
            else:
                valid.append(r)
        return valid

    for t in s.themes:
        # Un aperçu littéral déjà construit par source_overview n'est pas une synthèse LLM à rejeter.
        if (t.theme.label == "Extraits par article" and t.contributions
                and all(s_.check is None and s_.claim_ids and all(i in by_id for i in s_.claim_ids)
                        for s_ in t.contributions)
                and not t.summary and not t.shared_points and not t.relations and not t.gaps):
            for s_ in t.contributions:
                s_.sources = {i: by_id[i].quotes for i in s_.claim_ids}
                s_.source_titles = {i: by_id[i].title for i in s_.claim_ids}
            assigned.update(i for s_ in t.contributions for i in s_.claim_ids)
            kept.append(t)
            continue
        used = set()
        seen = set()
        for key in SENTENCE_KEYS:
            valid = []
            for sentence in getattr(t, key):
                ids = list(dict.fromkeys(sentence.claim_ids))
                reason = unsupported(sentence.text, ids, by_id)
                papers = {i.split("#")[0] for i in ids}
                if sentence.check != "supported":
                    reason = "relecture manquante ou défavorable"
                elif key == "shared_points" and len(papers) < 2:
                    reason = "moins de deux articles distincts"
                elif key == "gaps" and not all(i in by_id and by_id[i].field in
                                                ("limitations", "perspectives") for i in ids):
                    reason = "lacune non explicitée dans les limites ou perspectives"
                if reason:
                    t.rejected.append(Rejected(item=sentence.model_dump(), reason=reason))
                    continue
                # Garder la réserve des auteurs sur une revendication de priorité.
                if PRIORITY.search(sentence.text) and not QUALIFIED.search(sentence.text):
                    hedged = [q for i in ids for q in by_id[i].quotes if QUALIFIED.search(q)]
                    if hedged:
                        if len(ids) != 1 or key == "shared_points":
                            t.rejected.append(Rejected(item=sentence.model_dump(), reason="réserve omise"))
                            continue
                        sentence.text = f"Extrait du résumé — « {hedged[0]} »"
                        sentence.check = None
                        sentence.check_note = "Citation littérale, sans reformulation."
                sentence.text = _clean_prose_ids(sentence.text, {i: by_id[i] for i in ids})
                normalized = " ".join(sentence.text.casefold().split())
                if normalized in seen:
                    t.rejected.append(Rejected(item=sentence.model_dump(), reason="phrase répétée"))
                    continue
                seen.add(normalized)
                sentence.claim_ids, sentence.n_papers = ids, len(papers)
                sentence.sources = {i: by_id[i].quotes for i in ids}
                sentence.source_titles = {i: by_id[i].title for i in ids}
                valid.append(sentence)
                used.update(ids)
            setattr(t, key, valid)
        t.relations = relations(t.relations, t.rejected)
        for r in t.relations:
            r.explanation = _clean_prose_ids(r.explanation, {i: by_id[i] for i in r.side_a + r.side_b})
            used.update(r.side_a + r.side_b)
        if not used:
            continue
        t.theme.claim_ids = sorted(used)
        t.theme.secondary_claim_ids = []
        records = [by_id[i] for i in t.theme.claim_ids]
        t.n_papers = len({r.paper_id for r in records})
        t.evidence = dict(Counter(r.kind for r in records))
        # La définition proposée avant les rejets peut mentionner des travaux désormais absents.
        accord = "affirmation issue" if len(used) == 1 else "affirmations issues"
        t.theme.definition = (f"{len(used)} {accord} de {t.n_papers} articles."
                              if t.n_papers > 1 else "Apport d’un seul article, sans généralisation.")
        if not (t.n_papers > 1 and _label_is_safe(t.theme.label, records)):
            t.theme.label = heading(t, records)
        if t.n_papers > 1 and not t.shared_points:
            t.theme.definition += " Ces contributions distinctes ne démontrent pas un résultat commun."
        kept.append(t)
        assigned.update(used)
    s.cross_relations = relations(s.cross_relations, s.cross_rejected)
    for r in s.cross_relations:
        r.explanation = _clean_prose_ids(r.explanation, {i: by_id[i] for i in r.side_a + r.side_b})
    if not kept:
        kept = [source_overview(list(by_id.values()))]
        assigned.update(kept[0].theme.claim_ids)
    s.themes = kept
    s.papers_in_themes = len({by_id[i].paper_id for i in assigned})
    s.unassigned_claim_ids = [i for i, c in by_id.items() if i not in assigned and c.kind != "description"]
    s.description_claim_ids = [i for i, c in by_id.items() if i not in assigned and c.kind == "description"]
    s.version = "synthesis-v6"
