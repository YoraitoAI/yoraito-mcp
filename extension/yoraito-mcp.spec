# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for the Yoraito Claude Desktop extension."""

from PyInstaller.utils.hooks import collect_all

datas, binaries, hiddenimports = [], [], []
for package in ("yoraito_mcp", "yoraito_model_diff"):
    found_datas, found_binaries, found_hidden = collect_all(package)
    datas += found_datas
    binaries += found_binaries
    hiddenimports += found_hidden

# yoraito_core loads its server helpers through a module __getattr__; PyInstaller cannot see that.
hiddenimports += [
    "mcp.server.mcpserver",
    "mcp.server.mcpserver.exceptions",
    "mcp.server.auth.provider",
    "mcp.server.auth.settings",
    "mcp.server.auth.middleware.auth_context",
    "mcp.server.transport_security",
    "mcp.types",
    "yoraito_core.mcp.audit",
    "yoraito_core.mcp.boundary",
    "yoraito_core.mcp.daemon",
    "yoraito_core.mcp.server",
    "yoraito_core.mcp.values",
    "yoraito_core.paths",
]

a = Analysis(
    ["launcher.py"],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=["tkinter", "pytest", "IPython", "matplotlib"],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="yoraito-mcp",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="yoraito-mcp",
)
