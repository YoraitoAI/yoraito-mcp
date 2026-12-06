"""Command line for yoraito-mcp.

    yoraito-mcp                      the MCP server on stdio (the AI client starts it)
    yoraito-mcp serve                the same server over streamable HTTP, for Claude.ai web
    yoraito-mcp list                 the installed packs: their tools, skills and prompts, and any that failed to load
    yoraito-mcp config [--client C]  the snippet that adds yoraito-mcp to Claude Desktop, Cursor and others
    yoraito-mcp log [-n 20]          the last tool calls, and whether the audit log is intact
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from yoraito_core.mcp import ToolAudit

from . import __version__
from .contract import CONTRACT_VERSION, ENTRY_POINT_GROUP
from .registry import Loaded

SERVER_KEY = "yoraito"

# Where each client keeps its MCP servers. The default form (mcpServers) covers most of them.
CLIENTS = {
    "json": "Claude Desktop (claude_desktop_config.json), Cursor (.cursor/mcp.json), Windsurf "
            "(mcp_config.json) and Claude Code (.mcp.json): merge this into the file.",
    "claude-code": "Claude Code: run this command.",
    "vscode": "VS Code: add this to .vscode/mcp.json.",
    "opencode": "OpenCode: add this to opencode.json.",
}


def command() -> list[str]:
    """How a client starts this server: the Python this command runs in, which is where the packs are installed."""
    return [sys.executable, "-m", "yoraito_mcp"]


def temporary_python(executable: str) -> bool:
    """True for uvx's and `uv run --with`'s throwaway environments in uv's cache, which uv may delete."""
    parts = {part.lower() for part in Path(executable).parts}
    return bool(parts & {"archive-v0", "builds-v0"})


def config_snippet(client: str = "json") -> str:
    cmd, *args = command()
    if client == "claude-code":
        return " ".join(["claude", "mcp", "add", SERVER_KEY, "--", *(_quote(part) for part in command())])
    if client == "vscode":
        body = {"servers": {SERVER_KEY: {"type": "stdio", "command": cmd, "args": args}}}
    elif client == "opencode":
        body = {"$schema": "https://opencode.ai/config.json",
                "mcp": {SERVER_KEY: {"type": "local", "command": command(), "enabled": True}}}
    else:
        body = {"mcpServers": {SERVER_KEY: {"command": cmd, "args": args}}}
    return json.dumps(body, indent=2)


def _quote(part: str) -> str:
    return f'"{part}"' if any(c in part for c in " \t") else part


def list_text(loaded: Loaded, audit_file: str) -> str:
    lines = [f"yoraito-mcp {__version__} (pack contract {CONTRACT_VERSION})", f"audit log: {audit_file}", ""]
    if not loaded.packs and not loaded.skipped:
        lines += [
            ("No packs installed. A Yoraito tool adds one with an entry point in the "
             f"{ENTRY_POINT_GROUP!r} group, and must be installed in the same Python environment as "
             "yoraito-mcp (see docs/packs.md).")
        ]
    for pack in loaded.packs:
        version = f" {pack.spec.version}" if pack.spec.version else ""
        lines.append(f"{pack.name}{version}  prefix {pack.prefix}_  ({pack.spec.source})")
        skill_uris = {s.uri for s in pack.skills}
        rows = ([("tool", t.name + ("  (read-only)" if t.read_only else "")) for t in pack.tools]
                + [("skill", s.uri) for s in pack.skills]
                + [("resource", r.uri) for r in pack.resources if r.uri not in skill_uris]
                + [("prompt", p.name) for p in pack.prompts])
        lines.extend(f"  {kind:<9}{value}" for kind, value in rows)
        lines.append("")
    if loaded.skipped:
        lines.append("Not loaded:")
        lines.extend(f"  {s.name} (prefix {s.prefix}): {s.reason}" for s in loaded.skipped)
    if loaded.packs:
        lines.append(f"{len(loaded.packs)} pack(s), {len(loaded.tools)} tool(s)")
    return "\n".join(lines).rstrip() + "\n"


def log_text(audit: ToolAudit, limit: int) -> str:
    intact, broken_at = audit.verify()
    lines = ["audit log intact" if intact else f"audit log BROKEN at line {broken_at}: edited or deleted entries"]
    for entry in audit.entries(limit):
        lines.append(f"{entry['finished_at'][:19]}  {entry['status']:<5}  {entry['tool']:<20}  "
                     f"{entry['summary'] or entry['error']}")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="yoraito-mcp", description="One MCP server for the installed Yoraito tools.")
    parser.add_argument("--version", action="version", version=f"yoraito-mcp {__version__}")
    parser.add_argument("action", nargs="?", default="run", choices=["run", "serve", "list", "config", "log"])
    parser.add_argument("--client", choices=list(CLIENTS), default="json", help="config: the client's format")
    parser.add_argument("-n", type=int, default=20, help="log: how many calls to show")
    parser.add_argument("--host", default=os.environ.get("YORAITO_MCP_HOST", "127.0.0.1"),
                        help="serve: interface to bind (default 127.0.0.1)")
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8000")),
                        help="serve: port (default 8000, or PORT)")
    parser.add_argument("--allow-unauthenticated", action="store_true",
                        help="serve: accept requests without a bearer token; local testing only")
    parser.add_argument("--allowed-host", action="append", default=None,
                        help="serve: Host header to accept; repeat, or set YORAITO_MCP_ALLOWED_HOSTS")
    args = parser.parse_args(argv)

    from .server import audit_path, load_installed, run_http, run_stdio

    if args.action == "run":
        run_stdio()
    elif args.action == "serve":
        from .http import (
            JWKSVerifier,
            allowed_hosts_from_env,
            auth_settings,
            settings_from_env,
        )

        config = settings_from_env()
        if config is None and not args.allow_unauthenticated:
            parser.error("serve needs YORAITO_MCP_ISSUER, YORAITO_MCP_JWKS_URL and "
                         "YORAITO_MCP_RESOURCE_URL; use --allow-unauthenticated only for a local test")
        audit = ToolAudit(audit_path())
        loaded = load_installed(audit)
        hosts = args.allowed_host or allowed_hosts_from_env()
        run_http(loaded, args.host, args.port, auth=auth_settings(config) if config else None,
                 token_verifier=JWKSVerifier(config) if config else None, allowed_hosts=hosts)
    elif args.action == "config":
        if temporary_python(sys.executable):
            print("Warning: this Python is a temporary uv environment and may be deleted. Install with "
                  "`uv tool install` and run `yoraito-mcp config` again, or use the uvx form in the README.",
                  file=sys.stderr)
        print(CLIENTS[args.client], file=sys.stderr)
        print(config_snippet(args.client))
    elif args.action == "list":
        path = audit_path()
        print(list_text(load_installed(ToolAudit(path)), str(path)), end="")
    elif args.action == "log":
        print(log_text(ToolAudit(audit_path()), max(1, args.n)), end="")


if __name__ == "__main__":
    main()
