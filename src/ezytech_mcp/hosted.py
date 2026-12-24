"""The hosted MCP server: streamable HTTP with OAuth.

People connect from an AI app and approve access in the Ezytech console. The
server checks each access token with the Ezytech API and calls the API with it,
adding its own key. The API accepts these tokens only with that key, so a token
taken from this server cannot be used anywhere else.

Configuration (environment):
  EZYTECH_MCP_PUBLIC_URL        public origin of this server, e.g. https://mcp.example.com
  EZYTECH_DATABASE_API_URL      only when the database API has its own address
  EZYTECH_MCP_SERVER_KEY_FILE   file holding the key the API expects
  EZYTECH_API_URL               the Ezytech API (default https://ezytech.dev)
  EZYTECH_OAUTH_ISSUER          the authorization server (default: EZYTECH_API_URL)
"""

from __future__ import annotations

import asyncio
import hashlib
import os
from pathlib import Path
import time
from urllib.parse import urlsplit

from ezytech.client import DEFAULT_URL, ApiError, Client, NetworkError
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.provider import AccessToken
from mcp.server.auth.settings import AuthSettings
from mcp.server.transport_security import TransportSecuritySettings

from . import __version__
from .tools import build_server

_CACHE_SECONDS = 30
_CACHE_SIZE = 2048
_SCOPES = ["read", "deploy", "manage"]  # each includes the ones before it


def _brief_sleep(seconds: float) -> None:
    # One person's limit must not hold a thread that other people need.
    time.sleep(min(seconds, 1))


class EzytechTokenVerifier:
    """Accept a token only if the API still accepts it. Answers are kept for 30 seconds."""

    def __init__(self, api_url: str, key: str, resource: str, *, internal: bool,
                 database_url: str | None = None) -> None:
        self._api_url, self._key, self._resource, self._internal = api_url, key, resource, internal
        self._database_url = database_url
        self._cache: dict[bytes, tuple[float, AccessToken | None]] = {}

    def client(self, token: str) -> Client:
        return Client(token, url=self._api_url, agent="ezytech-mcp-hosted",
                      headers={"X-Ezytech-MCP-Key": self._key}, internal=self._internal,
                      database_url=self._database_url, sleep=_brief_sleep)

    async def verify_token(self, token: str) -> AccessToken | None:
        if not token.startswith("ezm_") or len(token) > 100:
            return None
        digest = hashlib.sha256(token.encode()).digest()
        cached = self._cache.get(digest)
        if cached and cached[0] > time.monotonic():
            return cached[1]
        try:
            info = await asyncio.to_thread(self.client(token).whoami)
            scopes = _SCOPES[:_SCOPES.index(info["scope"]) + 1] if info["scope"] in _SCOPES else ["read"]
            result = AccessToken(token=token, client_id="ezytech", scopes=scopes, resource=self._resource,
                                 subject=info["workspace"]["workspaceId"])
        except (ApiError, NetworkError) as error:
            if isinstance(error, ApiError) and error.status in (401, 403):
                result = None
            elif cached and cached[1]:
                # The API is busy, which says nothing about the token. Every call checks it again.
                result = cached[1]
            else:
                return None
        if len(self._cache) >= _CACHE_SIZE:
            self._cache.clear()
        self._cache[digest] = (time.monotonic() + _CACHE_SECONDS, result)
        return result


def _current_scope() -> str:
    token = get_access_token()
    return token.scopes[-1] if token and token.scopes else ""


def build(environ: dict[str, str] = os.environ):
    public = environ["EZYTECH_MCP_PUBLIC_URL"].rstrip("/")
    parts = urlsplit(public)
    if parts.scheme != "https" or not parts.hostname or parts.path not in ("", "/"):
        raise ValueError("EZYTECH_MCP_PUBLIC_URL must be an https origin.")
    key = Path(environ["EZYTECH_MCP_SERVER_KEY_FILE"]).read_text(encoding="utf-8").strip()
    if len(key) < 32:
        raise ValueError("The server key is too short.")
    api_url = environ.get("EZYTECH_API_URL") or DEFAULT_URL
    resource = f"{public}/mcp"
    verifier = EzytechTokenVerifier(api_url, key, resource, internal=True,
                                    database_url=environ.get("EZYTECH_DATABASE_API_URL") or None)

    def client_for_request() -> Client:
        token = get_access_token()
        if token is None:
            raise ApiError(401, "tool_credential_invalid", "Not signed in.")
        return verifier.client(token.token)

    server = build_server(
        client_for_request,
        scope=_current_scope,
        expose="manage",
        # Below this level the library logs failure texts, which can repeat an argument.
        log_level="WARNING",
        usage_version=f"{__version__}+hosted",
        token_verifier=verifier,
        auth=AuthSettings(
            issuer_url=environ.get("EZYTECH_OAUTH_ISSUER") or (api_url if api_url.startswith("https") else DEFAULT_URL),
            resource_server_url=resource,
            required_scopes=["read"],
            scopes_supported=_SCOPES,
            validate_token_resource=True,
        ),
    )
    security = TransportSecuritySettings(enable_dns_rebinding_protection=True, allowed_hosts=[parts.netloc],
                                         allowed_origins=[public])
    return server, security


def run(host: str, port: int) -> None:
    server, security = build()
    # Stateless: any replica can answer any request.
    asyncio.run(server.run_streamable_http_async(host=host, port=port, stateless_http=True, json_response=True,
                                                 transport_security=security))
