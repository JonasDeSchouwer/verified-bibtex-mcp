"""Parsing, normalization, and validation for DOIs, arXiv IDs, and BibTeX."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal
from urllib.parse import quote, urlparse

# Valid DOI starts with "10.<4-9 digits>/<non-whitespace suffix>"
_DOI_PREFIX_RE = re.compile(
    r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)",
    re.IGNORECASE,
)
_DOI_BODY_RE = re.compile(r"^10\.\d{4,9}/\S+$")

# Modern arXiv IDs (YYMM.NNNN or YYMM.NNNNN, optional version vN)
_MODERN_ARXIV_RE = re.compile(r"^(?P<base>\d{4}\.\d{4,5})(?P<ver>v\d+)?$", re.IGNORECASE)
# Legacy arXiv IDs (archive[.subject-class]/YYMMNNN, optional version vN)
_LEGACY_ARXIV_RE = re.compile(
    r"^(?P<base>[a-z-]+(?:\.[a-z-]+)?/\d{7})(?P<ver>v\d+)?$",
    re.IGNORECASE,
)
_ARXIV_DOI_RE = re.compile(r"^10\.48550/arxiv\.(?P<id>.+)$", re.IGNORECASE)
_ARXIV_PREFIX_RE = re.compile(r"^arxiv:\s*", re.IGNORECASE)
_ARXIV_URL_PATH_RE = re.compile(
    r"^/(?:abs|pdf|html|bibtex|e-print)/(?P<id>.+?)(?:\.pdf)?/?$",
    re.IGNORECASE,
)

# BibTeX entry header: @article{some_key,
_BIBTEX_HEADER_RE = re.compile(r"^(@[A-Za-z]+\s*\{\s*)([^,\s]+)(\s*,)", re.DOTALL)
_SAFE_BIBTEX_KEY_RE = re.compile(r"^[A-Za-z0-9_.:+-]+$")
_UNSAFE_KEY_CHARS_RE = re.compile(r"[^A-Za-z0-9_.:+-]+")


@dataclass(frozen=True)
class ParsedIdentifier:
    """Normalized scholarly identifier for BibTeX retrieval."""

    kind: Literal["doi", "arxiv"]
    value: str
    doi: str | None = None
    arxiv_id: str | None = None


def parse_arxiv_id(raw: str) -> str | None:
    """Extract and normalize an arXiv ID from a bare ID, prefix, URL, or arXiv DOI.

    Returns ``None`` if ``raw`` is not a valid arXiv identifier.
    """
    text = raw.strip()
    if not text or any(ch.isspace() for ch in text):
        return None

    # Strip arXiv DOI form: 10.48550/arXiv.<id> or https://doi.org/10.48550/arXiv.<id>
    doi_candidate = _DOI_PREFIX_RE.sub("", text)
    doi_match = _ARXIV_DOI_RE.match(doi_candidate)
    if doi_match:
        text = doi_match.group("id")
    elif text.lower().startswith(("http://", "https://")):
        parsed = urlparse(text)
        host = (parsed.hostname or "").lower()
        if host not in {"arxiv.org", "www.arxiv.org", "export.arxiv.org"}:
            return None
        path_match = _ARXIV_URL_PATH_RE.match(parsed.path)
        if not path_match:
            return None
        text = path_match.group("id")
    else:
        text = _ARXIV_PREFIX_RE.sub("", text)

    modern = _MODERN_ARXIV_RE.match(text)
    if modern:
        ver = (modern.group("ver") or "").lower()
        return f"{modern.group('base')}{ver}"

    legacy = _LEGACY_ARXIV_RE.match(text)
    if legacy:
        base = legacy.group("base")
        ver = (legacy.group("ver") or "").lower()
        # Preserve canonical case on archive.SubjectClass if present, lowercase archive
        if "/" in base:
            archive, num = base.split("/", 1)
            if "." in archive:
                main, sub = archive.split(".", 1)
                archive = f"{main.lower()}.{sub}"
            else:
                archive = archive.lower()
            base = f"{archive}/{num}"
        return f"{base}{ver}"

    return None


def strip_arxiv_version(arxiv_id: str) -> str:
    """Return the versionless arXiv ID (e.g. ``2212.04089v2`` -> ``2212.04089``)."""
    return re.sub(r"v\d+$", "", arxiv_id, flags=re.IGNORECASE)


def parse_doi(raw: str) -> str | None:
    """Normalize and validate a DOI from a bare DOI, ``doi:`` prefix, or doi.org URL.

    Rejects path traversal, whitespace, control characters, and non-DOI schemes.
    Returns ``None`` if ``raw`` is not a valid DOI.
    """
    text = raw.strip()
    if not text:
        return None

    # Reject non-doi.org URLs explicitly
    if text.lower().startswith(("http://", "https://")):
        parsed = urlparse(text)
        host = (parsed.hostname or "").lower()
        if host not in {"doi.org", "dx.doi.org"}:
            return None
        text = parsed.path.lstrip("/")
    else:
        text = _DOI_PREFIX_RE.sub("", text)

    text = text.strip()
    if not _DOI_BODY_RE.match(text):
        return None
    if "\\" in text or any(ord(ch) < 32 or ord(ch) == 127 for ch in text):
        return None
    if ".." in text.split("/"):
        return None
    if text.startswith("10.") and "//" in text:
        return None

    return text


def parse_identifier(raw: str) -> ParsedIdentifier:
    """Parse an arbitrary DOI or arXiv identifier/URL into a normalized descriptor.

    Raises ``ValueError`` if ``raw`` is neither a valid DOI nor a valid arXiv ID/URL.
    """
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError("Identifier must be a non-empty DOI or arXiv ID/URL.")

    arxiv_id = parse_arxiv_id(raw)
    if arxiv_id is not None:
        base_id = strip_arxiv_version(arxiv_id)
        return ParsedIdentifier(
            kind="arxiv",
            value=arxiv_id,
            doi=f"10.48550/arXiv.{base_id}",
            arxiv_id=arxiv_id,
        )

    doi = parse_doi(raw)
    if doi is not None:
        return ParsedIdentifier(kind="doi", value=doi, doi=doi, arxiv_id=None)

    raise ValueError(
        f"Invalid identifier {raw!r}. Expected a DOI (e.g. '10.1145/2629489' or "
        "'https://doi.org/10.1145/2629489') or an arXiv ID/URL "
        "(e.g. '2212.04089', 'arXiv:2212.04089', or 'https://arxiv.org/abs/2212.04089')."
    )


def doi_to_url(doi: str) -> str:
    """Build a safe ``https://doi.org/...`` URL for a validated DOI."""
    encoded = quote(doi, safe="/:@-._~!$&'()*+,;=")
    return f"https://doi.org/{encoded}"


def validate_bibtex(raw_text: str) -> str:
    """Verify that an upstream response is a genuine BibTeX entry, not HTML or an error page."""
    text = raw_text.strip().lstrip("\ufeff").strip()
    if not text:
        raise ValueError("Upstream service returned an empty response instead of BibTeX.")

    lowered = text[:256].lower()
    if lowered.startswith(("<!doctype", "<html", "<?xml")):
        raise ValueError("Upstream service returned HTML/XML instead of BibTeX.")

    if not _BIBTEX_HEADER_RE.match(text) or not text.endswith("}"):
        raise ValueError("Upstream response does not look like a valid BibTeX entry.")

    return text


def validate_citation_key(citation_key: str) -> str:
    """Validate a caller-supplied BibTeX citation key."""
    key = citation_key.strip()
    if not key or not _SAFE_BIBTEX_KEY_RE.match(key):
        raise ValueError(
            f"Invalid citation_key {citation_key!r}. Use only ASCII letters, digits, "
            "and '_', '.', ':', '+', '-'."
        )
    return key


def apply_citation_key(bibtex: str, citation_key: str | None = None) -> str:
    """Optionally replace the BibTeX citation key without modifying any metadata fields.

    If ``citation_key`` is ``None``, only sanitizes broken URL keys returned by DataCite
    (e.g. ``https://doi.org/10.48550/arxiv.2212.04089`` -> ``10.48550_arxiv.2212.04089``).
    """
    match = _BIBTEX_HEADER_RE.match(bibtex)
    if not match:
        return bibtex

    existing_key = match.group(2)
    if citation_key is not None:
        new_key = validate_citation_key(citation_key)
    elif existing_key.lower().startswith(("http://", "https://")):
        stripped = _DOI_PREFIX_RE.sub("", existing_key)
        new_key = _UNSAFE_KEY_CHARS_RE.sub("_", stripped).strip("_") or "citation"
    else:
        return bibtex

    return f"{match.group(1)}{new_key}{match.group(3)}{bibtex[match.end():]}"
