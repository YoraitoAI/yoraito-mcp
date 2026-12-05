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

The ``server`` and ``context`` protocols live in :mod:`yoraito_core.mcp.pack`,
so a tool can offer a pack without depending on yoraito-mcp. This module keeps
the registry's own constants and re-exports them for the existing tests.

Contract version 1. The number goes up only when something a pack relies on
changes incompatibly; additions keep it. A pack written for a later contract
says so with an attribute on its function (``register.yoraito_mcp_contract = 2``);
an older yoraito-mcp then skips it with a message instead of half-loading it.
"""

from __future__ import annotations

import re

from yoraito_core.mcp.pack import PackContext, PackServer, Register, skill_file

CONTRACT_VERSION = 1
ENTRY_POINT_GROUP = "yoraito.mcp_packs"
# Optional attribute on a pack's register function: the contract it was written for (default 1).
CONTRACT_ATTRIBUTE = "yoraito_mcp_contract"
PREFIX = re.compile(r"^[a-z][a-z0-9]{0,23}$")
SKILL_URI = "yoraito://skills/{name}"

__all__ = [
    "CONTRACT_ATTRIBUTE",
    "CONTRACT_VERSION",
    "ENTRY_POINT_GROUP",
    "PREFIX",
    "SKILL_URI",
    "PackContext",
    "PackServer",
    "Register",
    "skill_file",
]
