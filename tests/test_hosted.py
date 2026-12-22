from __future__ import annotations

import asyncio
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ezytech.client import ApiError
from starlette.testclient import TestClient

from ezytech_mcp import hosted


class HostedTests(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        key = Path(directory.name) / "key"
        key.write_text("k" * 40)
        self.environ = {"EZYTECH_MCP_PUBLIC_URL": "https://mcp.example.test", "EZYTECH_MCP_SERVER_KEY_FILE": str(key),
                        "EZYTECH_API_URL": "https://api.example.test"}

    def test_unauthenticated_requests_are_told_where_to_sign_in(self):
        server, security = hosted.build(self.environ)
        app = server.streamable_http_app(stateless_http=True, json_response=True, transport_security=security)
        with TestClient(app, base_url="https://mcp.example.test") as client:
            response = client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
            self.assertEqual(response.status_code, 401)
            self.assertIn("resource_metadata", response.headers["www-authenticate"])
            metadata = client.get("/.well-known/oauth-protected-resource/mcp").json()
            self.assertEqual(metadata["resource"], "https://mcp.example.test/mcp")
            self.assertEqual(metadata["scopes_supported"], ["read", "deploy", "manage"])
            self.assertEqual(metadata["authorization_servers"], ["https://api.example.test"])
            forged = client.post("/mcp", headers={"Authorization": "Bearer ezt_" + "x" * 43},
                                 json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
            self.assertEqual(forged.status_code, 401)

    def test_tokens_are_checked_with_the_api_and_carry_the_server_key(self):
        verifier = hosted.EzytechTokenVerifier("https://api.example.test", "k" * 40, "https://mcp.example.test/mcp",
                                               internal=False)
        seen = []

        def whoami(client):
            seen.append(client._headers)
            return {"scope": "read", "workspace": {"workspaceId": "w"}}

        with mock.patch("ezytech.client.Client.whoami", whoami):
            token = asyncio.run(verifier.verify_token("ezm_" + "a" * 43))
            asyncio.run(verifier.verify_token("ezm_" + "a" * 43))
        self.assertEqual((token.scopes, len(seen)), (["read"], 1))
        for number, (scope, expected) in enumerate((("manage", ["read", "deploy", "manage"]), ("deploy", ["read", "deploy"]),
                                                    ("something-new", ["read"]))):
            with mock.patch("ezytech.client.Client.whoami", lambda _c, s=scope: {"scope": s, "workspace": {"workspaceId": "w"}}):
                self.assertEqual(asyncio.run(verifier.verify_token(f"ezm_{number}" + "d" * 42)).scopes, expected)
        self.assertEqual(seen[0]["X-Ezytech-MCP-Key"], "k" * 40)
        with mock.patch("ezytech.client.Client.whoami", side_effect=ApiError(401, "tool_credential_invalid", "x")):
            self.assertIsNone(asyncio.run(verifier.verify_token("ezm_" + "b" * 43)))
        self.assertIsNone(asyncio.run(verifier.verify_token("ezt_" + "c" * 43)))

    def test_a_busy_api_does_not_reject_a_valid_token_or_hold_a_thread(self):
        verifier = hosted.EzytechTokenVerifier("https://api.example.test", "k" * 40, "https://mcp.example.test/mcp",
                                               internal=False)
        token = "ezm_" + "e" * 43
        busy, ended = ApiError(429, "rate_limited", "x"), ApiError(401, "tool_credential_invalid", "x")
        with mock.patch("ezytech.client.Client.whoami", side_effect=busy):
            self.assertIsNone(asyncio.run(verifier.verify_token(token)))
        self.assertEqual(verifier._cache, {})  # not remembered as invalid
        with mock.patch("ezytech.client.Client.whoami", return_value={"scope": "read", "workspace": {"workspaceId": "w"}}):
            self.assertIsNotNone(asyncio.run(verifier.verify_token(token)))
        for error, accepted in ((busy, True), (ended, False), (busy, False)):
            verifier._cache = {key: (0, value) for key, (_until, value) in verifier._cache.items()}
            with mock.patch("ezytech.client.Client.whoami", side_effect=error):
                self.assertEqual(asyncio.run(verifier.verify_token(token)) is not None, accepted)
        with mock.patch("ezytech_mcp.hosted.time.sleep") as sleep:
            verifier.client(token)._sleep(60)
        sleep.assert_called_once_with(1)

    def test_database_calls_can_use_their_own_address(self):
        verifier = hosted.EzytechTokenVerifier("https://api.example.test", "k" * 40, "https://mcp.example.test/mcp",
                                               internal=False, database_url="https://db.example.test")
        client = verifier.client("ezm_" + "a" * 43)
        self.assertEqual((client.url, client._database_url), ("https://api.example.test", "https://db.example.test"))

    def test_the_public_address_must_be_https(self):
        with self.assertRaises(ValueError):
            hosted.build({**self.environ, "EZYTECH_MCP_PUBLIC_URL": "http://mcp.example.test"})


if __name__ == "__main__":
    unittest.main()
