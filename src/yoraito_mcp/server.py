"""The one MCP server: every loaded pack's tools, resources and prompts, one audit log, one set of rules."""

from __future__ import annotations

import logging
import sys
from pathlib import Path

from mcp.server.mcpserver import MCPServer
from yoraito_core.mcp import ToolAudit, create_server, server_instructions
from yoraito_core.paths import app_dir

from . import __version__
from .registry import Loaded, apply, discover, load

SERVER_NAME = "yoraito-mcp"

PRODUCT = """\
yoraito-mcp serves the MCP tools of the Yoraito finance tools installed on this computer. Each installed tool \
adds a pack: tools named with its prefix (sync_ for yoraito-sync), a skill that teaches its workflow, and \
sometimes prompts. The tools read and write that tool's local data on this computer."""


def audit_path() -> Path:
    """``~/.yoraito/mcp/tool_calls.jsonl`` (``YORAITO_HOME`` moves it)."""
    return app_dir("mcp") / "tool_calls.jsonl"


def instructions(loaded: Loaded) -> str:
    lines = []
    if loaded.packs:
        lines.append("Installed tools:")
        for pack in loaded.packs:
            version = f" {pack.spec.version}" if pack.spec.version else ""
            line = f"- {pack.name}{version}, tools {pack.prefix}_*"
            if pack.spec.summary:
                line += f": {pack.spec.summary.rstrip('.')}."
            if pack.skills:
                line += " Skill: " + "; ".join(f"{s.uri} ({s.description.rstrip('.')})" for s in pack.skills) + "."
            lines.append(line)
        lines.append("Before you first use a tool's MCP tools in a conversation, read its skill resource: it gives "
                     "the workflow, the data it holds and which calls to confirm with the user first.")
    else:
        lines.append("No Yoraito tool with an MCP pack is installed, so there are no tools yet. A tool must be "
                     "installed in the same Python environment as yoraito-mcp; `yoraito-mcp list` shows what is found.")
    if loaded.skipped:
        lines.append("Installed but not loaded (if the user asks for these, say why):")
        lines.extend(f"- {s.name} ({s.prefix}_*): {s.reason}" for s in loaded.skipped)
    return server_instructions(PRODUCT, "\n".join(lines))


def build_server(loaded: Loaded) -> MCPServer:
    """The shared server for packs already loaded (and audited) by :func:`yoraito_mcp.registry.load`."""
    server = create_server(SERVER_NAME, instructions(loaded), version=__version__)
    for pack in loaded.packs:
        apply(pack, server)
    return server


def load_installed(audit: ToolAudit) -> Loaded:
    return load(discover(), audit)


def run_stdio(audit: ToolAudit | None = None) -> None:
    # stdout carries the protocol; everything else goes to stderr, and per-request HTTP logs are noise there.
    logging.basicConfig(level=logging.WARNING, stream=sys.stderr, format="%(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    audit = audit or ToolAudit(audit_path())
    loaded = load_installed(audit)
    names = ", ".join(p.name for p in loaded.packs) or "no packs"
    print(f"yoraito-mcp {__version__} on stdio: {names}, {len(loaded.tools)} tools", file=sys.stderr)
    build_server(loaded).run("stdio")
