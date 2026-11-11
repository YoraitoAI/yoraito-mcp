import asyncio
from pathlib import Path

import pytest
from mcp import Client

from yoraito_core.mcp import ToolAudit

HERE = Path(__file__).parent


@pytest.fixture(autouse=True)
def isolated_home(tmp_path, monkeypatch):
    """Keep ~/.yoraito out of tests: the audit log and app folders go under tmp_path."""
    monkeypatch.setenv("YORAITO_HOME", str(tmp_path / "home"))
    return tmp_path / "home"


@pytest.fixture
def audit(tmp_path):
    return ToolAudit(tmp_path / "home" / "mcp" / "tool_calls.jsonl")


def session(server, fn):
    """Run ``await fn(client)`` against ``server`` through a real in-memory MCP client."""

    async def main():
        async with Client(server) as client:
            return await fn(client)

    return asyncio.run(main())


def call(server, *calls):
    async def run(client):
        return [await client.call_tool(name, args) for name, args in calls]

    return session(server, run)


def write_distribution(site: Path, name: str, version: str, entry_points: dict[str, str],
                       modules: dict[str, str], summary: str = "") -> None:
    """An installed distribution, as far as importlib.metadata can tell: a .dist-info folder plus its modules."""
    info = site / f"{name.replace('-', '_')}-{version}.dist-info"
    info.mkdir(parents=True)
    (info / "METADATA").write_text(f"Metadata-Version: 2.1\nName: {name}\nVersion: {version}\n"
                                   + (f"Summary: {summary}\n" if summary else ""), encoding="utf-8")
    group = "\n".join(f"{key} = {value}" for key, value in entry_points.items())
    (info / "entry_points.txt").write_text(f"[yoraito.mcp_packs]\n{group}\n", encoding="utf-8")
    for module, source in modules.items():
        (site / f"{module}.py").write_text(source, encoding="utf-8")
