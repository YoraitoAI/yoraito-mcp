# yoraito-mcp

One MCP server for the Yoraito finance tools installed on a computer. Each Yoraito tool ships a pack: MCP tools named with its prefix (`sync_pull`), a skill (a SKILL.md that teaches the AI the tool's workflow) and sometimes prompts. yoraito-mcp finds the packs installed next to it and serves them to Claude Desktop, Claude Code, Cursor, OpenCode, VS Code or any other MCP client, with one audit log and the same AI-boundary rules for every tool.

The product vision and full requirements are in [docs/PRD.md](docs/PRD.md). This README covers what v1 does.

## What v1 does

- Finds packs through Python entry points in the `yoraito.mcp_packs` group and serves every tool, skill and prompt they add from one server over stdio.
- Writes every tool call to one hash-chained log, `~/.yoraito/mcp/tool_calls.jsonl`: the tool, its arguments with secrets redacted, how it ended and a short summary. Each line carries the SHA-256 of the line before, so an edited or deleted entry shows up in `yoraito-mcp log`.
- Gives the AI client yoraito-core's rules (every number comes from a tool result; changes are confirmed by the user first; no passwords or keys), and lists the installed packs with their skills.
- Serves each skill as the resource `yoraito://skills/<name>`.
- Skips a pack that fails to load or breaks the contract (a tool without the pack's prefix, two packs claiming one prefix, an exception in its `register`). The reason appears in `yoraito-mcp list`, on stderr and in the server's instructions, and the other packs still load.

No pack is released yet. yoraito-sync's ten `sync_*` tools become the first one when yoraito-sync adds the entry point described in [docs/packs.md](docs/packs.md). Until then `yoraito-mcp list` shows no packs, and `yoraito-sync mcp` serves those tools on its own.

## Install

You need Python 3.11 or later and [uv](https://docs.astral.sh/uv/). yoraito-mcp finds a pack only if the tool is installed in the same Python environment, so install them together:

```bash
uv tool install git+https://github.com/YoraitoAI/yoraito-mcp --with git+https://github.com/YoraitoAI/yoraito-sync
yoraito-mcp list
```

To add another tool later, run the same command with one more `--with`. Nothing is on PyPI yet, and yoraito-core (which every tool depends on) is a private repository, so git needs access to the YoraitoAI organization.

## Connect an AI client

```bash
yoraito-mcp config                       # Claude Desktop, Cursor, Windsurf, Claude Code (.mcp.json)
yoraito-mcp config --client claude-code  # a `claude mcp add` command
yoraito-mcp config --client vscode       # .vscode/mcp.json
yoraito-mcp config --client opencode     # opencode.json
```

The snippet starts the server with the Python yoraito-mcp is installed in (`python -m yoraito_mcp`), so the client sees the same packs as `yoraito-mcp list`. Merge it into the client's settings and restart the client.

A client can also start it through uvx, without an install:

```json
{
  "mcpServers": {
    "yoraito": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/YoraitoAI/yoraito-mcp",
               "--with", "git+https://github.com/YoraitoAI/yoraito-sync", "yoraito-mcp"]
    }
  }
}
```

After a PyPI release this shortens to `uvx --with yoraito-sync yoraito-mcp`. For now the installed form is more dependable: uvx needs git access to the private yoraito-core whenever it rebuilds its environment.

## Claude Desktop extension

`extension/` builds a one-click `.mcpb` bundle for Claude Desktop. The server and the files stay on the
user's computer; there is no Python install and no JSON to edit. Build it with `python extension/build.py`
(see [extension/README.md](extension/README.md)), or download the artifact from the extension workflow.
It currently serves the model-diff pack; add another tool by adding its `PackSpec` in `extension/launcher.py`.

## Hosted HTTP for Claude.ai web

Claude Desktop starts yoraito-mcp locally. Claude.ai web cannot: it connects to a remote MCP server over
streamable HTTP and signs the user in through OAuth. `yoraito-mcp serve` exposes `/mcp`, the
protected-resource metadata at `/.well-known/oauth-protected-resource/mcp`, and a public `/health`.

Set:

| Variable | |
|---|---|
| `YORAITO_MCP_ISSUER` | the OAuth authorization server, e.g. `https://login.microsoftonline.com/<tenant>/v2.0` |
| `YORAITO_MCP_JWKS_URL` | that server's signing keys |
| `YORAITO_MCP_RESOURCE_URL` | the public MCP URL, e.g. `https://mcp.yoraito.ai/mcp` |
| `YORAITO_MCP_AUDIENCE` | the API audience the identity provider issues tokens for (defaults to the resource URL) |
| `YORAITO_MCP_SCOPES` | comma-separated scopes a caller must have |
| `YORAITO_MCP_ALLOWED_HOSTS` | Host headers the transport accepts behind a proxy |

```bash
yoraito-mcp serve --host 0.0.0.0 --port 8000
```

Without these settings it refuses to start, unless `--allow-unauthenticated` is given for a local test. The
authorization server is the organization's identity provider (Entra ID, Google, Auth0); yoraito-mcp is the
resource server and verifies the bearer token. Packs read the caller inside a tool with
`context.access_token`: subject, scopes and the identity provider's claims (for example a `tenant_id`).

The repository has a `Dockerfile` for a hosted deployment:

```bash
docker build --build-arg PACKS="yoraito-model-diff yoraito-sync" -t yoraito-mcp .
```

Then set the variables above, expose port 8000, and add `https://<host>/mcp` as a custom connector in Claude.

## Commands

| Command | What it does |
|---|---|
| `yoraito-mcp` | Runs the server on stdio. The AI client starts it; you do not run it yourself. |
| `yoraito-mcp list` | The installed packs with their tools (read-only ones marked), skills and prompts, and the packs that did not load, with the reason. |
| `yoraito-mcp config [--client C]` | The snippet for the client's MCP settings. |
| `yoraito-mcp log [-n 20]` | The last tool calls, and whether the audit log's hash chain is intact. |

`YORAITO_HOME` moves the `~/.yoraito` folder, audit log included.

## Changes from the PRD

- **Python and uvx, not npx.** The PRD says `npx yoraito-mcp`. Every Yoraito tool is Python, and so is the MCP scaffold they share in yoraito-core (`create_server`, `audited`, `ToolAudit`, the AI-boundary text). Packs are Python functions that run inside the server's process. A Node server would have to start a Python process per tool and proxy every call, and the audit log and rules would need a second implementation. `uvx yoraito-mcp` does what `npx yoraito-mcp` does in the PRD: one command, nothing installed globally.
- **Tool names use underscores** (`sync_pull`, not `sync.pull`). yoraito-core enforces this because some clients' model APIs reject dots.
- **The audit trail is a hash-chained JSONL file**, the same `ToolAudit` every Yoraito tool uses, instead of the PRD's DuckDB `tool_calls` table. It records start and finish times rather than `duration_ms`.
- **Tools are added by installing a package** with an entry point, not by dropping a file into `tools/`. The pack's code is then versioned, and two packs cannot claim the same prefix unnoticed.

## Not in v1

- SSE or streamable HTTP transport; stdio only.
- Packs for recon, evidence, lineage, covenant, model diff, expenses and cap table. Each lands in its tool's repository when that tool ships.
- Loose files: a Python file in `tools/` or a SKILL.md in `skills/` that is not part of an installed package.
- Model configuration. yoraito-mcp does not call a model; the AI client brings its own.
- The `skill_usage` table, and a separate auth manager: each tool keeps its own credentials in the OS keychain through yoraito-core.

## Writing a pack

[docs/packs.md](docs/packs.md) gives the contract (the entry point, the `register(server, context)` function and its rules) and a worked example from yoraito-sync.

## Development

```bash
uv sync
uv run --no-sync python -m pytest tests/test_registry.py -q
uvx ruff check --select F,E9 src tests
```

yoraito-core comes from GitHub (`[tool.uv.sources]` in `pyproject.toml`; `uv.lock` pins the commit), so `uv sync` needs git credentials for github.com.

## License

AGPL-3.0-only. See [LICENSE](LICENSE).

## Yoraito Core

Pin `7f1ef75`. Use `yoraito_core.tools` for the registry and `yoraito_core.skills` for the manifest. Keep only pack-specific tool definitions. Remove the duplicate server scaffold. See `yoraito-core/docs/ADOPTION.md` and `docs/GENERICITY.md`.
