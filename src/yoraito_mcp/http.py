"""Compatibility re-export: hosted MCP auth lives in :mod:`yoraito_core.mcp.auth`."""

from yoraito_core.mcp.auth import (
    ALLOWED_HOSTS,
    AUDIENCE,
    ISSUER,
    JWKS_URL,
    RESOURCE_URL,
    SCOPES,
    HttpAuth,
    JWKSVerifier,
    allowed_hosts_from_env,
    auth_settings,
    scopes_in,
    settings_from_env,
)

__all__ = [
    "ALLOWED_HOSTS",
    "AUDIENCE",
    "ISSUER",
    "JWKS_URL",
    "RESOURCE_URL",
    "SCOPES",
    "HttpAuth",
    "JWKSVerifier",
    "allowed_hosts_from_env",
    "auth_settings",
    "scopes_in",
    "settings_from_env",
]
