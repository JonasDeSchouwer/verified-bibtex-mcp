<!-- mcp-name: io.github.JonasDeSchouwer/verified-bibtex-mcp -->

# Verified BibTeX MCP (`verified-bibtex-mcp`)

An MCP (Model Context Protocol) server — plus ready-to-install agent skills and rules — that searches **Crossref** and **OpenAlex** for scholarly papers and fetches authoritative BibTeX directly from **DOI** (`doi.org`) and **arXiv** (`arxiv.org/bibtex`) infrastructure.

**Core rule:** it never generates, guesses, or reconstructs bibliographic metadata. Every BibTeX entry comes verbatim from upstream scholarly infrastructure.

[![Add to Cursor](https://cursor.com/deeplink/mcp-install-dark.svg)](https://cursor.com/install-mcp?name=verified-bibtex&config=eyJjb21tYW5kIjoidXZ4IiwiYXJncyI6WyJ2ZXJpZmllZC1iaWJ0ZXgtbWNwIl19)
[![JonasDeSchouwer/verified-bibtex-mcp MCP server](https://glama.ai/mcp/servers/JonasDeSchouwer/verified-bibtex-mcp/badges/score.svg)](https://glama.ai/mcp/servers/JonasDeSchouwer/verified-bibtex-mcp)

---

## Features

- **`search_paper`** — Queries **Crossref** and **OpenAlex** (deduplicated, with graceful fallback if one backend is temporarily unavailable), returning `title`, `doi`, `arxiv_id`, `authors`, `year`, `venue`, `type`, `citation_count`, and `sources`, with optional `author`, `year`, `limit`, and `source` filters.
- **`get_bibtex`** — Fetches verbatim BibTeX from **DOI content negotiation** (`doi.org`) or **arXiv** (`arxiv.org/bibtex` with DataCite DOI fallback). Accepts bare DOIs, `doi:` prefixes, `doi.org` URLs, modern/legacy arXiv IDs, and `arxiv.org` URLs, validates that responses are genuine BibTeX, and supports an optional `citation_key` override without altering any metadata fields.
- **Read-only MCP Tool Annotations** — Both tools advertise `readOnlyHint=True`, `destructiveHint=False`, `idempotentHint=True`, and `openWorldHint=True`, plus protocol-level MCP `instructions` so any MCP client knows to avoid hallucinating citations.
- **Cross-platform Skill & Cursor Rule** — Bundles [`skills/verified-bibtex/SKILL.md`](skills/verified-bibtex/SKILL.md) (Agent Skills standard) and [`rules/verified-bibtex.mdc`](rules/verified-bibtex.mdc) (Cursor rule) alongside Cursor, Claude Code, and Agent Plugins manifests.
- **Zero required API keys** — Works out of the box via `uvx verified-bibtex-mcp`. Optional `CROSSREF_MAILTO` and `OPENALEX_API_KEY` environment variables are supported for higher rate limits.

---

## Installation

Requires [`uv`](https://docs.astral.sh/uv/getting-started/installation/) (which provides `uvx`).

### Cursor

- **One-click MCP install:** Click the **Add to Cursor** button above (or open `cursor://anysphere.cursor-deeplink/mcp/install?name=verified-bibtex&config=eyJjb21tYW5kIjoidXZ4IiwiYXJncyI6WyJ2ZXJpZmllZC1iaWJ0ZXgtbWNwIl19`).
- **Cursor Marketplace plugin** (includes the MCP server, the `verified-bibtex` skill, and the `.bib`/`.tex` rule): Search for **Verified BibTeX** in Cursor's Marketplace once approved, or test locally by cloning this repository into `~/.cursor/plugins/local/verified-bibtex-mcp`.
- **Manual `.cursor/mcp.json` or `~/.cursor/mcp.json`:**
  ```json
  {
    "mcpServers": {
      "verified-bibtex": {
        "command": "uvx",
        "args": ["verified-bibtex-mcp"]
      }
    }
  }
  ```

### Claude Code (Plugin + Skill + MCP)

Install the full Claude Code plugin (MCP server + `verified-bibtex` skill) directly from GitHub:

```text
/plugin marketplace add JonasDeSchouwer/verified-bibtex-mcp
/plugin install verified-bibtex-mcp@verified-bibtex-mcp
```

Or add only the MCP server via CLI:

```bash
claude mcp add verified-bibtex -- uvx verified-bibtex-mcp
```

### Claude Desktop, VS Code, Windsurf, Zed, Codex, and other MCP clients

Add the server to your client's MCP configuration file:

```json
{
  "mcpServers": {
    "verified-bibtex": {
      "command": "uvx",
      "args": ["verified-bibtex-mcp"]
    }
  }
}
```

For **VS Code** (`.vscode/mcp.json`), wrap the entry under `"servers"` instead of `"mcpServers"`:

```json
{
  "servers": {
    "verified-bibtex": {
      "type": "stdio",
      "command": "uvx",
      "args": ["verified-bibtex-mcp"]
    }
  }
}
```

### Agent Skill (Cursor, Claude Code, Codex, Copilot, Gemini CLI)

To install the [`verified-bibtex`](skills/verified-bibtex/SKILL.md) skill into any compatible agent CLI/IDE:

```bash
npx skills add JonasDeSchouwer/verified-bibtex-mcp
```

---

## Optional Environment Variables

No credentials are required. For heavier usage you may optionally set:

| Variable | Purpose |
| :--- | :--- |
| `CROSSREF_MAILTO` | Contact email appended to the `User-Agent` header for Crossref and OpenAlex polite pools (defaults to the repository URL). |
| `OPENALEX_API_KEY` | Optional free [OpenAlex API key](https://openalex.org/settings/api) for a dedicated daily quota instead of the shared IP budget. |

Example with optional environment variables:

```json
{
  "mcpServers": {
    "verified-bibtex": {
      "command": "uvx",
      "args": ["verified-bibtex-mcp"],
      "env": {
        "CROSSREF_MAILTO": "you@example.com"
      }
    }
  }
}
```

---

## Tools

### `search_paper`

Search Crossref and OpenAlex for scholarly papers.

| Parameter | Type | Default | Description |
| :--- | :--- | :--- | :--- |
| `query` | `string` | *(required)* | Paper title or bibliographic query |
| `author` | `string \| null` | `null` | Optional author name filter |
| `year` | `integer \| null` | `null` | Optional four-digit publication year filter |
| `limit` | `integer` | `5` | Maximum deduplicated results (`1`–`20`) |
| `source` | `"all" \| "crossref" \| "openalex"` | `"all"` | Which index(es) to query |

Returns deduplicated results with `title`, `doi`, `arxiv_id`, `authors`, `year`, `venue`, `type`, `citation_count`, and `sources`.

### `get_bibtex`

Fetch verbatim BibTeX from DOI content negotiation (`doi.org`) or arXiv (`arxiv.org/bibtex` with DataCite DOI fallback).

| Parameter | Type | Default | Description |
| :--- | :--- | :--- | :--- |
| `identifier` | `string` | *(required)* | DOI (`10.1145/2629489`), DOI URL, arXiv ID (`2212.04089`, `arXiv:2212.04089v2`, `hep-th/9901001`), or arXiv URL |
| `citation_key` | `string \| null` | `null` | Optional custom BibTeX key (replaces only the citation key; all metadata fields stay verbatim) |

---

## Try It on Glama

You can inspect **`verified-bibtex-mcp`** on the [Glama MCP server directory](https://glama.ai/mcp/servers/JonasDeSchouwer/verified-bibtex-mcp) before installing it to:

- browse the server's tools and check its [quality score](https://glama.ai/mcp/servers/JonasDeSchouwer/verified-bibtex-mcp/score)
- test the server online using [MCP Inspector](https://glama.ai/mcp/inspector)

---

## Development

```bash
uv sync
uv run pytest
```

Run the server locally over stdio:

```bash
uv run verified-bibtex-mcp
```

## License

MIT — see [LICENSE](LICENSE).
