"""Packs for tests, written the way a Yoraito tool writes one (see docs/packs.md)."""

import sys
from decimal import Decimal
from pathlib import Path
from typing import Any

from mcp.types import ToolAnnotations

from yoraito_core.mcp import DaemonError, ToolAudit, audited

SKILL = Path(__file__).parent / "skills" / "yoraito-ledger.md"
READ = ToolAnnotations(read_only_hint=True, open_world_hint=False)
CHANGES = ToolAnnotations(read_only_hint=False, destructive_hint=False, open_world_hint=False)

BALANCES = {"1000": Decimal("1250.5000"), "2000": Decimal("-75.2500")}


def register_ledger(server, context) -> None:
    """A complete pack: a read-only tool, a tool that changes data, a skill and a prompt."""
    assert context.contract == 1

    @server.tool(name="ledger_balance", annotations=READ)
    def ledger_balance(account: str) -> dict[str, Any]:
        """One account's balance."""
        if account not in BALANCES:
            raise DaemonError(404, "unknown_account")
        return {"account": account, "balance": BALANCES[account]}

    # Wrapped in audited like a tool's own server does it; yoraito-mcp swaps in the shared log.
    @server.tool(name="ledger_post", annotations=CHANGES)
    @audited(context.audit, "ledger_post")
    def ledger_post(account: str, amount: str, api_key: str = "") -> dict[str, Any]:
        """Post an adjustment (ask the user first)."""
        if Decimal(amount) == 0:
            raise ValueError("amount must not be zero")
        return {"account": account, "status": "posted"}

    server.skill(SKILL)

    @server.prompt(name="ledger_review", description="Review the ledger.")
    def ledger_review(account: str) -> str:
        return f"Check {account} with ledger_balance. Every figure must come from a tool result."


def register_own_log(path: Path):
    """A pack that wraps its tool in audited with its own log, which yoraito-mcp must not use."""

    def register(server, context) -> None:
        @server.tool(name="own_ping")
        @audited(ToolAudit(path), "own_ping")
        def own_ping() -> dict[str, Any]:
            """Ping."""
            return {"status": "pong"}

    return register


def register_echo(server, context) -> None:
    @server.tool(name="echo_say")
    def echo_say(text: str) -> dict[str, Any]:
        """Repeat the text."""
        return {"text": text}


def register_broken(server, context) -> None:
    """Adds one tool, then fails: none of it may reach the server."""

    @server.tool(name="broken_ping")
    def broken_ping() -> str:
        return "pong"

    raise RuntimeError("the broken tool's settings file is unreadable")


def register_exits(server, context) -> None:
    sys.exit(3)


def register_prints(server, context) -> None:
    print("loading the noisy pack")

    @server.tool(name="noisy_ping")
    def noisy_ping() -> str:
        """Ping."""
        return "pong"


def register_unprefixed(server, context) -> None:
    @server.tool(name="balance")
    def balance() -> str:
        return "1"


def register_async(server, context) -> None:
    @server.tool(name="slow_ping")
    async def slow_ping() -> str:
        return "pong"


def register_twice(server, context) -> None:
    for _ in range(2):
        @server.tool(name="twice_ping")
        def twice_ping() -> str:
            return "pong"


def register_bad_option(server, context) -> None:
    @server.tool(name="odd_ping", colour="red")
    def odd_ping() -> str:
        return "pong"


def register_bad_resource(server, context) -> None:
    # A static URI, but the function wants an argument: the MCP SDK refuses this.
    @server.resource("yoraito://bad/static")
    def bad(account: str) -> str:
        return account


def register_bad_skill(server, context) -> None:
    server.skill(Path(__file__))


def review_prompt(prefix: str):
    """Packs that all add a prompt called review_month, which clashes."""

    def register(server, context) -> None:
        @server.tool(name=f"{prefix}_ping")
        def ping() -> str:
            """Ping."""
            return "pong"

        @server.prompt(name="review_month")
        def review_month(month: str) -> str:
            return f"Review {month}."

    return register
