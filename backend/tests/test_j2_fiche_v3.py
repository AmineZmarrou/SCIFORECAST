"""Règles v3 issues de l'audit T02 de fiche-v2 (10 NON, tous jugés « supported » par le relecteur)."""

import pytest

from sciforecast.analysis.fiche import (
    CRITIC_PROMPT, SYSTEM_PROMPT, Claim, build_critic_prompt, novel_terms, rewording_issue,
)


def claim(statement, *quotes):
    return Claim(statement=statement, kind="result", chunk_ids=["W1:c1"], quotes=list(quotes))


@pytest.mark.parametrize(("statement", "quote"), [
    # audit v2, n° 17 : « usually » supprimé
    ("Gradient-based methods are faster than model-agnostic methods but are susceptible to noise.",
     "Gradient-based methods are usually faster to compute than model-agnostic methods like LIME and SHAP."),
    # n° 29 : « least likely » devenu catégorique
    ("Deep neural networks are the least comprehensible among common ML approaches.",
     "deep neural networks are least likely to be comprehensible while having the best predicting ability"),
    # n° 32 : « mostly » étendu à tous les articles
    ("The survey identified 23 papers supported by cybersecurity datasets.",
     "the literature we surveyed covers various practical scenarios, mostly supported by cybersecurity datasets"),
])
def test_dropped_hedge_rejected(statement, quote):
    assert rewording_issue(claim(statement, quote)).startswith("nuance supprimée")


def test_kept_hedge_accepted():
    c = claim("Gradient-based methods are usually faster than model-agnostic methods.",
              "Gradient-based methods are usually faster to compute than model-agnostic methods like LIME and SHAP.")
    assert rewording_issue(c) is None


def test_added_causal_link_rejected():
    # n° 35 : deux constats séparés reliés par « so »
    c = claim("LIME treats features as independent, so it cannot account for non-linear dependencies.",
              "In LIME the features are treated as they were independent, calling for new solutions",
              "non-linear dependencies among features cannot be accounted for by LIME locally")
    assert rewording_issue(c).startswith("lien de cause ajouté")


def test_causal_link_present_in_quote_accepted():
    c = claim("Collinearity limits reliability because features interact.",
              "collinearity limits reliability because features interact strongly")
    assert rewording_issue(c) is None


def test_novel_terms_flag_added_information():
    # n° 33 : « vehicles » absent ; n° 26 : « detection » absent ; pluriels et conjugaisons tolérés
    assert "vehicles" in novel_terms("The survey covers banking and autonomous vehicles.",
                                     ["necessity for TAI in banking, healthcare, autonomous system"])
    assert "detection" in novel_terms("Improve trust and bias detection.", ["improve trust, and bias and fairness"])
    assert novel_terms("Models explained datasets", ["model explaining the dataset"]) == []


def test_critic_prompt_carries_novel_terms_and_checklist():
    p = build_critic_prompt([("data_context", claim("Banking and autonomous vehicles.",
                                                    "in banking, healthcare, autonomous system"))])
    assert "TERMS NOT IN QUOTES: vehicles" in p
    for rule in ("quantifier or hedge", "more specific example", "one section presented as the whole paper",
                 "cause or explanation"):
        assert rule in CRITIC_PROMPT
    for rule in ("Keep every quantifier", "what one section does is not the aim of the whole paper",
                 "Never link two quotes by a cause"):
        assert rule in SYSTEM_PROMPT
