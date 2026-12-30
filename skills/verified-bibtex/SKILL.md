---
name: verified-bibtex
description: Find scholarly papers via Crossref and OpenAlex and insert verified BibTeX entries from DOI or arXiv infrastructure without hallucinating citations. Use whenever adding, formatting, checking, or updating references in .bib, .tex, Markdown, Quarto, or academic documents.
---

# Verified BibTeX

Use the `verified-bibtex` MCP tools (`search_paper` and `get_bibtex`) for every academic citation so bibliographic metadata comes verbatim from Crossref, OpenAlex, DOI content negotiation, or arXiv — never from model memory.

## When to use

- Adding a new citation or BibTeX entry to a `.bib` file or LaTeX/Markdown/Quarto document
- Converting a paper title, DOI, or arXiv link into a BibTeX entry
- Looking up the authoritative DOI or published venue for a paper mentioned in text
- Replacing incomplete or unverified BibTeX entries with authoritative records

## Workflow

1. **Locate the authoritative identifier (`search_paper`)**
   - Call `search_paper` with the paper's `query` (title or bibliographic reference).
   - Add `author` and/or `year` if the title is short or common.
   - Inspect `title`, `authors`, `year`, `venue`, `type`, and `citation_count` to select the exact work.
   - When both a preprint and a peer-reviewed conference/journal publication appear, prefer the peer-reviewed record unless the user asks for the arXiv version.
2. **Retrieve official BibTeX (`get_bibtex`)**
   - Pass the verified `doi` or `arxiv_id` returned by `search_paper` (or a DOI / arXiv URL supplied by the user) to `get_bibtex`.
   - If the repository follows a citation-key convention (e.g., `firstauthor2023keyword`), pass `citation_key` so only the entry key is customized while every metadata field stays verbatim.
3. **Handle non-DOI / non-arXiv sources honestly**
   - If `search_paper` finds no authoritative DOI or arXiv record (for instance, a website, dataset portal, software repo, or unpublished note), tell the user clearly instead of guessing a DOI or fabricating fields.

## Guardrails

- Never invent, guess, or complete DOIs, arXiv IDs, author lists, page numbers, venues, or years from memory.
- Do not silently alter bibliographic fields returned by `get_bibtex`.
- If `get_bibtex` fails for an identifier, report the failure and search for an alternate authoritative identifier rather than reconstructing the BibTeX entry by hand.
