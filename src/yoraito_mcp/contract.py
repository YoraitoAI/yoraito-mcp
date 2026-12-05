"""The pack contract: what a Yoraito tool adds so yoraito-mcp serves its MCP tools.

A pack is one function in the tool's package, advertised by an entry point in
the tool's ``pyproject.toml``::

    [project.entry-points."yoraito.mcp_packs"]
    sync = "yoraito_sync.mcp_server:register"

* The entry point's name is the pack's **prefix**. Every tool the pack adds is
  named ``<prefix>_<something>`` (``sync_pull``), so two packs cannot clash.
  A prefix is lowercase letters and digits, starting with a letter.
* The pack's **name** and **version** are its distribution's (``yoraito-sync``,
  ``0.1.0``); its one-line summary is the distribution's ``description``.
* yoraito-mcp calls ``register(server, context)`` once, at startup, and adds
  what it registered to the shared server only if it returns normally.

Packs do not import this module. ``server`` and ``context`` are passed in and
used by duck typing, so a tool can offer a pack without depending on
yoraito-mcp. The classes below document exactly what they provide.

Contract version 1. The number goes up only when something a pack relies on
changes incompatibly; additions keep it. A pack written for a later contract
says so with an attribute on its function (``register.yoraito_mcp_contract = 2``);
an older yoraito-mcp then skips it with a message instead of half-loading it.
"""

from __future__ import annotations

import logging
import os
import re
from collections.abc import Callable
from dataclasses import dataclass
from importlib.resources.abc import Traversable
from typing import Any, Protocol, TypeVar

from yoraito_core.mcp import ToolAudit

CONTRACT_VERSION = 1
ENTRY_POINT_GROUP = "yoraito.mcp_packs"
# Optional attribute on a pack's register function: the contract it was written for (default 1).
CONTRACT_ATTRIBUTE = "yoraito_mcp_contract"
PREFIX = re.compile(r"^[a-z][a-z0-9]{0,23}$")
SKILL_URI = "yoraito://skills/{name}"

F = TypeVar("F", bound=Callable[..., Any])


class PackServer(Protocol):
    """The ``server`` a pack's ``register`` receives.

    ``tool``, ``resource`` and ``prompt`` take the same arguments as
    ``mcp.server.mcpserver.MCPServer``'s decorators, so code written for a
    standalone MCPServer works unchanged. Differences:

    * ``tool``: the name must start with ``<prefix>_``, and the function must be
      synchronous (``yoraito_core.mcp.audited`` wraps sync functions only).
      yoraito-mcp wraps every tool in ``audited`` with the shared log. A tool
      already wrapped in ``audited`` (so the same code can also build the tool's
      own server) has that wrapper replaced, so each call is logged once.
    * ``skill``: adds a SKILL.md file as the resource ``yoraito://skills/<name>``,
      taking ``name`` and ``description`` from its front matter, and lists it in
      the server's instructions. Returns the URI.
    * Nothing reaches the live server until ``register`` returns. If it raises,
      none of that pack's tools, resources, prompts or skills are served.
    """

    def tool(self, name: str | None = None, **options: Any) -> Callable[[F], F]: ...

    def resource(self, uri: str, **options: Any) -> Callable[[F], F]: ...

    def prompt(self, name: str | None = None, **options: Any) -> Callable[[F], F]: ...

    def skill(self, source: str | os.PathLike[str] | Traversable) -> str: ...


@dataclass(frozen=True)
class PackContext:
    """The ``context`` a pack's ``register`` receives.

    ``contract``: the contract version this yoraito-mcp speaks.
    ``audit``: the shared, hash-chained log (``~/.yoraito/mcp/tool_calls.jsonl``).
    ``log``: a logger that writes to stderr. stdout carries the MCP protocol, so a
    pack must never print to it; yoraito-mcp sends stray prints during
    ``register`` to stderr, but not during tool calls.
    ``access_token``: the caller's ``AccessToken`` on a hosted HTTP server (subject,
    scopes and the identity provider's claims), or None on local stdio. Read it
    inside a tool, not in ``register``: it is set per request.
    """

    contract: int
    audit: ToolAudit
    log: logging.Logger

    @property
    def access_token(self):
        from mcp.server.auth.middleware.auth_context import get_access_token

        return get_access_token()


class Register(Protocol):
    """The function an entry point names."""

    def __call__(self, server: PackServer, context: PackContext) -> None: ...
