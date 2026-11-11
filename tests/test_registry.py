"""The pack contract as yoraito-mcp enforces it: what loads, what is refused, and why."""

import logging

import pytest

import fake_packs as fp
from yoraito_mcp.registry import PackSpec, load


def spec(prefix, register, name=None):
    return PackSpec.from_function(prefix, register, name=name or f"yoraito-{prefix}", version="1.0")


def reasons(loaded):
    return {s.name: s.reason for s in loaded.skipped}


def test_a_complete_pack_loads(audit):
    loaded = load([spec("ledger", fp.register_ledger)], audit)
    assert loaded.skipped == []
    (pack,) = loaded.packs
    assert [t.name for t in pack.tools] == ["ledger_balance", "ledger_post"]
    assert [t.read_only for t in pack.tools] == [True, False]
    assert [s.uri for s in pack.skills] == ["yoraito://skills/yoraito-ledger"]
    assert pack.skills[0].description.startswith("Read a fake ledger")
    assert [p.name for p in pack.prompts] == ["ledger_review"]


def test_two_packs_with_one_prefix_are_both_refused(audit):
    loaded = load([spec("ledger", fp.register_ledger, "yoraito-ledger"),
                   spec("ledger", fp.register_echo, "someone-elses-ledger"),
                   spec("echo", fp.register_echo)], audit)
    assert [p.name for p in loaded.packs] == ["yoraito-echo"]
    why = reasons(loaded)
    assert "also claimed by someone-elses-ledger; neither is loaded" in why["yoraito-ledger"]
    assert "also claimed by yoraito-ledger" in why["someone-elses-ledger"]


def test_packs_adding_the_same_prompt_are_both_refused(audit):
    loaded = load([spec("close", fp.review_prompt("close")), spec("recon", fp.review_prompt("recon")),
                   spec("echo", fp.register_echo)], audit)
    assert [p.name for p in loaded.packs] == ["yoraito-echo"]
    assert reasons(loaded)["yoraito-close"] == "prompt 'review_month' is also added by yoraito-recon; neither is loaded"


@pytest.mark.parametrize(("prefix", "register", "reason"), [
    ("broken", fp.register_broken, "RuntimeError: the broken tool's settings file is unreadable"),
    ("exits", fp.register_exits, "it called sys.exit(3) while registering"),
    ("ledger", fp.register_unprefixed, "tool 'balance' must be named ledger_<something>"),
    ("slow", fp.register_async, "tool 'slow_ping' is async"),
    ("twice", fp.register_twice, "tool 'twice_ping' is registered twice"),
    ("odd", fp.register_bad_option, "tool(): got an unexpected keyword argument 'colour'"),
    ("bad", fp.register_bad_resource, "the MCP SDK rejected it"),
    ("skill", fp.register_bad_skill, "needs front matter with a name"),
    ("Sync", fp.register_echo, "prefix 'Sync' must be lowercase letters and digits"),
    ("sync_x", fp.register_echo, "prefix 'sync_x' must be lowercase letters and digits"),
])
def test_a_pack_that_breaks_the_contract_is_skipped_with_a_warning(audit, caplog, prefix, register, reason):
    with caplog.at_level(logging.WARNING, logger="yoraito_mcp"):
        loaded = load([spec(prefix, register), spec("echo", fp.register_echo)], audit)
    assert [p.name for p in loaded.packs] == ["yoraito-echo"]
    (skipped,) = loaded.skipped
    assert (skipped.name, skipped.prefix) == (f"yoraito-{prefix}", prefix)
    assert reason in skipped.reason
    assert f"skipped pack yoraito-{prefix}" in caplog.text and reason in caplog.text


def test_nothing_from_a_failed_pack_is_kept(audit):
    loaded = load([spec("broken", fp.register_broken)], audit)
    assert loaded.packs == [] and loaded.tools == []


def test_printing_while_registering_goes_to_stderr(audit, capsys):
    loaded = load([spec("noisy", fp.register_prints)], audit)
    assert [t.name for t in loaded.tools] == ["noisy_ping"]
    out, err = capsys.readouterr()
    assert out == "" and "loading the noisy pack" in err


def test_a_pack_written_for_a_newer_contract_is_skipped(audit):
    def register(server, context):
        raise AssertionError("must not run")

    register.yoraito_mcp_contract = 2
    loaded = load([spec("future", register)], audit)
    assert "needs pack contract 2; this yoraito-mcp speaks 1. Upgrade yoraito-mcp." in reasons(loaded)["yoraito-future"]


def test_a_pack_must_be_a_function(audit):
    loaded = load([PackSpec(prefix="thing", name="yoraito-thing", source="thing:VALUE", loader=lambda: "VALUE")], audit)
    assert reasons(loaded)["yoraito-thing"] == "thing:VALUE is not a function"
