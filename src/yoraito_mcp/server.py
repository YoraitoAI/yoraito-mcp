"""The one MCP server: every loaded pack's tools, resources and prompts, one audit log, one set of rules."""

from __future__ import annotations

import logging
import sys
from pathlib import Path

from mcp.server.mcpserver import MCPServer
from mcp.server.transport_security import TransportSecuritySettings
from starlette.applications import Starlette
from starlette.responses import JSONResponse
from starlette.routing import Mount, Route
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


def build_server(loaded: Loaded, *, auth=None, token_verifier=None) -> MCPServer:
    """The shared server for packs already loaded (and audited) by :func:`yoraito_mcp.registry.load`.

    ``auth`` and ``token_verifier`` are the HTTP resource-server settings from :mod:`yoraito_mcp.http`;
    without them the server is the local stdio one.
    """
    if auth is None:
        server = create_server(SERVER_NAME, instructions(loaded), version=__version__)
    else:
        server = MCPServer(name=SERVER_NAME, instructions=instructions(loaded), version=__version__,
                           auth=auth, token_verifier=token_verifier)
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


def build_http_app(loaded: Loaded, *, host: str = "127.0.0.1", auth=None, token_verifier=None,
                   allowed_hosts: list[str] | None = None) -> Starlette:
    """The streamable-HTTP app, with a public /health beside the authenticated MCP endpoint."""
    server = build_server(loaded, auth=auth, token_verifier=token_verifier)
    transport = None
    if allowed_hosts:
        transport = TransportSecuritySettings(enable_dns_rebinding_protection=True, allowed_hosts=allowed_hosts)
    mcp_app = server.streamable_http_app(host=host, transport_security=transport)

    async def health(request):
        return JSONResponse({"ok": True, "name": SERVER_NAME, "version": __version__,
                             "packs": [pack.name for pack in loaded.packs], "tools": len(loaded.tools)})

    # Health sits outside the MCP app so a load balancer can reach it without a bearer token.
    return Starlette(routes=[Route("/health", health, methods=["GET"]), Mount("/", app=mcp_app)])


def run_http(loaded: Loaded, host: str, port: int, *, auth=None, token_verifier=None,
             allowed_hosts: list[str] | None = None) -> None:
    """Serve streamable HTTP, for Claude.ai web and other remote MCP clients."""
    import uvicorn

    logging.basicConfig(level=logging.WARNING, stream=sys.stderr, format="%(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    app = build_http_app(loaded, host=host, auth=auth, token_verifier=token_verifier, allowed_hosts=allowed_hosts)
    print(f"yoraito-mcp {__version__} on http://{host}:{port}/mcp: "
          f"{', '.join(p.name for p in loaded.packs) or 'no packs'}, {len(loaded.tools)} tools", file=sys.stderr)
    uvicorn.run(app, host=host, port=port, log_level="warning")
