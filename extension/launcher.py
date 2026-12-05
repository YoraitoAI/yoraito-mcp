"""Entry point for the Yoraito Claude Desktop extension.

One process serves every pack in this bundle. Add a pack by importing its register function and adding a
PackSpec; the shared yoraito-mcp server does the rest.
"""

from __future__ import annotations

import logging
import sys

from yoraito_core.mcp import ToolAudit
from yoraito_mcp.registry import PackSpec, load
from yoraito_mcp.server import audit_path, build_server
from yoraito_model_diff import __version__ as model_diff_version
from yoraito_model_diff.mcp_server import register as register_model_diff

PACKS = [
    PackSpec.from_function(
        "modeldiff", register_model_diff, name="yoraito-model-diff", version=model_diff_version,
        summary="Diff two Excel/CSV financial models and show what changed.",
    ),
]


def main() -> None:
    logging.basicConfig(level=logging.WARNING, stream=sys.stderr, format="%(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    loaded = load(PACKS, ToolAudit(audit_path()))
    build_server(loaded).run("stdio")


if __name__ == "__main__":
    main()
