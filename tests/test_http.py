"""Hosted HTTP: health, protected-resource metadata and bearer-token verification."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from mcp.server.auth.settings import AuthSettings
from starlette.testclient import TestClient
from yoraito_core.mcp import ToolAudit

from yoraito_mcp.contract import PackContext
from yoraito_mcp.http import (
    HttpAuth,
    JWKSVerifier,
    allowed_hosts_from_env,
    auth_settings,
    settings_from_env,
)
from yoraito_mcp.registry import Loaded
from yoraito_mcp.server import build_http_app


def test_no_auth_settings_means_local_stdio():
    assert settings_from_env({}) is None
    assert allowed_hosts_from_env({}) == []


def test_partial_auth_settings_are_refused():
    with pytest.raises(ValueError, match="YORAITO_MCP_JWKS_URL"):
        settings_from_env({"YORAITO_MCP_ISSUER": "https://issuer.example"})


def test_auth_settings_read_the_environment():
    config = settings_from_env({
        "YORAITO_MCP_ISSUER": "https://issuer.example",
        "YORAITO_MCP_JWKS_URL": "https://issuer.example/jwks",
        "YORAITO_MCP_RESOURCE_URL": "https://mcp.example/mcp",
        "YORAITO_MCP_AUDIENCE": "api://yoraito",
        "YORAITO_MCP_SCOPES": "modeldiff:read, sync:read",
        "YORAITO_MCP_ALLOWED_HOSTS": "mcp.example,localhost",
    })
    assert config == HttpAuth(issuer="https://issuer.example", jwks_url="https://issuer.example/jwks",
                              resource_url="https://mcp.example/mcp", audience="api://yoraito",
                              scopes=("modeldiff:read", "sync:read"))
    assert allowed_hosts_from_env({"YORAITO_MCP_ALLOWED_HOSTS": "mcp.example,localhost"}) == [
        "mcp.example", "localhost"]
    settings = auth_settings(config)
    assert str(settings.resource_server_url) == "https://mcp.example/mcp"
    assert settings.required_scopes == ["modeldiff:read", "sync:read"]


def _signed(key, **changes):
    now = datetime.now(UTC)
    claims = {
        "iss": "https://issuer.example",
        "aud": "api://yoraito",
        "sub": "user-1",
        "azp": "claude",
        "scope": "modeldiff:read sync:read",
        "tenant_id": "tenant-7",
        "iat": now,
        "exp": now + timedelta(minutes=5),
    } | changes
    return jwt.encode(claims, key, algorithm="RS256")


def _config():
    return HttpAuth(issuer="https://issuer.example", jwks_url="https://issuer.example/jwks",
                    resource_url="https://mcp.example/mcp", audience="api://yoraito",
                    scopes=("modeldiff:read",))


def test_a_valid_token_becomes_an_access_token():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    verifier = JWKSVerifier(_config(), key_resolver=lambda token: key.public_key())
    token = _signed(key)
    access = asyncio.run(verifier.verify_token(token))
    assert access is not None
    assert access.subject == "user-1"
    assert access.client_id == "claude"
    assert access.scopes == ["modeldiff:read", "sync:read"]
    assert access.resource == "https://mcp.example/mcp"
    assert access.claims["tenant_id"] == "tenant-7"


@pytest.mark.parametrize("changes", [
    {"aud": "api://someone-else"},
    {"iss": "https://issuer.example/other"},
    {"exp": datetime.now(UTC) - timedelta(minutes=1)},
    {"scope": "sync:read"},
])
def test_a_bad_token_is_refused(changes):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    verifier = JWKSVerifier(_config(), key_resolver=lambda token: key.public_key())
    assert asyncio.run(verifier.verify_token(_signed(key, **changes))) is None


def test_a_token_signed_by_another_key_is_refused():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    verifier = JWKSVerifier(_config(), key_resolver=lambda token: other.public_key())
    assert asyncio.run(verifier.verify_token(_signed(key))) is None


def test_health_is_public_and_the_mcp_route_needs_a_token():
    auth = AuthSettings(issuer_url="https://issuer.example", resource_server_url="https://mcp.example/mcp",
                        required_scopes=["modeldiff:read"], validate_token_resource=True)

    class Verifier:
        async def verify_token(self, token):
            return None

    app = build_http_app(Loaded(packs=[], skipped=[]), auth=auth, token_verifier=Verifier())
    client = TestClient(app)
    health = client.get("/health")
    assert health.status_code == 200 and health.json()["ok"] is True
    assert client.get("/mcp").status_code == 401
    metadata = client.get("/.well-known/oauth-protected-resource/mcp")
    assert metadata.status_code == 200
    assert metadata.json()["authorization_servers"] == ["https://issuer.example"]


def test_the_pack_context_has_no_token_outside_a_request(tmp_path):
    context = PackContext(contract=1, audit=ToolAudit(tmp_path / "audit.jsonl"), log=None)
    assert context.access_token is None


def test_serve_refuses_to_start_without_auth(monkeypatch):
    from yoraito_mcp.cli import main

    for name in ("YORAITO_MCP_ISSUER", "YORAITO_MCP_JWKS_URL", "YORAITO_MCP_RESOURCE_URL"):
        monkeypatch.delenv(name, raising=False)
    with pytest.raises(SystemExit) as stopped:
        main(["serve"])
    assert stopped.value.code == 2
