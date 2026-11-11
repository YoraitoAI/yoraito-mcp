"""yoraito-mcp list, config and log."""

import json
import sys
from pathlib import Path

import pytest

import fake_packs as fp
from conftest import call
from yoraito_core.mcp import ToolAudit
from yoraito_mcp import cli, server
from yoraito_mcp.registry import PackSpec


@pytest.fixture
def installed(monkeypatch):
    specs = [PackSpec.from_function("ledger", fp.register_ledger, name="yoraito-ledger", version="1.0"),
             PackSpec.from_function("broken", fp.register_broken, name="yoraito-broken", version="0.3")]
    monkeypatch.setattr(server, "discover", lambda: specs)
    return specs


def test_list_shows_packs_tools_skills_prompts_and_failures(installed, isolated_home, capsys):
    cli.main(["list"])
    out = capsys.readouterr().out
    assert out.splitlines()[:2] == ["yoraito-mcp 0.1.0.dev0 (pack contract 1)",
                                    f"audit log: {isolated_home / 'mcp' / 'tool_calls.jsonl'}"]
    block = out.split("\n\n")[1].splitlines()
    assert block == [
        "yoraito-ledger 1.0  prefix ledger_  (fake_packs:register_ledger)",
        "  tool     ledger_balance  (read-only)",
        "  tool     ledger_post",
        "  skill    yoraito://skills/yoraito-ledger",
        "  prompt   ledger_review",
    ]
    assert "Not loaded:\n  yoraito-broken (prefix broken): RuntimeError: the broken tool's settings file is " \
           "unreadable\n1 pack(s), 2 tool(s)\n" in out


def test_list_with_nothing_installed(monkeypatch, capsys):
    monkeypatch.setattr(server, "discover", lambda: [])
    cli.main(["list"])
    assert "No packs installed" in capsys.readouterr().out


def test_config_for_claude_desktop_cursor_and_others(capsys):
    cli.main(["config"])
    out, err = capsys.readouterr()
    assert json.loads(out) == {"mcpServers": {"yoraito": {"command": sys.executable, "args": ["-m", "yoraito_mcp"]}}}
    assert "Claude Desktop" in err and "Cursor" in err


def test_config_warns_when_python_is_a_throwaway_uvx_environment(monkeypatch, capsys):
    uvx_python = str(Path.home() / "uv" / "cache" / "archive-v0" / "NLgf0K5B" / "Scripts" / "python.exe")
    monkeypatch.setattr(sys, "executable", uvx_python)
    cli.main(["config"])
    out, err = capsys.readouterr()
    assert json.loads(out)["mcpServers"]["yoraito"]["command"] == uvx_python
    assert "temporary uv environment" in err
    assert not cli.temporary_python(str(Path.home() / "uv" / "tools" / "yoraito-mcp" / "Scripts" / "python.exe"))


@pytest.mark.parametrize(("client", "check"), [
    ("vscode", lambda out: json.loads(out)["servers"]["yoraito"] == {
        "type": "stdio", "command": sys.executable, "args": ["-m", "yoraito_mcp"]}),
    ("opencode", lambda out: json.loads(out)["mcp"]["yoraito"] == {
        "type": "local", "command": [sys.executable, "-m", "yoraito_mcp"], "enabled": True}),
    ("claude-code", lambda out: out.startswith("claude mcp add yoraito -- ") and out.rstrip().endswith(
        "-m yoraito_mcp")),
])
def test_config_for_other_clients(capsys, client, check):
    cli.main(["config", "--client", client])
    assert check(capsys.readouterr().out)


def test_log_shows_recent_calls_and_whether_the_chain_holds(installed, capsys):
    audit = ToolAudit(server.audit_path())
    srv = server.build_server(server.load_installed(audit))
    call(srv, ("ledger_balance", {"account": "1000"}), ("ledger_balance", {"account": "nope"}))
    capsys.readouterr()

    cli.main(["log"])
    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == "audit log intact"
    assert [line.split()[1:3] for line in lines[1:]] == [["error", "ledger_balance"], ["ok", "ledger_balance"]]
    assert lines[1].endswith("unknown_account (HTTP 404)")

    text = audit.path.read_text(encoding="utf-8").splitlines()
    audit.path.write_text(text[1] + "\n", encoding="utf-8")  # someone deletes the first call
    cli.main(["log", "-n", "1"])
    assert capsys.readouterr().out.splitlines()[0] == "audit log BROKEN at line 1: edited or deleted entries"
