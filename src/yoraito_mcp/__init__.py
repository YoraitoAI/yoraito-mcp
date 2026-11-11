"""yoraito-mcp: one MCP server for every installed Yoraito tool.

Each Yoraito tool (sync, recon, evidence, ...) ships a pack of MCP tools and
advertises it with an entry point in the ``yoraito.mcp_packs`` group. This
package finds the installed packs, checks them against the pack contract
(:mod:`yoraito_mcp.contract`) and serves them all from one server, with one
hash-chained audit log and one set of AI-boundary rules.
"""

__version__ = "0.1.0.dev0"

__all__ = ["__version__"]
