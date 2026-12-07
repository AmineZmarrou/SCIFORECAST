import pytest

from sciforecast.dedup import deduplicate, normalize_doi


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("https://doi.org/10.1000/ABC.1", "10.1000/abc.1"),
        ("http://dx.doi.org/10.1000/abc.1", "10.1000/abc.1"),
        ("doi:10.1000/abc.1", "10.1000/abc.1"),
        (" 10.1000/abc.1. ", "10.1000/abc.1"),
        ("not-a-doi", None),
        (None, None),
    ],
)
def test_normalize_doi(raw, expected):
    assert normalize_doi(raw) == expected


def test_same_doi_removed(paper_factory):
    a = paper_factory("W1", doi="10.1/x")
    b = paper_factory("W2", doi="10.1/x", title="Another title entirely different")
    kept, dups = deduplicate([a, b])
    assert [p.openalex_id for p in kept] == ["W1"]
    assert dups[0].reason == "doi"


def test_same_openalex_id_removed(paper_factory):
    kept, dups = deduplicate([paper_factory("W1"), paper_factory("W1")])
    assert len(kept) == 1 and dups[0].reason == "openalex_id"


def test_title_author_year_match(paper_factory):
    a = paper_factory("W1", doi=None, title="Explaining Deep Networks: A Survey")
    b = paper_factory("W2", doi=None, title="explaining deep networks - a survey")
    kept, dups = deduplicate([a, b])
    assert len(kept) == 1 and dups[0].reason == "title_author_year"


def test_same_title_different_author_kept(paper_factory):
    a = paper_factory("W1", doi=None, title="Explaining Deep Networks: A Survey")
    b = paper_factory("W2", doi=None, title="Explaining Deep Networks: A Survey", authors=["Alan Turing"])
    kept, _ = deduplicate([a, b])
    assert len(kept) == 2


def test_short_generic_titles_not_merged(paper_factory):
    a = paper_factory("W1", doi=None, title="Editorial")
    b = paper_factory("W2", doi=None, title="Editorial")
    kept, _ = deduplicate([a, b])
    assert len(kept) == 2


def test_preprint_replaced_by_published_version(paper_factory):
    pre = paper_factory("W1", doi="10.48550/arxiv.2001.1", title="Faithful explanations for transformers",
                        publication_year=2020, is_preprint=True, type="preprint")
    pub = paper_factory("W2", doi="10.1000/pub", title="Faithful Explanations for Transformers",
                        publication_year=2021)
    kept, dups = deduplicate([pre, pub])
    assert [p.openalex_id for p in kept] == ["W2"]
    assert kept[0].related_versions == ["W1"]
    assert dups[0].reason == "preprint_of_published"
    assert dups[0].removed_id == "W1"


def test_dedup_is_idempotent_and_does_not_mutate(paper_factory):
    pre = paper_factory("W1", title="Faithful explanations for transformers", is_preprint=True, publication_year=2020)
    pub = paper_factory("W2", title="Faithful explanations for transformers", publication_year=2021)
    inputs = [pre, pub]
    first, _ = deduplicate(inputs)
    second, _ = deduplicate(inputs)
    assert pub.related_versions == []
    assert first[0].related_versions == second[0].related_versions == ["W1"]


def test_no_duplicate_doi_in_output(paper_factory):
    papers = [paper_factory(f"W{i}", doi=f"10.1/{i % 3}", title=f"Unique paper title number {i}") for i in range(10)]
    kept, _ = deduplicate(papers)
    dois = [p.doi for p in kept if p.doi]
    assert len(dois) == len(set(dois)) == 3
