"""Tests for MCP server registration, tool annotations, and metadata."""

import asyncio

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from verified_bibtex_mcp import __version__, server


def test_server_metadata_and_instructions() -> None:
    assert server.mcp.name == "verified-bibtex-mcp"
    assert server.mcp.instructions is not None
    assert "Never invent" in server.mcp.instructions
    assert __version__ == "0.1.1"


def test_registered_tools_and_annotations() -> None:
    tools = asyncio.run(server.mcp.list_tools())
    by_name = {tool.name: tool.model_dump(by_alias=True, exclude_none=True) for tool in tools}
    assert set(by_name.keys()) == {"search_paper", "get_bibtex"}

    for tool_name in ("search_paper", "get_bibtex"):
        dumped = by_name[tool_name]
        assert dumped["annotations"] == {
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": True,
        }

    search_props = by_name["search_paper"]["inputSchema"]["properties"]
    assert {"query", "author", "year", "limit", "source"} <= set(search_props.keys())

    bibtex_props = by_name["get_bibtex"]["inputSchema"]["properties"]
    assert {"identifier", "citation_key"} <= set(bibtex_props.keys())


def test_tool_validation_errors_surface_as_tool_error() -> None:
    with pytest.raises(ToolError, match="Invalid identifier"):
        asyncio.run(server.mcp.call_tool("get_bibtex", {"identifier": "not-a-valid-id"}))

    with pytest.raises(ToolError, match="Search query must be non-empty"):
        asyncio.run(server.mcp.call_tool("search_paper", {"query": "   "}))
