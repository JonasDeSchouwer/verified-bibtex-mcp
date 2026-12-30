# Changelog

All notable changes to `verified-bibtex-mcp` will be documented in this file.

## [0.1.1] - 2026-12-30

### Fixed
- Surface actionable validation and upstream API error messages directly to MCP clients via `ToolError` instead of being masked as generic tool crashes by `mcp` 2.x.

## [0.1.0] - 2026-12-30

### Added
- `search_paper` tool querying both Crossref and OpenAlex with deduplication, `author`/`year`/`limit`/`source` filters, and rich metadata (`venue`, `type`, `citation_count`, `arxiv_id`, `sources`).
- `get_bibtex` tool fetching verbatim BibTeX from DOI content negotiation (`doi.org`) and arXiv (`arxiv.org/bibtex` with DataCite fallback), supporting bare IDs, prefixes, full URLs, validation, and optional `citation_key` customization.
- Read-only MCP `ToolAnnotations` and protocol-level server `instructions`.
- Polite-pool `User-Agent` headers (`CROSSREF_MAILTO`, `OPENALEX_API_KEY`) and retry/backoff resilience via `httpx`.
- Packaging for PyPI (`uvx`), Official MCP Registry (`server.json`), Cursor Marketplace (`.cursor-plugin/plugin.json`, `mcp.json`, `rules/verified-bibtex.mdc`), Claude Code Marketplace (`.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json`, `.mcp.json`), and Agent Plugins / Agent Skills (`plugin.json`, `skills/verified-bibtex/SKILL.md`).
