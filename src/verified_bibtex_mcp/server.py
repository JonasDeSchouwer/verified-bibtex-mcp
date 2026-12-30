"""MCP server exposing verified Crossref/OpenAlex search and DOI/arXiv BibTeX retrieval."""

from __future__ import annotations

from typing import Any, Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from verified_bibtex_mcp import __version__
from verified_bibtex_mcp.clients import REPO_URL, UpstreamError, fetch_bibtex, search_papers

SERVER_INSTRUCTIONS = (
    "Use these tools whenever searching for scholarly papers or adding/checking BibTeX citations. "
    "Never invent, guess, or reconstruct DOIs, arXiv IDs, author lists, venues, years, or BibTeX "
    "entries from memory. Always call search_paper first to identify the authoritative DOI or arXiv ID, "
    "then call get_bibtex to retrieve the official BibTeX entry verbatim from DOI or arXiv infrastructure."
)

READ_ONLY_ANNOTATIONS = ToolAnnotations(
    read_only_hint=True,
    destructive_hint=False,
    idempotent_hint=True,
    open_world_hint=True,
)

mcp = MCPServer(
    name="verified-bibtex-mcp",
    title="Verified BibTeX",
    description=(
        "Search Crossref and OpenAlex for scholarly papers and retrieve verified BibTeX "
        "entries directly from DOI and arXiv infrastructure."
    ),
    instructions=SERVER_INSTRUCTIONS,
    website_url=REPO_URL,
    version=__version__,
)


@mcp.tool(
    title="Search Scholarly Papers",
    annotations=READ_ONLY_ANNOTATIONS,
)
def search_paper(
    query: str,
    author: str | None = None,
    year: int | None = None,
    limit: int = 5,
    source: Literal["all", "crossref", "openalex"] = "all",
) -> dict[str, Any]:
    """Search Crossref and OpenAlex for a scholarly paper. Does not generate metadata.

    Args:
        query: Paper title or bibliographic search query.
        author: Optional author name filter (e.g. "Vaswani" or "Gabriel Ilharco").
        year: Optional four-digit publication year filter (e.g. 2023).
        limit: Maximum number of deduplicated results to return (1-20, default 5).
        source: Which index to query: "all" (Crossref + OpenAlex, default),
            "crossref", or "openalex".

    Returns:
        Dictionary containing deduplicated paper matches with title, doi, arxiv_id,
        authors, year, venue, type, citation_count, and sources.
    """
    try:
        return search_papers(
            query,
            author=author,
            year=year,
            limit=limit,
            source=source,
        )
    except (ValueError, UpstreamError) as exc:
        raise ToolError(str(exc)) from exc


@mcp.tool(
    title="Get Verified BibTeX",
    annotations=READ_ONLY_ANNOTATIONS,
)
def get_bibtex(
    identifier: str,
    citation_key: str | None = None,
) -> str:
    """Retrieve an official BibTeX entry from DOI or arXiv infrastructure.

    Never generates or reconstructs bibliographic metadata.

    Args:
        identifier: A DOI (e.g. "10.1145/2629489" or "https://doi.org/10.1145/2629489")
            or an arXiv ID/URL (e.g. "2212.04089", "arXiv:2212.04089v2",
            "hep-th/9901001", or "https://arxiv.org/abs/2212.04089").
        citation_key: Optional custom BibTeX citation key (e.g. "ilharco2023task").
            If provided, replaces only the entry's citation key while leaving all
            retrieved metadata fields untouched.

    Returns:
        Official BibTeX entry string retrieved from doi.org or arxiv.org.
    """
    try:
        return fetch_bibtex(identifier, citation_key=citation_key)
    except (ValueError, UpstreamError) as exc:
        raise ToolError(str(exc)) from exc


def main() -> None:
    """Run the Verified BibTeX MCP server over stdio."""
    mcp.run()


if __name__ == "__main__":
    main()
