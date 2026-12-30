"""Mocked HTTP tests for Crossref, OpenAlex, DOI, and arXiv clients."""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest

from verified_bibtex_mcp import clients


def _make_client(handler: Any) -> httpx.Client:
    return httpx.Client(
        transport=httpx.MockTransport(handler),
        headers={"User-Agent": clients.build_user_agent()},
    )


def test_build_user_agent(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CROSSREF_MAILTO", raising=False)
    monkeypatch.delenv("VERIFIED_BIBTEX_MAILTO", raising=False)
    ua = clients.build_user_agent()
    assert "verified-bibtex-mcp/" in ua
    assert "https://github.com/JonasDeSchouwer/verified-bibtex-mcp" in ua
    assert "mailto:" not in ua

    monkeypatch.setenv("CROSSREF_MAILTO", "researcher@example.edu")
    ua_polite = clients.build_user_agent()
    assert "mailto:researcher@example.edu" in ua_polite


def test_search_crossref_handles_edge_cases() -> None:
    seen_params: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen_params.update(dict(request.url.params))
        return httpx.Response(
            200,
            json={
                "message": {
                    "items": [
                        {
                            "title": [],
                            "DOI": "10.1000/empty-title",
                            "author": [{"name": "The UniProt Consortium"}],
                            "published": {"date-parts": [[]]},
                            "issued": {"date-parts": [[2024, 5, 1]]},
                            "container-title": ["Nucleic Acids Research"],
                            "type": "journal-article",
                            "is-referenced-by-count": 42,
                        }
                    ]
                }
            },
        )

    with _make_client(handler) as http:
        rows = clients.search_crossref(
            "UniProt", author="UniProt", year=2024, limit=3, client=http
        )

    assert seen_params["query.bibliographic"] == "UniProt"
    assert seen_params["query.author"] == "UniProt"
    assert seen_params["filter"] == "from-pub-date:2024-01-01,until-pub-date:2024-12-31"
    assert seen_params["rows"] == "3"
    assert rows == [
        {
            "title": "",
            "doi": "10.1000/empty-title",
            "arxiv_id": None,
            "authors": ["The UniProt Consortium"],
            "year": 2024,
            "venue": "Nucleic Acids Research",
            "type": "journal-article",
            "citation_count": 42,
            "sources": ["crossref"],
        }
    ]


def test_search_papers_merges_and_deduplicates() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "api.crossref.org":
            return httpx.Response(
                200,
                json={
                    "message": {
                        "items": [
                            {
                                "title": ["Wikidata: a free collaborative knowledgebase"],
                                "DOI": "10.1145/2629489",
                                "author": [
                                    {"given": "Denny", "family": "Vrandečić"},
                                ],
                                "published": {"date-parts": [[2014]]},
                                "container-title": ["Communications of the ACM"],
                                "type": "journal-article",
                                "is-referenced-by-count": 1500,
                            }
                        ]
                    }
                },
            )
        if request.url.host == "api.openalex.org":
            return httpx.Response(
                200,
                json={
                    "results": [
                        {
                            "id": "https://openalex.org/W1",
                            "doi": "https://doi.org/10.1145/2629489",
                            "title": "Wikidata: a free collaborative knowledgebase",
                            "publication_year": 2014,
                            "cited_by_count": 2100,
                            "type": "article",
                            "authorships": [
                                {"author": {"display_name": "Denny Vrandečić"}},
                                {"author": {"display_name": "Markus Krötzsch"}},
                            ],
                            "primary_location": {
                                "source": {"display_name": "Communications of the ACM"}
                            },
                        },
                        {
                            "id": "https://openalex.org/W2",
                            "doi": "https://doi.org/10.48550/arxiv.2212.04089",
                            "title": "Editing Models with Task Arithmetic",
                            "publication_year": 2023,
                            "cited_by_count": 2300,
                            "type": "conference-paper",
                            "authorships": [
                                {"author": {"display_name": "Gabriel Ilharco"}},
                            ],
                            "primary_location": {
                                "landing_page_url": "https://arxiv.org/abs/2212.04089",
                                "source": {"display_name": "arXiv"},
                            },
                        },
                    ]
                },
            )
        return httpx.Response(404)

    with _make_client(handler) as http:
        res = clients.search_papers("Wikidata", limit=5, source="all", client=http)

    assert res["sources_queried"] == ["crossref", "openalex"]
    assert "warnings" not in res
    assert len(res["results"]) == 2
    first = res["results"][0]
    assert first["doi"] == "10.1145/2629489"
    assert first["sources"] == ["crossref", "openalex"]
    assert first["citation_count"] == 2100
    assert first["authors"] == ["Denny Vrandečić", "Markus Krötzsch"]

    second = res["results"][1]
    assert second["arxiv_id"] == "2212.04089"
    assert second["sources"] == ["openalex"]


def test_search_papers_graceful_partial_degradation(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(clients.time, "sleep", lambda _: None)

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "api.openalex.org":
            return httpx.Response(429, text="rate limited")
        return httpx.Response(
            200,
            json={
                "message": {
                    "items": [
                        {
                            "title": ["Fallback Paper"],
                            "DOI": "10.1000/fallback",
                            "author": [],
                            "published": {"date-parts": [[2022]]},
                        }
                    ]
                }
            },
        )

    with _make_client(handler) as http:
        res = clients.search_papers("Fallback Paper", source="all", client=http)

    assert res["sources_queried"] == ["crossref"]
    assert len(res["results"]) == 1
    assert res["results"][0]["doi"] == "10.1000/fallback"
    assert "warnings" in res and "openalex" in res["warnings"][0]


def test_retry_on_503_succeeds(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(clients.time, "sleep", lambda _: None)
    attempts = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        attempts["count"] += 1
        if attempts["count"] == 1:
            return httpx.Response(503, text="unavailable")
        return httpx.Response(
            200,
            content=b"@article{ok2024,\n  title={Recovered}\n}",
        )

    with _make_client(handler) as http:
        bib = clients.fetch_bibtex("10.1145/2629489", client=http)

    assert attempts["count"] == 2
    assert bib.startswith("@article{ok2024,")


def test_fetch_bibtex_arxiv_prefers_arxiv_and_falls_back_to_datacite(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(clients.time, "sleep", lambda _: None)

    def arxiv_ok(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "arxiv.org"
        assert request.url.path == "/bibtex/2212.04089"
        return httpx.Response(
            200,
            content=b"@misc{ilharco2023task,\n  title={Editing Models with Task Arithmetic}\n}",
        )

    with _make_client(arxiv_ok) as http:
        bib = clients.fetch_bibtex(
            "https://arxiv.org/abs/2212.04089",
            citation_key="custom2023",
            client=http,
        )
    assert bib.startswith("@misc{custom2023,")

    def arxiv_down_datacite_ok(request: httpx.Request) -> httpx.Response:
        if request.url.host == "arxiv.org":
            return httpx.Response(503, text="down")
        assert request.url.host == "doi.org"
        assert request.url.path == "/10.48550/arXiv.2212.04089"
        return httpx.Response(
            200,
            content=(
                b"@misc{https://doi.org/10.48550/arxiv.2212.04089,\n"
                b"  title={Editing Models with Task Arithmetic}\n}"
            ),
        )

    with _make_client(arxiv_down_datacite_ok) as http:
        bib_fallback = clients.fetch_bibtex("10.48550/ARXIV.2212.04089", client=http)
    assert bib_fallback.startswith("@misc{10.48550_arxiv.2212.04089,")


def test_fetch_bibtex_rejects_html_error_pages() -> None:
    def html_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"<!DOCTYPE html><html>Not BibTeX</html>")

    with _make_client(html_handler) as http:
        with pytest.raises(ValueError, match="HTML"):
            clients.fetch_bibtex("10.1145/2629489", client=http)


def test_openalex_api_key_forwarded(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENALEX_API_KEY", "test-key-123")
    seen_params: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen_params.update(dict(request.url.params))
        return httpx.Response(200, content=json.dumps({"results": []}).encode())

    with _make_client(handler) as http:
        clients.search_openalex("test", author="Doe, J.:Jr", year=2025, client=http)

    assert seen_params["api_key"] == "test-key-123"
    assert seen_params["filter"] == "publication_year:2025,raw_author_name.search:Doe J. Jr"


def test_search_papers_ranks_exact_openalex_match_above_crossref_noise() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "api.crossref.org":
            return httpx.Response(
                200,
                json={
                    "message": {
                        "items": [
                            {
                                "title": ["Unrelated Chapter Without Models"],
                                "DOI": "10.1057/unrelated",
                                "author": [{"given": "Fernando", "family": "Ilharco"}],
                                "published": {"date-parts": [[2009]]},
                                "is-referenced-by-count": 0,
                            }
                        ]
                    }
                },
            )
        return httpx.Response(
            200,
            json={
                "results": [
                    {
                        "id": "https://openalex.org/W4310998073",
                        "doi": "https://doi.org/10.48550/arxiv.2212.04089",
                        "title": "Editing Models with Task Arithmetic",
                        "publication_year": 2023,
                        "cited_by_count": 2326,
                        "type": "conference-paper",
                        "authorships": [
                            {"author": {"display_name": "Gabriel Ilharco"}},
                        ],
                        "primary_location": {"source": {"display_name": "arXiv"}},
                    }
                ]
            },
        )

    with _make_client(handler) as http:
        res = clients.search_papers(
            "Editing Models with Task Arithmetic", author="Ilharco", client=http
        )

    assert res["results"][0]["title"] == "Editing Models with Task Arithmetic"
    assert res["results"][0]["arxiv_id"] == "2212.04089"
