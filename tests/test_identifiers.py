"""Unit tests for DOI, arXiv ID, and BibTeX parsing/validation."""

import pytest

from verified_bibtex_mcp.identifiers import (
    apply_citation_key,
    doi_to_url,
    parse_arxiv_id,
    parse_doi,
    parse_identifier,
    validate_bibtex,
)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("10.1145/2629489", "10.1145/2629489"),
        ("doi:10.1145/2629489", "10.1145/2629489"),
        ("DOI: 10.1145/2629489", "10.1145/2629489"),
        ("https://doi.org/10.1145/2629489", "10.1145/2629489"),
        ("http://dx.doi.org/10.52202/068431-1287", "10.52202/068431-1287"),
        ("  10.1000/xyz(123)/abc  ", "10.1000/xyz(123)/abc"),
    ],
)
def test_parse_doi_valid(raw: str, expected: str) -> None:
    assert parse_doi(raw) == expected


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "not-a-doi",
        "https://evil.example.com/10.1145/2629489",
        "10.1145/../etc/passwd",
        "10.1145/2629489 extra",
        "10.1145/2629489\r\nX-Injected: 1",
        "10.1145\\2629489",
        "10.12/shortprefix",
    ],
)
def test_parse_doi_invalid(raw: str) -> None:
    assert parse_doi(raw) is None


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("2212.04089", "2212.04089"),
        ("2212.04089v2", "2212.04089v2"),
        ("arXiv:2212.04089V1", "2212.04089v1"),
        ("https://arxiv.org/abs/2212.04089", "2212.04089"),
        ("https://arxiv.org/pdf/2212.04089v2.pdf", "2212.04089v2"),
        ("https://export.arxiv.org/html/2212.04089", "2212.04089"),
        ("hep-th/9901001", "hep-th/9901001"),
        ("arXiv:math.GT/0309136v1", "math.GT/0309136v1"),
        ("https://arxiv.org/abs/hep-th/9901001", "hep-th/9901001"),
        ("10.48550/ARXIV.2205.01833", "2205.01833"),
        ("https://doi.org/10.48550/arXiv.2212.04089", "2212.04089"),
    ],
)
def test_parse_arxiv_id_valid(raw: str, expected: str) -> None:
    assert parse_arxiv_id(raw) == expected


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "10.1145/2629489",
        "https://example.com/abs/2212.04089",
        "2212.04089 extra",
        "not-an-arxiv-id",
    ],
)
def test_parse_arxiv_id_invalid(raw: str) -> None:
    assert parse_arxiv_id(raw) is None


def test_parse_identifier_routes_correctly() -> None:
    arxiv = parse_identifier("https://arxiv.org/abs/2212.04089v2")
    assert arxiv.kind == "arxiv"
    assert arxiv.arxiv_id == "2212.04089v2"
    assert arxiv.doi == "10.48550/arXiv.2212.04089"

    doi = parse_identifier("https://doi.org/10.1145/2629489")
    assert doi.kind == "doi"
    assert doi.doi == "10.1145/2629489"
    assert doi.arxiv_id is None

    with pytest.raises(ValueError, match="Invalid identifier"):
        parse_identifier("https://evil.example.com/foo")


def test_doi_to_url_encodes_safely() -> None:
    assert doi_to_url("10.1145/2629489") == "https://doi.org/10.1145/2629489"
    assert "%3C" in doi_to_url("10.1000/<tag>")


def test_validate_bibtex() -> None:
    valid = "  \ufeff@article{key2024,\n  title={Example}\n}\n"
    assert validate_bibtex(valid).startswith("@article{key2024,")

    for bad in ("", "<!DOCTYPE html><html>404</html>", "<html>error</html>", "plain text"):
        with pytest.raises(ValueError):
            validate_bibtex(bad)


def test_apply_citation_key() -> None:
    datacite = "@misc{https://doi.org/10.48550/arxiv.2212.04089,\n  title={Task Arithmetic}\n}"
    sanitized = apply_citation_key(datacite)
    assert sanitized.startswith("@misc{10.48550_arxiv.2212.04089,")
    assert "title={Task Arithmetic}" in sanitized

    custom = apply_citation_key(datacite, citation_key="ilharco2023task")
    assert custom.startswith("@misc{ilharco2023task,")
    assert "title={Task Arithmetic}" in custom

    normal = "@article{vrandecic2014,\n  title={Wikidata}\n}"
    assert apply_citation_key(normal) == normal

    with pytest.raises(ValueError, match="Invalid citation_key"):
        apply_citation_key(normal, citation_key="bad key with spaces")
