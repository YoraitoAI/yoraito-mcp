"""Finding, loading and checking packs.

Loading runs in four steps, and a pack that fails any of them is skipped with a
warning while the others load:

1. Prefixes. A prefix that is not lowercase letters and digits, or that two
   installed distributions both claim, is refused before any of their code runs.
   With a shared prefix neither pack loads: there is no safe way to pick one.
2. Registration. Each pack's ``register`` runs against a :class:`PackRecorder`,
   which checks names as they come and keeps everything off the live server.
3. Clashes between packs. Tool names cannot clash (they carry the prefix), but
   prompt names and resource URIs can; every pack involved in a clash is refused.
4. A dry run onto a scratch server, so a tool the MCP SDK rejects (a parameter
   type it cannot describe, say) skips its pack instead of stopping the server.
"""

from __future__ import annotations

import contextlib
import inspect
import logging
import os
import re
import sys
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from importlib.metadata import EntryPoint, entry_points
from importlib.resources.abc import Traversable
from pathlib import Path
from typing import Any

from mcp.server.mcpserver import MCPServer
from yoraito_core.mcp import ToolAudit, audited

from .contract import (
    CONTRACT_ATTRIBUTE,
    CONTRACT_VERSION,
    ENTRY_POINT_GROUP,
    PREFIX,
    SKILL_URI,
    PackContext,
)

log = logging.getLogger("yoraito_mcp")

_SKILL_NAME = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")
# Every function `audited` returns shares this code object, which is how an already-audited tool is recognised.
_AUDITED_CODE = audited(ToolAudit(Path(os.devnull)), "probe")(lambda: None).__code__


class PackError(ValueError):
    """A pack broke the contract (bad name, duplicate, async tool, ...)."""


@dataclass(frozen=True)
class PackSpec:
    """An installed pack before its code runs: where it comes from and how to load it."""

    prefix: str
    name: str
    version: str = ""
    summary: str = ""
    source: str = ""
    loader: Callable[[], Callable] | None = None

    @classmethod
    def from_entry_point(cls, ep: EntryPoint) -> PackSpec:
        dist = ep.dist
        return cls(prefix=ep.name,
                   name=dist.name if dist else ep.value.split(":")[0].split(".")[0],
                   version=dist.version if dist else "",
                   summary=(dist.metadata.get("Summary") or "").strip() if dist else "",
                   source=ep.value, loader=ep.load)

    @classmethod
    def from_function(cls, prefix: str, register: Callable, name: str | None = None, version: str = "",
                      summary: str = "") -> PackSpec:
        """A pack that is not installed as a distribution (tests, or code that embeds yoraito-mcp)."""
        return cls(prefix=prefix, name=name or prefix, version=version, summary=summary,
                   source=f"{register.__module__}:{register.__qualname__}", loader=lambda: register)


@dataclass(frozen=True)
class Tool:
    name: str
    fn: Callable
    options: dict[str, Any]

    @property
    def read_only(self) -> bool:
        annotations = self.options.get("annotations")
        return bool(annotations is not None and getattr(annotations, "read_only_hint", False))


@dataclass(frozen=True)
class Resource:
    uri: str
    fn: Callable
    options: dict[str, Any]


@dataclass(frozen=True)
class Prompt:
    name: str
    fn: Callable
    options: dict[str, Any]


@dataclass(frozen=True)
class Skill:
    name: str
    description: str
    uri: str


@dataclass
class Pack:
    """A pack as loaded: who it is, and what its ``register`` added."""

    spec: PackSpec
    contract: int = CONTRACT_VERSION
    tools: list[Tool] = field(default_factory=list)
    resources: list[Resource] = field(default_factory=list)
    prompts: list[Prompt] = field(default_factory=list)
    skills: list[Skill] = field(default_factory=list)

    @property
    def name(self) -> str:
        return self.spec.name

    @property
    def prefix(self) -> str:
        return self.spec.prefix


@dataclass(frozen=True)
class Skipped:
    """A pack that was not loaded, and why."""

    name: str
    prefix: str
    reason: str


@dataclass
class Loaded:
    packs: list[Pack]
    skipped: list[Skipped]

    @property
    def tools(self) -> list[Tool]:
        return [tool for pack in self.packs for tool in pack.tools]


def discover(eps: Iterable[EntryPoint] | None = None) -> list[PackSpec]:
    """The packs installed in this Python environment, by prefix."""
    if eps is None:
        eps = entry_points(group=ENTRY_POINT_GROUP)
    return sorted((PackSpec.from_entry_point(ep) for ep in eps), key=lambda s: (s.prefix, s.name))


def _bind(method: Callable, *args: Any, **options: Any) -> None:
    """Fail at registration, not later on the live server, if MCPServer's decorator would reject these options."""
    try:
        inspect.signature(method).bind(None, *args, **options)
    except TypeError as exc:
        raise PackError(f"{method.__name__}(): {exc}") from None


def _strip_audited(fn: Callable) -> Callable:
    if getattr(fn, "__code__", None) is _AUDITED_CODE and hasattr(fn, "__wrapped__"):
        return fn.__wrapped__
    return fn


def _front_matter(text: str) -> dict[str, str]:
    lines = text.lstrip("﻿").splitlines()
    if not lines or lines[0].strip() != "---":
        return {}
    out: dict[str, str] = {}
    for line in lines[1:]:
        if line.strip() == "---":
            return out
        key, sep, value = line.partition(":")
        if sep and key.strip() and not key.startswith((" ", "\t")):
            out[key.strip()] = value.strip().strip("\"'")
    return {}


class PackRecorder:
    """The ``server`` a pack registers on. It checks and keeps what the pack adds; nothing goes live from here."""

    def __init__(self, pack: Pack, audit: ToolAudit) -> None:
        self._pack = pack
        self._audit = audit

    def _taken(self, kind: str, name: str, existing: Iterable[str]) -> None:
        if name in existing:
            raise PackError(f"{kind} {name!r} is registered twice")

    def tool(self, name: str | None = None, **options: Any) -> Callable:
        if callable(name):
            raise PackError("use @server.tool(...) with parentheses")
        _bind(MCPServer.tool, name, **options)

        def decorate(fn: Callable) -> Callable:
            tool_name = name or fn.__name__
            prefix = self._pack.prefix
            if not tool_name.startswith(f"{prefix}_") or tool_name == f"{prefix}_":
                raise PackError(f"tool {tool_name!r} must be named {prefix}_<something>; "
                                f"this pack's prefix is {prefix!r}")
            self._taken("tool", tool_name, (t.name for t in self._pack.tools))
            inner = _strip_audited(fn)
            if inspect.iscoroutinefunction(inspect.unwrap(inner)):
                raise PackError(f"tool {tool_name!r} is async; audited tools must be plain functions")
            try:
                wrapped = audited(self._audit, tool_name)(inner)
            except ValueError as exc:
                raise PackError(str(exc)) from None
            self._pack.tools.append(Tool(tool_name, wrapped, dict(options)))
            return fn

        return decorate

    def resource(self, uri: str, **options: Any) -> Callable:
        _bind(MCPServer.resource, uri, **options)

        def decorate(fn: Callable) -> Callable:
            self._taken("resource", uri, (r.uri for r in self._pack.resources))
            self._pack.resources.append(Resource(uri, fn, dict(options)))
            return fn

        return decorate

    def prompt(self, name: str | None = None, **options: Any) -> Callable:
        if callable(name):
            raise PackError("use @server.prompt(...) with parentheses")
        _bind(MCPServer.prompt, name, **options)

        def decorate(fn: Callable) -> Callable:
            prompt_name = name or fn.__name__
            self._taken("prompt", prompt_name, (p.name for p in self._pack.prompts))
            self._pack.prompts.append(Prompt(prompt_name, fn, dict(options)))
            return fn

        return decorate

    def skill(self, source: str | os.PathLike[str] | Traversable) -> str:
        if isinstance(source, (str, os.PathLike)):
            source = Path(source)
        text = source.read_text(encoding="utf-8")
        meta = _front_matter(text)
        name, description = meta.get("name", ""), meta.get("description", "")
        if not _SKILL_NAME.match(name) or not description:
            raise PackError(f"skill {getattr(source, 'name', source)!r} needs front matter with a name "
                            "(lowercase letters, digits, '-', '.', '_') and a description")
        uri = SKILL_URI.format(name=name)

        def read_skill() -> str:
            return text

        self.resource(uri, name=name, description=description, mime_type="text/markdown")(read_skill)
        self._pack.skills.append(Skill(name, description, uri))
        return uri


def _register(spec: PackSpec, audit: ToolAudit) -> Pack:
    register = spec.loader() if spec.loader else None
    if not callable(register):
        raise PackError(f"{spec.source or spec.name} is not a function")
    contract = getattr(register, CONTRACT_ATTRIBUTE, 1)
    if not isinstance(contract, int) or contract < 1:
        raise PackError(f"{CONTRACT_ATTRIBUTE} must be a positive integer, not {contract!r}")
    if contract > CONTRACT_VERSION:
        raise PackError(f"it needs pack contract {contract}; this yoraito-mcp speaks {CONTRACT_VERSION}. "
                        "Upgrade yoraito-mcp.")
    pack = Pack(spec, contract=contract)
    register(PackRecorder(pack, audit), PackContext(CONTRACT_VERSION, audit, log.getChild(spec.prefix)))
    return pack


def apply(pack: Pack, server: MCPServer) -> None:
    """Add a loaded pack's tools, resources and prompts to an MCP server."""
    for tool in pack.tools:
        server.tool(name=tool.name, **tool.options)(tool.fn)
    for resource in pack.resources:
        server.resource(resource.uri, **resource.options)(resource.fn)
    for prompt in pack.prompts:
        server.prompt(name=prompt.name, **prompt.options)(prompt.fn)


def _describe(exc: BaseException) -> str:
    if isinstance(exc, PackError):
        return str(exc)
    if isinstance(exc, SystemExit):
        return f"it called sys.exit({exc.code!r}) while registering"
    return f"{type(exc).__name__}: {exc}"


def load(specs: Iterable[PackSpec], audit: ToolAudit) -> Loaded:
    """Load every pack that keeps the contract; the rest come back in ``skipped`` with a reason."""
    specs = list(specs)
    skipped: list[Skipped] = []

    def skip(spec: PackSpec, reason: str) -> None:
        log.warning("yoraito-mcp: skipped pack %s (prefix %r): %s", spec.name, spec.prefix, reason)
        skipped.append(Skipped(spec.name, spec.prefix, reason))

    claims: dict[str, list[PackSpec]] = {}
    for spec in specs:
        claims.setdefault(spec.prefix, []).append(spec)
    candidates = []
    for spec in specs:
        if not PREFIX.match(spec.prefix):
            skip(spec, f"prefix {spec.prefix!r} must be lowercase letters and digits, starting with a letter")
        elif len(claims[spec.prefix]) > 1:
            others = ", ".join(s.name for s in claims[spec.prefix] if s is not spec)
            skip(spec, f"prefix {spec.prefix!r} is also claimed by {others}; neither is loaded. "
                       "Uninstall one of them.")
        else:
            candidates.append(spec)

    packs: list[Pack] = []
    for spec in candidates:
        try:
            # stdout carries the MCP protocol; a pack printing while it loads must not corrupt it.
            with contextlib.redirect_stdout(sys.stderr):
                packs.append(_register(spec, audit))
        except (Exception, SystemExit) as exc:  # noqa: BLE001 - a broken pack must not stop the server
            skip(spec, _describe(exc))

    owners: dict[tuple[str, str], list[Pack]] = {}
    for pack in packs:
        names = ([("tool", t.name) for t in pack.tools] + [("resource", r.uri) for r in pack.resources]
                 + [("prompt", p.name) for p in pack.prompts])
        for key in names:
            owners.setdefault(key, []).append(pack)
    clashes: dict[int, str] = {}
    for (kind, name), owned_by in owners.items():
        if len(owned_by) > 1:
            for pack in owned_by:
                others = ", ".join(p.name for p in owned_by if p is not pack)
                clashes.setdefault(id(pack), f"{kind} {name!r} is also added by {others}; neither is loaded")
    for pack in [p for p in packs if id(p) in clashes]:
        skip(pack.spec, clashes[id(pack)])
    packs = [p for p in packs if id(p) not in clashes]

    loaded = []
    for pack in packs:
        try:
            apply(pack, MCPServer(name="dry-run"))
        except Exception as exc:  # noqa: BLE001 - report a rejected pack, keep the others
            skip(pack.spec, f"the MCP SDK rejected it: {type(exc).__name__}: {exc}")
        else:
            loaded.append(pack)
    return Loaded(loaded, skipped)
