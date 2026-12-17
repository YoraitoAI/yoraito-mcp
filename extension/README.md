# Yoraito Claude Desktop extension

One `.mcpb` bundle that gives Claude Desktop the Yoraito tools. The server and the model files run on the
user's computer; Yoraito does not upload them. When the user asks Claude about a result, Claude receives the
tool result under the user's Claude account.

## What the user does

1. Install Claude Desktop.
2. Double-click `yoraito-0.1.2.mcpb`.
3. Click **Install**.
4. In a chat: “Compare the two files in `~/Documents/Yoraito`.”

No Python, no JSON, no Terminal.

## Build

Requires Python 3.11+ and Node.js (for `mcpb`).

```bash
python -m pip install pyinstaller
python build.py
```

The bundle is `build/yoraito-<version>.mcpb`. Build on macOS for the macOS bundle and on Windows for the
Windows bundle; PyInstaller does not cross-compile. The GitHub workflow builds both.

## Add another tool

`launcher.py` lists the packs. Import the tool's `register` function and add a `PackSpec`:

```python
from yoraito_sync.mcp_server import register as register_sync

PACKS = [
    ...,
    PackSpec.from_function("sync", register_sync, name="yoraito-sync", version=sync_version,
                           summary="Pull ERP data into a local store and export it to Excel."),
]
```

The tool must be installed in the same environment as `yoraito-mcp` when PyInstaller runs. The extension
then serves both packs from one process and one audit log.

## What is inside

- `manifest.json` — Claude Desktop metadata and launch command.
- `launcher.py` — starts `yoraito-mcp` with the model-diff pack.
- `yoraito-mcp.spec` — PyInstaller configuration.
- `build.py` — builds the binary and packs the `.mcpb`.
- `icon.png` — 512×512 extension icon: the Yoraito Labs mark (lockups v2), a gold ring and paper check on ink.
