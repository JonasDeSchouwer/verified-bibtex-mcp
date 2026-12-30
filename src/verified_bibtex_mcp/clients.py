"""HTTP clients for Crossref, OpenAlex, DOI content negotiation, and arXiv BibTeX."""

from __future__ import annotations

import os
import re
import time
from typing import Any, Literal

import httpx

from verified_bibtex_mcp import __version__
from verified_bibtex_mcp.identifiers import (
    apply_citation_key,
    doi_to_url,
    parse_arxiv_id,
    parse_doi,
    parse_identifier,
    strip_arxiv_version,
    validate_bibtex,
)

REPO_URL = "https://github.com/JonasDeSchouwer/verified-bibtex-mcp"
CROSSREF_WORKS_URL = "https://api.crossref.org/works"
OPENALEX_WORKS_URL = "https://api.openalex.org/works"
OPENALEX_SELECT_FIELDS = (
    "id,doi,title,publication_year,cited_by_count,type,authorships,primary_location,ids"
)

DEFAULT_TIMEOUT = 20.0
MAX_RETRIES = 2
RETRYABLE_STATUS_CODES = frozenset({429, 500, 502, 503, 504})

SearchSource = Literal["all", "crossref", "openalex"]


class UpstreamError(RuntimeError):
    """Raised when an upstream scholarly infrastructure API fails."""


def build_user_agent(mailto: str | None = None) -> str:
    """Build a polite-pool User-Agent string for Crossref and OpenAlex."""
    contact = (
        mailto
        if mailto is not None
        else os.environ.get("CROSSREF_MAILTO") or os.environ.get("VERIFIED_BIBTEX_MAILTO")
    )
    contact = contact.strip() if contact else ""
    if contact:
        return f"verified-bibtex-mcp/{__version__} ({REPO_URL}; mailto:{contact})"
    return f"verified-bibtex-mcp/{__version__} ({REPO_URL})"


def _retry_delay(response: httpx.Response | None, attempt: int) -> float:
    if response is not None:
        retry_after = response.headers.get("Retry-After")
        if retry_after:
            try:
                return min(max(float(retry_after), 0.1), 5.0)
            except ValueError:
                pass
    return 0.5 * (2**attempt)


def _get_with_retry(
    client: httpx.Client,
    url: str,
    *,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    max_retries: int = MAX_RETRIES,
) -> httpx.Response:
    """Perform an HTTP GET with bounded retries on transient network / 429 / 5xx errors."""
    last_exc: Exception | None = None
    last_response: httpx.Response | None = None

    for attempt in range(max_retries + 1):
        try:
            response = client.get(url, params=params, headers=headers)
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            last_exc = exc
            if attempt < max_retries:
                time.sleep(_retry_delay(None, attempt))
                continue
            raise UpstreamError(f"Network error contacting {url}: {exc}") from exc

        if response.status_code in RETRYABLE_STATUS_CODES and attempt < max_retries:
            last_response = response
            time.sleep(_retry_delay(response, attempt))
            continue

        return response

    if last_response is not None:
        return last_response
    raise UpstreamError(f"Failed contacting {url}: {last_exc}")


def _extract_crossref_year(item: dict[str, Any]) -> int | None:
    for field in ("published", "published-print", "published-online", "issued", "created"):
        container = item.get(field)
        if not isinstance(container, dict):
            continue
        date_parts = container.get("date-parts")
        if (
            isinstance(date_parts, list)
            and date_parts
            and isinstance(date_parts[0], list)
            and date_parts[0]
            and isinstance(date_parts[0][0], int)
        ):
            return date_parts[0][0]
    return None


def _extract_crossref_first_str(values: Any) -> str | None:
    if isinstance(values, list):
        for val in values:
            if isinstance(val, str) and val.strip():
                return val.strip()
    elif isinstance(values, str) and values.strip():
        return values.strip()
    return None


def _extract_crossref_authors(item: dict[str, Any]) -> list[str]:
    authors: list[str] = []
    for author in item.get("author") or []:
        if not isinstance(author, dict):
            continue
        given = (author.get("given") or "").strip()
        family = (author.get("family") or "").strip()
        full_name = f"{given} {family}".strip()
        if full_name:
            authors.append(full_name)
        elif isinstance(author.get("name"), str) and author["name"].strip():
            authors.append(author["name"].strip())
    return authors


def _normalize_crossref_item(item: dict[str, Any]) -> dict[str, Any]:
    raw_doi = item.get("DOI")
    doi = parse_doi(raw_doi) if isinstance(raw_doi, str) else None
    arxiv_id = parse_arxiv_id(doi) if doi else None
    return {
        "title": _extract_crossref_first_str(item.get("title")) or "",
        "doi": doi,
        "arxiv_id": arxiv_id,
        "authors": _extract_crossref_authors(item),
        "year": _extract_crossref_year(item),
        "venue": _extract_crossref_first_str(item.get("container-title")),
        "type": item.get("type") if isinstance(item.get("type"), str) else None,
        "citation_count": (
            item.get("is-referenced-by-count")
            if isinstance(item.get("is-referenced-by-count"), int)
            else None
        ),
        "sources": ["crossref"],
    }


def _extract_openalex_arxiv_id(work: dict[str, Any], doi: str | None) -> str | None:
    if doi:
        from_doi = parse_arxiv_id(doi)
        if from_doi:
            return from_doi
    primary_location = work.get("primary_location")
    if isinstance(primary_location, dict):
        for key in ("landing_page_url", "pdf_url"):
            url = primary_location.get(key)
            if isinstance(url, str):
                aid = parse_arxiv_id(url)
                if aid:
                    return aid
    return None


def _normalize_openalex_item(work: dict[str, Any]) -> dict[str, Any]:
    raw_doi = work.get("doi")
    doi = parse_doi(raw_doi) if isinstance(raw_doi, str) else None
    arxiv_id = _extract_openalex_arxiv_id(work, doi)

    authors: list[str] = []
    for authorship in work.get("authorships") or []:
        if not isinstance(authorship, dict):
            continue
        author_obj = authorship.get("author")
        if isinstance(author_obj, dict):
            name = author_obj.get("display_name")
            if isinstance(name, str) and name.strip():
                authors.append(name.strip())

    venue: str | None = None
    primary_location = work.get("primary_location")
    if isinstance(primary_location, dict):
        source = primary_location.get("source")
        if isinstance(source, dict):
            display_name = source.get("display_name")
            if isinstance(display_name, str) and display_name.strip():
                venue = display_name.strip()

    year = work.get("publication_year")
    cited = work.get("cited_by_count")
    return {
        "title": (work.get("title") or "").strip(),
        "doi": doi,
        "arxiv_id": arxiv_id,
        "authors": authors,
        "year": year if isinstance(year, int) else None,
        "venue": venue,
        "type": work.get("type") if isinstance(work.get("type"), str) else None,
        "citation_count": cited if isinstance(cited, int) else None,
        "sources": ["openalex"],
    }


def _sanitize_openalex_filter_value(value: str) -> str:
    # OpenAlex filter clauses are comma-separated and key:value colon-separated.
    cleaned = re.sub(r"[,:|]+", " ", value).strip()
    return re.sub(r"\s+", " ", cleaned)


def search_crossref(
    query: str,
    *,
    author: str | None = None,
    year: int | None = None,
    limit: int = 5,
    client: httpx.Client | None = None,
) -> list[dict[str, Any]]:
    """Search Crossref works API and return normalized paper records."""
    params: dict[str, Any] = {
        "query.bibliographic": query,
        "rows": limit,
    }
    if author and author.strip():
        params["query.author"] = author.strip()
    if year is not None:
        params["filter"] = f"from-pub-date:{year}-01-01,until-pub-date:{year}-12-31"

    owns_client = client is None
    http = client or httpx.Client(
        timeout=DEFAULT_TIMEOUT,
        follow_redirects=True,
        headers={"User-Agent": build_user_agent()},
    )
    try:
        response = _get_with_retry(http, CROSSREF_WORKS_URL, params=params)
        if response.status_code >= 400:
            raise UpstreamError(
                f"Crossref API returned HTTP {response.status_code}: {response.text[:200].strip()}"
            )
        payload = response.json()
    except ValueError as exc:
        raise UpstreamError(f"Crossref API returned invalid JSON: {exc}") from exc
    finally:
        if owns_client:
            http.close()

    items = payload.get("message", {}).get("items", [])
    if not isinstance(items, list):
        return []
    return [_normalize_crossref_item(item) for item in items if isinstance(item, dict)]


def search_openalex(
    query: str,
    *,
    author: str | None = None,
    year: int | None = None,
    limit: int = 5,
    client: httpx.Client | None = None,
) -> list[dict[str, Any]]:
    """Search OpenAlex works API and return normalized paper records."""
    params: dict[str, Any] = {
        "search": query,
        "per-page": limit,
        "select": OPENALEX_SELECT_FIELDS,
    }
    filters: list[str] = []
    if year is not None:
        filters.append(f"publication_year:{year}")
    if author and author.strip():
        safe_author = _sanitize_openalex_filter_value(author)
        if safe_author:
            filters.append(f"raw_author_name.search:{safe_author}")
    if filters:
        params["filter"] = ",".join(filters)

    api_key = os.environ.get("OPENALEX_API_KEY", "").strip()
    if api_key:
        params["api_key"] = api_key

    owns_client = client is None
    http = client or httpx.Client(
        timeout=DEFAULT_TIMEOUT,
        follow_redirects=True,
        headers={"User-Agent": build_user_agent()},
    )
    try:
        response = _get_with_retry(http, OPENALEX_WORKS_URL, params=params)
        if response.status_code >= 400:
            raise UpstreamError(
                f"OpenAlex API returned HTTP {response.status_code}: {response.text[:200].strip()}"
            )
        payload = response.json()
    except ValueError as exc:
        raise UpstreamError(f"OpenAlex API returned invalid JSON: {exc}") from exc
    finally:
        if owns_client:
            http.close()

    items = payload.get("results", [])
    if not isinstance(items, list):
        return []
    return [_normalize_openalex_item(item) for item in items if isinstance(item, dict)]


def _dedupe_key(record: dict[str, Any]) -> str:
    doi = record.get("doi")
    if isinstance(doi, str) and doi:
        return f"doi:{doi.lower()}"
    arxiv_id = record.get("arxiv_id")
    if isinstance(arxiv_id, str) and arxiv_id:
        return f"arxiv:{strip_arxiv_version(arxiv_id).lower()}"
    norm_title = re.sub(r"[^a-z0-9]+", " ", (record.get("title") or "").lower()).strip()
    return f"title:{norm_title}:{record.get('year') or ''}"


def _merge_records(existing: dict[str, Any], incoming: dict[str, Any]) -> dict[str, Any]:
    merged = dict(existing)
    for src in incoming.get("sources") or []:
        if src not in merged["sources"]:
            merged["sources"] = [*merged["sources"], src]

    for field in ("title", "doi", "arxiv_id", "year", "venue", "type"):
        if not merged.get(field) and incoming.get(field):
            merged[field] = incoming[field]

    if len(incoming.get("authors") or []) > len(merged.get("authors") or []):
        merged["authors"] = incoming["authors"]

    c_existing = merged.get("citation_count")
    c_incoming = incoming.get("citation_count")
    if isinstance(c_incoming, int) and (c_existing is None or c_incoming > c_existing):
        merged["citation_count"] = c_incoming

    return merged


def _title_relevance_score(query: str, record: dict[str, Any]) -> tuple[float, int, int]:
    """Score merged candidates so exact/high-overlap matches beat unrelated hits from one backend."""
    q_norm = re.sub(r"[^a-z0-9]+", " ", query.lower()).strip()
    t_norm = re.sub(r"[^a-z0-9]+", " ", (record.get("title") or "").lower()).strip()
    if not q_norm or not t_norm:
        title_score = 0.0
    elif q_norm == t_norm:
        title_score = 3.0
    elif q_norm in t_norm or t_norm in q_norm:
        title_score = 2.0
    else:
        q_tokens = set(q_norm.split())
        t_tokens = set(t_norm.split())
        overlap = len(q_tokens & t_tokens)
        precision = overlap / len(t_tokens) if t_tokens else 0.0
        recall = overlap / len(q_tokens) if q_tokens else 0.0
        title_score = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0

    multi_source = 1 if len(record.get("sources") or []) > 1 else 0
    citations = record.get("citation_count") if isinstance(record.get("citation_count"), int) else 0
    return (round(title_score, 4), multi_source, citations)


def search_papers(
    query: str,
    *,
    author: str | None = None,
    year: int | None = None,
    limit: int = 5,
    source: SearchSource = "all",
    client: httpx.Client | None = None,
) -> dict[str, Any]:
    """Search Crossref and/or OpenAlex for scholarly papers and merge/deduplicate results."""
    cleaned_query = query.strip()
    if not cleaned_query:
        raise ValueError("Search query must be non-empty.")

    if limit < 1 or limit > 20:
        raise ValueError("limit must be between 1 and 20.")

    if year is not None and (year < 1400 or year > 2100):
        raise ValueError("year must be a four-digit year between 1400 and 2100.")

    if source not in ("all", "crossref", "openalex"):
        raise ValueError(f"Unsupported source {source!r}. Expected 'all', 'crossref', or 'openalex'.")

    owns_client = client is None
    http = client or httpx.Client(
        timeout=DEFAULT_TIMEOUT,
        follow_redirects=True,
        headers={"User-Agent": build_user_agent()},
    )

    backends = ["crossref", "openalex"] if source == "all" else [source]
    raw_lists: list[list[dict[str, Any]]] = []
    sources_succeeded: list[str] = []
    warnings: list[str] = []

    try:
        for backend in backends:
            try:
                if backend == "crossref":
                    rows = search_crossref(
                        cleaned_query, author=author, year=year, limit=limit, client=http
                    )
                else:
                    rows = search_openalex(
                        cleaned_query, author=author, year=year, limit=limit, client=http
                    )
                raw_lists.append(rows)
                sources_succeeded.append(backend)
            except UpstreamError as exc:
                warnings.append(f"{backend}: {exc}")
    finally:
        if owns_client:
            http.close()

    if not sources_succeeded:
        raise UpstreamError("; ".join(warnings) or "All bibliography search backends failed.")

    merged_by_key: dict[str, dict[str, Any]] = {}
    ordered_keys: list[str] = []
    max_len = max((len(lst) for lst in raw_lists), default=0)
    for idx in range(max_len):
        for lst in raw_lists:
            if idx >= len(lst):
                continue
            rec = lst[idx]
            key = _dedupe_key(rec)
            if key in merged_by_key:
                merged_by_key[key] = _merge_records(merged_by_key[key], rec)
            else:
                merged_by_key[key] = rec
                ordered_keys.append(key)

    candidates = [merged_by_key[k] for k in ordered_keys]
    if len(sources_succeeded) > 1:
        candidates.sort(
            key=lambda rec: _title_relevance_score(cleaned_query, rec),
            reverse=True,
        )
    results = candidates[:limit]

    payload: dict[str, Any] = {
        "query": cleaned_query,
        "sources_queried": sources_succeeded,
        "results": results,
    }
    if warnings:
        payload["warnings"] = warnings
    return payload


def _fetch_doi_bibtex(http: httpx.Client, doi: str) -> str:
    url = doi_to_url(doi)
    response = _get_with_retry(
        http,
        url,
        headers={"Accept": "application/x-bibtex; charset=utf-8"},
    )
    if response.status_code == 404:
        raise ValueError(f"DOI not found: {doi}")
    if response.status_code == 406:
        raise UpstreamError(
            f"DOI {doi} resolved, but the publisher/registrar does not serve BibTeX via content negotiation."
        )
    if response.status_code >= 400:
        raise UpstreamError(
            f"DOI resolver returned HTTP {response.status_code} for {doi}."
        )
    decoded = response.content.decode("utf-8", errors="replace")
    return validate_bibtex(decoded)


def _fetch_arxiv_bibtex(http: httpx.Client, arxiv_id: str) -> str:
    url = f"https://arxiv.org/bibtex/{arxiv_id}"
    response = _get_with_retry(http, url)
    if response.status_code == 404:
        raise ValueError(f"arXiv paper not found: {arxiv_id}")
    if response.status_code >= 400:
        raise UpstreamError(
            f"arXiv BibTeX endpoint returned HTTP {response.status_code} for {arxiv_id}."
        )
    decoded = response.content.decode("utf-8", errors="replace")
    return validate_bibtex(decoded)


def fetch_bibtex(
    identifier: str,
    *,
    citation_key: str | None = None,
    client: httpx.Client | None = None,
) -> str:
    """Retrieve an official BibTeX entry from DOI or arXiv infrastructure.

    Never fabricates or reconstructs bibliographic metadata.
    """
    parsed = parse_identifier(identifier)

    owns_client = client is None
    http = client or httpx.Client(
        timeout=DEFAULT_TIMEOUT,
        follow_redirects=True,
        headers={"User-Agent": build_user_agent()},
    )
    try:
        if parsed.kind == "arxiv":
            assert parsed.arxiv_id is not None
            try:
                raw_bibtex = _fetch_arxiv_bibtex(http, parsed.arxiv_id)
            except (UpstreamError, ValueError) as arxiv_exc:
                # Fall back to DataCite DOI content negotiation for arXiv papers
                if parsed.doi is None:
                    raise
                try:
                    raw_bibtex = _fetch_doi_bibtex(http, parsed.doi)
                except Exception as doi_exc:
                    raise UpstreamError(
                        f"Could not retrieve BibTeX for arXiv:{parsed.arxiv_id} "
                        f"(arXiv error: {arxiv_exc}; DataCite DOI error: {doi_exc})"
                    ) from doi_exc
        else:
            assert parsed.doi is not None
            raw_bibtex = _fetch_doi_bibtex(http, parsed.doi)
    finally:
        if owns_client:
            http.close()

    return apply_citation_key(raw_bibtex, citation_key=citation_key)
