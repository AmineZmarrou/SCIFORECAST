import pytest
from pydantic import ValidationError

from sciforecast.connectors.openalex import build_filter
from sciforecast.models import AccessFilter, SearchFilters


def test_build_filter_pilot():
    f = SearchFilters(query='"explainable AI"', year_start=2017, year_end=2025)
    s = build_filter(f)
    assert 'title_and_abstract.search:"explainable AI"' in s
    assert "publication_year:2017-2025" in s
    assert "type:article|preprint|review" in s
    assert "language:en" in s
    assert "is_paratext:false" in s


@pytest.mark.parametrize(
    ("access", "expected"),
    [(AccessFilter.OPEN, "is_oa:true"), (AccessFilter.ABSTRACT, "has_abstract:true")],
)
def test_build_filter_access(access, expected):
    s = build_filter(SearchFilters(query="xai", year_start=2020, year_end=2021, access=access))
    assert expected in s


def test_build_filter_access_all_adds_nothing():
    s = build_filter(SearchFilters(query="xai", year_start=2020, year_end=2021))
    assert "is_oa" not in s and "has_abstract" not in s


def test_build_filter_min_citations_inclusive():
    s = build_filter(SearchFilters(query="xai", year_start=2020, year_end=2021, min_citations=5))
    assert "cited_by_count:>4" in s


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
