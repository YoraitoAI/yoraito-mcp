"""The shared server end to end in-process: packs loaded, then used through a real MCP client."""

import json

from conftest import call, session

import fake_packs as fp
from yoraito_core.mcp import AI_BOUNDARY, ToolAudit
from yoraito_mcp.registry import PackSpec, load
from yoraito_mcp.server import build_server


def serve(audit, *specs):
    return build_server(load(specs, audit))


def ledger():
    return PackSpec.from_function("ledger", fp.register_ledger, name="yoraito-ledger", version="1.0",
                                  summary="A fake ledger.")


def test_tools_from_every_pack_are_listed_and_callable(audit):
    server = serve(audit, ledger(), PackSpec.from_function("echo", fp.register_echo, name="yoraito-echo"))

    async def tools(client):
        return (await client.list_tools()).tools

    listed = {t.name: t for t in session(server, tools)}
    assert set(listed) == {"ledger_balance", "ledger_post", "echo_say"}
    assert listed["ledger_balance"].annotations.read_only_hint is True
    assert listed["ledger_post"].annotations.read_only_hint is False
    assert listed["ledger_balance"].description == "One account's balance."
    assert set(listed["ledger_post"].input_schema["properties"]) == {"account", "amount", "api_key"}

    balance, echo = call(server, ("ledger_balance", {"account": "1000"}), ("echo_say", {"text": "hi"}))
    assert not balance.is_error and balance.structured_content == {"account": "1000", "balance": "1250.5000"}
    assert echo.structured_content == {"text": "hi"}


def test_errors_reach_the_model_as_messages(audit):
    server = serve(audit, ledger())
    unknown, zero = call(server, ("ledger_balance", {"account": "9999"}),
                         ("ledger_post", {"account": "1000", "amount": "0"}))
    assert unknown.is_error and "unknown_account (HTTP 404)" in unknown.content[0].text
    assert zero.is_error and "amount must not be zero" in zero.content[0].text


def test_every_call_goes_to_one_hash_chained_log(audit):
    server = serve(audit, ledger(), PackSpec.from_function("echo", fp.register_echo, name="yoraito-echo"))
    call(server, ("ledger_balance", {"account": "1000"}), ("echo_say", {"text": "hi"}),
         ("ledger_post", {"account": "1000", "amount": "0", "api_key": "sk-live-123"}))
    entries = audit.entries()
    assert [(e["tool"], e["status"]) for e in entries] == [
        ("ledger_post", "error"), ("echo_say", "ok"), ("ledger_balance", "ok")]
    assert entries[0]["arguments"]["api_key"] == "[redacted]"
    assert entries[0]["error"] == "amount must not be zero"
    assert audit.verify() == (True, None)


def test_a_tool_the_pack_audited_itself_is_logged_once_to_the_shared_log(audit, tmp_path):
    own_log = tmp_path / "own.jsonl"
    server = serve(audit, ledger(), PackSpec.from_function("own", fp.register_own_log(own_log)))
    call(server, ("ledger_post", {"account": "1000", "amount": "5"}), ("own_ping", {}))
    assert [e["tool"] for e in audit.entries()] == ["own_ping", "ledger_post"]
    assert not own_log.exists()


def test_skill_resource_and_prompt(audit):
    server = serve(audit, ledger())

    async def read(client):
        resources = (await client.list_resources()).resources
        skill = await client.read_resource("yoraito://skills/yoraito-ledger")
        prompt = await client.get_prompt("ledger_review", {"account": "1000"})
        return resources, skill, prompt

    resources, skill, prompt = session(server, read)
    assert [(str(r.uri), r.mime_type) for r in resources] == [("yoraito://skills/yoraito-ledger", "text/markdown")]
    assert skill.contents[0].text.startswith("---\nname: yoraito-ledger")
    assert "ledger_balance" in prompt.messages[0].content.text


def test_instructions_list_packs_skills_and_what_failed(audit):
    loaded = load([ledger(), PackSpec.from_function("broken", fp.register_broken, name="yoraito-broken")], audit)
    text = build_server(loaded).instructions
    assert "- yoraito-ledger 1.0, tools ledger_*: A fake ledger. Skill: yoraito://skills/yoraito-ledger " \
           "(Read a fake ledger's balances and post adjustments. Test fixture for yoraito-mcp)." in text
    assert "- yoraito-broken (broken_*): RuntimeError: the broken tool's settings file is unreadable" in text
    assert text.endswith(AI_BOUNDARY)


def test_a_pack_that_fails_does_not_stop_the_others(audit):
    server = serve(audit, PackSpec.from_function("broken", fp.register_broken),
                   PackSpec.from_function("exits", fp.register_exits), ledger())

    async def tools(client):
        return [t.name for t in (await client.list_tools()).tools]

    assert sorted(session(server, tools)) == ["ledger_balance", "ledger_post"]
    (missing,) = call(server, ("broken_ping", {}))
    assert missing.is_error


def test_no_packs_still_serves_and_says_why(audit):
    server = serve(audit)

    async def tools(client):
        return (await client.list_tools()).tools

    assert session(server, tools) == []
    assert "No Yoraito tool with an MCP pack is installed" in server.instructions


def test_tampering_with_the_log_is_detected(audit):
    server = serve(audit, ledger())
    call(server, ("ledger_balance", {"account": "1000"}), ("ledger_balance", {"account": "2000"}))
    lines = audit.path.read_text(encoding="utf-8").splitlines()
    first = json.loads(lines[0])
    first["arguments"]["account"] = "2000"
    lines[0] = json.dumps(first, sort_keys=True)
    audit.path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    assert ToolAudit(audit.path).verify() == (False, 2)
