"""Finding packs the way an installed tool advertises them: an entry point in the yoraito.mcp_packs group.

Each test writes a distribution (a .dist-info folder and its module) onto sys.path, so
importlib.metadata finds it exactly as it finds a pip- or uv-installed package.
"""

import os
import sys

from mcp import StdioServerParameters

from conftest import session, write_distribution
from yoraito_core.mcp import ToolAudit
from yoraito_mcp.registry import discover, load

PACK_MODULE = '''
from typing import Any

from mcp.types import ToolAnnotations

CALLS = []


def register(server, context):
    CALLS.append(context.contract)

    @server.tool(name="fake_total", annotations=ToolAnnotations(read_only_hint=True))
    def fake_total(account: str) -> dict[str, Any]:
        """A total."""
        return {"account": account, "total": "10.00"}
'''

NOT_A_PACK = '''
raise AssertionError("this module must never be imported")

def register(server, context):
    pass
'''


def ours(specs, *names):
    return [s for s in specs if s.name in names]


def test_an_installed_pack_is_found_by_its_entry_point(tmp_path, monkeypatch, audit):
    site = tmp_path / "site"
    write_distribution(site, "fake-tool", "1.2.3", {"fake": "fake_tool_pack:register"},
                       {"fake_tool_pack": PACK_MODULE}, summary="A fake Yoraito tool.")
    monkeypatch.syspath_prepend(str(site))

    (found,) = ours(discover(), "fake-tool")
    assert (found.prefix, found.name, found.version, found.summary, found.source) == (
        "fake", "fake-tool", "1.2.3", "A fake Yoraito tool.", "fake_tool_pack:register")

    loaded = load([found], audit)
    assert [t.name for t in loaded.tools] == ["fake_total"]
    assert sys.modules["fake_tool_pack"].CALLS == [1]


def test_two_installed_packs_claiming_one_prefix_never_run(tmp_path, monkeypatch, audit):
    site = tmp_path / "site"
    write_distribution(site, "clash-one", "1.0", {"clash": "clash_one:register"}, {"clash_one": NOT_A_PACK})
    write_distribution(site, "clash-two", "1.0", {"clash": "clash_two:register"}, {"clash_two": NOT_A_PACK})
    monkeypatch.syspath_prepend(str(site))

    loaded = load(ours(discover(), "clash-one", "clash-two"), audit)
    assert loaded.packs == []
    assert {s.name: s.reason.split(";")[0] for s in loaded.skipped} == {
        "clash-one": "prefix 'clash' is also claimed by clash-two",
        "clash-two": "prefix 'clash' is also claimed by clash-one"}
    assert "clash_one" not in sys.modules and "clash_two" not in sys.modules


def test_a_pack_that_cannot_be_imported_is_skipped(tmp_path, monkeypatch, audit):
    site = tmp_path / "site"
    write_distribution(site, "gone-tool", "0.1", {"gone": "gone_tool_pack:register"}, {})
    monkeypatch.syspath_prepend(str(site))

    loaded = load(ours(discover(), "gone-tool"), audit)
    (skipped,) = loaded.skipped
    assert skipped.reason == "ModuleNotFoundError: No module named 'gone_tool_pack'"


def test_the_stdio_server_serves_installed_packs(tmp_path):
    """The real thing: a client starts `python -m yoraito_mcp`, which finds the pack and logs the call."""
    site = tmp_path / "site"
    write_distribution(site, "stdio-tool", "2.0", {"fake": "stdio_tool_pack:register"},
                       {"stdio_tool_pack": PACK_MODULE})
    home = tmp_path / "stdio-home"
    paths = [str(site), *filter(None, os.environ.get("PYTHONPATH", "").split(os.pathsep))]
    env = {**os.environ, "YORAITO_HOME": str(home), "PYTHONPATH": os.pathsep.join(paths)}
    params = StdioServerParameters(command=sys.executable, args=["-m", "yoraito_mcp"], env=env)

    async def use(client):
        tools = [t.name for t in (await client.list_tools()).tools]
        return tools, await client.call_tool("fake_total", {"account": "1000"})

    tools, total = session(params, use)
    assert "fake_total" in tools
    assert total.structured_content == {"account": "1000", "total": "10.00"}
    log = ToolAudit(home / "mcp" / "tool_calls.jsonl")
    assert [(e["tool"], e["status"]) for e in log.entries()] == [("fake_total", "ok")]
    assert log.verify() == (True, None)
