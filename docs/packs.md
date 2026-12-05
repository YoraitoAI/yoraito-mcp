# Writing a pack

A Yoraito tool makes its MCP tools available through yoraito-mcp with two additions: an entry point in its `pyproject.toml` and a `register` function. The tool does not depend on yoraito-mcp; yoraito-mcp passes in everything `register` needs.

This is pack contract version 1. The code that defines it is [`src/yoraito_mcp/contract.py`](../src/yoraito_mcp/contract.py).

## 1. The entry point

```toml
[project.entry-points."yoraito.mcp_packs"]
sync = "yoraito_sync.mcp_server:register"
```

- **Group:** `yoraito.mcp_packs`.
- **Name** (`sync`): the pack's prefix. Lowercase letters and digits, starting with a letter, at most 24 characters, no underscore. Every tool the pack adds must be named `sync_<something>`.
- **Value:** `module:function`, the `register` function below.
- The name, version and one-line summary that users see come from the distribution: `[project] name`, `version` and `description`.

If two installed distributions claim the same prefix, yoraito-mcp loads neither and says so. It does not import either one.

## 2. The register function

```python
def register(server, context) -> None: ...
```

yoraito-mcp calls it once when the server starts (and for `yoraito-mcp list`).

`server` takes the same decorators as `mcp.server.mcpserver.MCPServer`, with the same arguments, plus `skill`:

| Method | What it does |
|---|---|
| `server.tool(name=..., annotations=..., ...)` | Adds a tool. The name must start with `<prefix>_`; letters, digits, `_` and `-`, at most 64 characters. |
| `server.resource(uri, name=..., mime_type=..., ...)` | Adds a resource. |
| `server.prompt(name=..., description=..., ...)` | Adds a prompt. |
| `server.skill(path)` | Adds a SKILL.md file as the resource `yoraito://skills/<name>` and lists it in the server's instructions. `name` and `description` come from the file's front matter. Takes a path or an `importlib.resources` file; returns the URI. |

`context` has three attributes:

| Attribute | |
|---|---|
| `context.contract` | The contract version this yoraito-mcp speaks (`1`). |
| `context.audit` | The shared `yoraito_core.mcp.ToolAudit` (`~/.yoraito/mcp/tool_calls.jsonl`). |
| `context.log` | A `logging.Logger` that writes to stderr. |
| `context.access_token` | On a hosted HTTP server, the caller's `mcp.server.auth.provider.AccessToken` (subject, scopes and claims); `None` on local stdio. Read it inside a tool, not in `register`. |

### Rules

- **Tools are synchronous functions.** yoraito-mcp wraps each one in `yoraito_core.mcp.audited` with the shared log, which handles plain functions only; an `async def` tool is refused.
- **Audit is automatic.** You may wrap tools in `audited` yourself so the same code can build your tool's own server. yoraito-mcp replaces that wrapper with one that writes to the shared log, so each call is logged once, whichever `ToolAudit` you passed.
- **Errors the model should read:** raise `ToolError`, `DaemonError`, `ValueError`, `KeyError` or `TimeoutError`; `audited` turns them into a message for the model. Any other exception is logged, and the model only learns that the tool failed.
- **No network in `register`.** The AI client starts yoraito-mcp whenever it likes, often before your daemon is running. Build clients (a `DaemonClient` connects only when called) and return.
- **Never write to stdout.** It carries the MCP protocol. yoraito-mcp sends anything printed during `register` to stderr; during a tool call it cannot.
- **Prompt names and resource URIs** are not prefixed by rule, but if two packs add the same one, neither pack loads. Prefer names that say which tool they belong to.
- **Nothing is applied until `register` returns.** If it raises, or calls `sys.exit`, the pack is skipped with that message (in `yoraito-mcp list`, on stderr and in the server instructions) and the other packs still load.

yoraito-mcp also tries every pack on a scratch server before the real one, so a tool the MCP SDK cannot describe skips its pack instead of stopping the server.

### Hosted HTTP: the caller's identity

On `yoraito-mcp serve`, the bearer token is verified against the identity provider's keys, and
`context.access_token` is set for the request. Read it inside the tool, not in `register` (which runs once at
startup):

```python
def register(server, context):
    @server.tool(name="sync_status")
    def sync_status():
        token = context.access_token
        tenant = (token.claims or {}).get("tenant_id") if token else None
        ...
```

The local stdio server has no token, so a pack that needs a tenant must say what it does when it is absent.

### Contract versions

A pack written for contract 1 needs nothing extra. When the contract changes incompatibly, its number goes up, and a pack written for the new version marks its function:

```python
register.yoraito_mcp_contract = 2
```

An older yoraito-mcp then skips the pack with "it needs pack contract 2; this yoraito-mcp speaks 1. Upgrade yoraito-mcp." instead of loading part of it. Additions to the contract keep the number.

## 3. Example: yoraito-sync

yoraito-sync's `mcp_server.py` builds its own server in `build_server`, with ten `sync_*` tools, the `yoraito://skills/yoraito-sync` resource and the `review_month` prompt. The pack reuses the same tool code. Move the tool and prompt definitions out of `build_server` into `add_tools`, unchanged, and add `register`:

```python
# src/yoraito_sync/mcp_server.py

def add_tools(server, daemon: DaemonClient, audit: ToolAudit, exports_dir: Path, install_key: str,
              port: int = 8765) -> None:
    """The ten sync_* tools and the review_month prompt, on an MCPServer or on yoraito-mcp's shared server."""

    def report_table(tenant_id: str, name: str, as_of: str | None = None) -> dict:
        ...  # unchanged

    @server.tool(name="sync_status", annotations=READ)
    @audited(audit, "sync_status")
    def sync_status() -> dict[str, Any]:
        ...  # unchanged

    # sync_connect, sync_pull, sync_reports, sync_report, sync_query, sync_diff, sync_lineage,
    # sync_schedule, sync_export and the review_month prompt: unchanged from build_server.


def build_server(daemon: DaemonClient, audit: ToolAudit, exports_dir: Path, install_key: str,
                 port: int = 8765) -> MCPServer:
    """yoraito-sync's own server (`yoraito-sync mcp`), as before."""
    server = create_server("yoraito-sync", server_instructions(PRODUCT, WORKFLOW), version=__version__)
    add_tools(server, daemon, audit, exports_dir, install_key, port)

    @server.resource(SKILL_URI, name="yoraito-sync skill", mime_type="text/markdown",
                     description="How to use these tools for a month-end review, a variance question or an export.")
    def skill() -> str:
        return skill_text()

    return server


def register(server, context) -> None:
    """yoraito-mcp pack: the same tools and prompt, and the skill, on yoraito-mcp's shared server."""
    from yoraito_core import installkey
    from yoraito_core.paths import app_dir
    from yoraito_core.secretstore import KeyringSecretStore

    from . import APP
    from .settings import Settings

    settings = Settings.load()
    key = installkey.load_or_create(KeyringSecretStore("yoraito"), APP)
    daemon = DaemonClient(settings.base_url, key, start_hint="Start it with: yoraito-sync serve")
    add_tools(server, daemon, context.audit, app_dir(APP) / "exports", key, settings.port)
    server.skill(resources.files("yoraito_sync") / "skills" / "yoraito-sync.md")
```

```toml
# pyproject.toml
[project.entry-points."yoraito.mcp_packs"]
sync = "yoraito_sync.mcp_server:register"
```

`register` builds the daemon client the way `yoraito-sync mcp` does (`cli._mcp`), and `server.skill` replaces the `@server.resource(SKILL_URI, ...)` block: same URI, and the skill is listed in the instructions. The skill's front matter already has `name: yoraito-sync` and a `description`.

The existing `tests/test_mcp_server.py` keeps covering the tools through `build_server`. Worth adding in that PR:

```python
from importlib.metadata import entry_points

from yoraito_sync.mcp_server import register


def test_mcp_pack_entry_point():
    (ep,) = [ep for ep in entry_points(group="yoraito.mcp_packs") if ep.name == "sync"]
    assert ep.load() is register
```

`uv sync` installs the project itself, so the entry point is present in the test environment. With yoraito-mcp as a dev dependency, `yoraito_mcp.registry.load([PackSpec.from_function("sync", register)], audit)` checks the pack exactly as the server will: it returns the loaded pack, or the reason it was skipped.

This shape was checked against yoraito-sync main (56dd411): its unchanged tool code, registered through yoraito-mcp, served all ten tools, the skill and `review_month`, and each call was logged once to the shared log.

## 4. Installing a pack

A pack is found only when its tool is installed in the same Python environment as yoraito-mcp:

```bash
uv tool install git+https://github.com/YoraitoAI/yoraito-mcp --with git+https://github.com/YoraitoAI/yoraito-sync
yoraito-mcp list
```
