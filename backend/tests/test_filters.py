import pytest
from pydantic import ValidationError

from sciforecast.connectors.openalex import build_filter
from sciforecast.models import SearchFilters


def test_build_filter_pilot():
    f = SearchFilters(query='"explainable AI"', year_start=2017, year_end=2025)
    s = build_filter(f)
    assert 'title_and_abstract.search:"explainable AI"' in s
    assert "publication_year:2017-2025" in s
    assert "type:article|preprint|review" in s
    assert "language:en" in s
    assert "is_paratext:false" in s


def test_mandatory_criteria_always_in_filter():
    s = build_filter(SearchFilters(query="xai", year_start=2020, year_end=2021))
    assert "has_abstract:true" in s and "cited_by_count:>0" in s and "is_oa" not in s


def test_old_access_and_content_fields_are_ignored():
    """Les sessions enregistrées avec l'ancien filtre d'accès restent lisibles."""
    f = SearchFilters.model_validate({"query": "xai", "year_start": 2020, "year_end": 2021, "access": "open",
                                      "content": "full_text"})
    assert not hasattr(f, "access") and "is_oa" not in build_filter(f)


def test_build_filter_min_citations_inclusive():
    s = build_filter(SearchFilters(query="xai", year_start=2020, year_end=2021, min_citations=5))
    assert "cited_by_count:>4" in s
    assert "cited_by_count:>0" in build_filter(SearchFilters(query="xai", year_start=2020, year_end=2021,
                                                             min_citations=0))


def test_keywords_narrow_the_search():
    f = SearchFilters(query='"graph neural network"', year_start=2020, year_end=2021,
                      keywords=[" toxicity ", "solubility", "toxicity"])
    assert f.keywords == ["toxicity", "solubility"]
    assert ('title_and_abstract.search:("graph neural network") AND ("toxicity" OR "solubility")'
            in build_filter(f))


@pytest.mark.parametrize("bad", [["a,b"], ['x "y"'], ["(z)"], ["k"] * 9])
def test_keywords_are_validated(bad):
    with pytest.raises(ValidationError):
        SearchFilters(query="xai", year_start=2020, year_end=2021, keywords=bad)


def test_years_must_be_ordered():
    with pytest.raises(ValidationError):
        SearchFilters(query="xai", year_start=2025, year_end=2017)


@pytest.mark.parametrize("bad", ["a,b", "a|b", "line\nbreak"])
def test_query_rejects_filter_separators(bad):
    with pytest.raises(ValidationError):
        SearchFilters(query=bad, year_start=2020, year_end=2021)


def test_unknown_type_rejected():
    with pytest.raises(ValidationError):
        SearchFilters(query="xai", year_start=2020, year_end=2021, types=["blogpost"])


def test_language_code_validated():
    with pytest.raises(ValidationError):
        SearchFilters(query="xai", year_start=2020, year_end=2021, languages=["english"])
