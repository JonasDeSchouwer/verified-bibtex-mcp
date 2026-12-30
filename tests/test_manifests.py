"""Validation tests for plugin, marketplace, MCP registry, skill, and rule manifests."""

from __future__ import annotations

import base64
import json
import re
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from verified_bibtex_mcp import __version__

ROOT = Path(__file__).resolve().parent.parent
KEBAB_RE = re.compile(r"^[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?$")


def _load_json(rel_path: str) -> dict:
    return json.loads((ROOT / rel_path).read_text(encoding="utf-8"))


def _parse_frontmatter(path: Path) -> dict[str, str]:
    text = path.read_text(encoding="utf-8").replace("\r\n", "\n")
    assert text.startswith("---\n"), f"{path} missing opening YAML frontmatter"
    end = text.index("\n---\n", 4)
    fields: dict[str, str] = {}
    for line in text[4:end].split("\n"):
        if ":" in line:
            k, v = line.split(":", 1)
            fields[k.strip()] = v.strip()
    return fields


def test_versions_are_consistent() -> None:
    for rel in (
        "server.json",
        "plugin.json",
        ".cursor-plugin/plugin.json",
        ".claude-plugin/plugin.json",
    ):
        data = _load_json(rel)
        assert data["version"] == __version__, f"Version mismatch in {rel}"

    server_json = _load_json("server.json")
    assert server_json["packages"][0]["version"] == __version__

    claude_mkt = _load_json(".claude-plugin/marketplace.json")
    assert claude_mkt["plugins"][0]["version"] == __version__


def test_cursor_plugin_manifest_and_references() -> None:
    manifest = _load_json(".cursor-plugin/plugin.json")
    assert KEBAB_RE.match(manifest["name"])
    assert manifest["name"] == "verified-bibtex-mcp"
    assert manifest["license"] in {"MIT", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause"}

    for field in ("logo", "rules", "skills", "mcpServers"):
        target = ROOT / manifest[field]
        assert target.exists(), f".cursor-plugin/plugin.json {field} missing: {target}"


def test_agent_plugins_root_manifest() -> None:
    manifest = _load_json("plugin.json")
    assert manifest["$schema"] == "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json"
    assert KEBAB_RE.match(manifest["name"])
    allowed_keys = {
        "$schema",
        "name",
        "version",
        "description",
        "author",
        "homepage",
        "repository",
        "license",
        "keywords",
        "extensions",
    }
    assert set(manifest.keys()) <= allowed_keys


def test_claude_plugin_and_marketplace() -> None:
    plugin = _load_json(".claude-plugin/plugin.json")
    assert plugin["name"] == "verified-bibtex-mcp"
    assert (ROOT / plugin["skills"]).is_dir()
    assert (ROOT / plugin["mcpServers"]).is_file()

    mkt = _load_json(".claude-plugin/marketplace.json")
    assert mkt["name"] == "verified-bibtex-mcp"
    assert mkt["owner"]["name"]
    assert mkt["plugins"][0]["name"] == plugin["name"]
    assert mkt["plugins"][0]["source"].startswith("./")


def test_mcp_configs_match() -> None:
    cursor_mcp = _load_json("mcp.json")
    claude_mcp = _load_json(".mcp.json")
    assert cursor_mcp == claude_mcp
    srv = cursor_mcp["mcpServers"]["verified-bibtex"]
    assert srv["command"] == "uvx"
    assert srv["args"] == ["verified-bibtex-mcp"]


def test_official_mcp_registry_server_json_and_readme_marker() -> None:
    srv = _load_json("server.json")
    assert srv["name"] == "io.github.JonasDeSchouwer/verified-bibtex-mcp"
    assert len(srv["description"]) <= 100
    pkg = srv["packages"][0]
    assert pkg["registryType"] == "pypi"
    assert pkg["identifier"] == "verified-bibtex-mcp"
    assert pkg["runtimeHint"] == "uvx"
    assert pkg["transport"] == {"type": "stdio"}

    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert f"<!-- mcp-name: {srv['name']} -->" in readme

    # Verify Cursor install deep link decodes to valid JSON matching mcp.json
    match = re.search(r"https://cursor\.com/install-mcp\?[^\s)]+", readme)
    assert match is not None
    qs = parse_qs(urlparse(match.group(0)).query)
    decoded = json.loads(base64.b64decode(qs["config"][0]).decode("utf-8"))
    assert decoded == {"command": "uvx", "args": ["verified-bibtex-mcp"]}


def test_rule_and_skill_frontmatter() -> None:
    rule_fm = _parse_frontmatter(ROOT / "rules/verified-bibtex.mdc")
    assert rule_fm.get("description")

    skill_fm = _parse_frontmatter(ROOT / "skills/verified-bibtex/SKILL.md")
    assert skill_fm.get("name") == "verified-bibtex"
    assert skill_fm.get("description")
