"""J5 : contrôle des preuves (références Crossref / doi.org, rétractations, soutien textuel)."""

import json

import httpx

from sciforecast.verify.references import RegistryClient, check_reference, normalize_doi, title_similarity
from sciforecast.verify.support import check_synthesis_ids

PAPER = {"openalex_id": "W1", "doi": "https://doi.org/10.1000/ABC.1", "title": "Explainable AI in medicine",
         "publication_year": 2021, "is_retracted": False}


def client(routes, calls=None, cache=None):
    def handler(req):
        if calls is not None:
            calls.append(str(req.url))
        for prefix, (code, body) in routes.items():
            if str(req.url).startswith(prefix):
                return httpx.Response(code, json=body)
        return httpx.Response(404, json={})
    return RegistryClient(cache, transport=httpx.MockTransport(handler), pause_s=0, sleep=lambda s: None)


def crossref(title="Explainable AI in medicine", year=2021):
    return 200, {"message": {"title": [title], "issued": {"date-parts": [[year]]}}}


NO_NOTICE = (200, {"message": {"items": []}})


def test_doi_normalization_rejects_junk():
    assert normalize_doi("https://doi.org/10.1000/ABC.1") == "10.1000/abc.1"
    assert normalize_doi("doi:10.1000/x") == "10.1000/x"
    assert normalize_doi("../../etc/passwd") is None and normalize_doi(None) is None


def test_title_similarity():
    assert title_similarity("Explainable AI in Medicine", "explainable ai in medicine: a review") == 1.0
    assert title_similarity("Deep learning for crops", "Explainable AI in medicine") < 0.6


def test_verified_reference():
    c = client({"https://api.crossref.org/works/10.1000/abc.1": crossref(),
                "https://api.crossref.org/works?filter=updates": NO_NOTICE})
    r = check_reference(PAPER, c)
    assert r.status == "vérifiée" and r.title_similarity == 1.0 and not r.retraction_flag


def test_metadata_mismatch_and_year_tolerance():
    c = client({"https://api.crossref.org/works/10.1000/abc.1": crossref(title="Crop yield prediction", year=2021),
                "https://api.crossref.org/works?filter=updates": NO_NOTICE})
    assert check_reference(PAPER, c).status == "métadonnées différentes"
    c = client({"https://api.crossref.org/works/10.1000/abc.1": crossref(year=2022),
                "https://api.crossref.org/works?filter=updates": NO_NOTICE})
    assert check_reference(PAPER, c).status == "vérifiée"  # ±1 an : préprint puis publication
    c = client({"https://api.crossref.org/works/10.1000/abc.1": crossref(year=2015),
                "https://api.crossref.org/works?filter=updates": NO_NOTICE})
    r = check_reference(PAPER, c)
    assert r.status == "métadonnées différentes" and "2015" in r.detail


def test_retraction_notice_detected():
    notice = (200, {"message": {"items": [
        {"DOI": "10.1000/notice", "update-to": [{"DOI": "10.1000/abc.1", "type": "retraction"}]},
        {"DOI": "10.1000/other", "update-to": [{"DOI": "10.1000/zzz", "type": "retraction"}]}]}})
    c = client({"https://api.crossref.org/works/10.1000/abc.1": crossref(),
                "https://api.crossref.org/works?filter=updates": notice})
    r = check_reference(PAPER, c)
    assert r.retraction_flag and r.notices == [{"doi": "10.1000/notice", "type": "retraction"}]


def test_correction_is_not_a_retraction_but_openalex_flag_is():
    corr = (200, {"message": {"items": [{"DOI": "10.1/c", "update-to": [{"DOI": "10.1000/abc.1", "type": "correction"}]}]}})
    c = client({"https://api.crossref.org/works/10.1000/abc.1": crossref(),
                "https://api.crossref.org/works?filter=updates": corr})
    assert not check_reference(PAPER, c).retraction_flag
    c = client({"https://api.crossref.org/works/10.1000/abc.1": crossref(),
                "https://api.crossref.org/works?filter=updates": NO_NOTICE})
    assert check_reference({**PAPER, "is_retracted": True}, c).retraction_flag


def test_datacite_doi_and_unknown_doi():
    c = client({"https://doi.org/api/handles/10.1000/abc.1": (200, {"responseCode": 1})})
    assert check_reference(PAPER, c).status == "existe (métadonnées non comparées)"
    c = client({"https://doi.org/api/handles/10.1000/abc.1": (404, {"responseCode": 100})})
    assert check_reference(PAPER, c).status == "introuvable"
    assert check_reference({**PAPER, "doi": None}, client({})).status == "sans DOI"


def test_doi_is_encoded_and_cached(tmp_path):
    calls = []
    paper = {**PAPER, "doi": "10.1000/a?b#c"}
    routes = {"https://api.crossref.org/works/10.1000/a%3Fb%23c": crossref(),
              "https://api.crossref.org/works?filter=updates": NO_NOTICE}
    assert check_reference(paper, client(routes, calls, tmp_path)).status == "vérifiée"
    n = len(calls)
    assert check_reference(paper, client(routes, calls, tmp_path)).status == "vérifiée" and len(calls) == n
    assert all("?b" not in u.split("works/")[-1] for u in calls if "/works/" in u)


def test_synthesis_ids_must_exist():
    syn = {"themes": [{"summary": [{"claim_ids": ["W1#01"]}], "shared_points": [], "gaps": [],
                       "relations": [{"side_a": ["W1#02"], "side_b": ["W9#01"]}]}], "cross_relations": []}
    assert check_synthesis_ids(syn, {"W1#01", "W1#02"}) == ["W9#01"]
    assert json.dumps(check_synthesis_ids(syn, {"W1#01", "W1#02", "W9#01"})) == "[]"
