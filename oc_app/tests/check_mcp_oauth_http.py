"""End-to-end OAuth discovery, browser consent, token and MCP boundary contract."""

from __future__ import annotations

import base64
import hashlib
import http.client
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

from oc_app.modules.account.adapters import users
from oc_app.modules.account.adapters.session_tokens import issue
from oc_app.tests.account_sql_fixture import account_store, bind
from oc_app.bootstrap.storage import activate_sql_storage, configure_storage
from storage.api import StorageCatalog


REPO = Path(__file__).resolve().parents[2]
SECRET = "oauth-http-account-session-secret-more-than-32-bytes"
VERIFIER = "v" * 43
CHALLENGE = base64.urlsafe_b64encode(
    hashlib.sha256(VERIFIER.encode()).digest()
).rstrip(b"=").decode()


def _port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def _request(port: int, method: str, path: str, *, body: bytes | None = None,
             headers: dict[str, str] | None = None) -> tuple[int, dict[str, str], bytes]:
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        connection.request(method, path, body=body, headers=headers or {})
        response = connection.getresponse()
        return response.status, {key.lower(): value for key, value in response.getheaders()}, response.read()
    finally:
        connection.close()


def _json(port: int, method: str, path: str, value: dict | None = None,
          headers: dict[str, str] | None = None) -> tuple[int, dict[str, str], dict]:
    supplied = dict(headers or {})
    raw = json.dumps(value).encode() if value is not None else None
    if raw is not None:
        supplied["content-type"] = "application/json"
    status, response_headers, body = _request(port, method, path, body=raw, headers=supplied)
    return status, response_headers, json.loads(body or b"{}")


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="oc-oauth-http-") as directory:
        catalog = StorageCatalog(storage_root=directory)
        store = account_store(catalog.location("oc.object-db").path)
        with bind(store):
            account = users.ensure_owner("owner-oauth")["user"]
            session = issue(account, secret=SECRET, ttl_seconds=3600)
        active_catalog, runtime = configure_storage(storage_root=directory)
        activate_sql_storage(
            catalog=active_catalog, runtime=runtime, mode="fresh",
            source_digest="mcp-oauth-http-fixture",
        )

        port = _port()
        origin = f"http://127.0.0.1:{port}"
        resource = origin + "/mcp"
        environment = dict(os.environ)
        environment.update({
            "PYTHONPATH": os.pathsep.join((str(REPO), environment.get("PYTHONPATH", ""))),
            "OC_APP_HOST": "127.0.0.1", "OC_APP_PORT": str(port),
            "OC_APP_AUTH_ISSUER": origin, "OC_APP_AUTH_RESOURCE": resource,
            "OC_ACCOUNT_SESSION_SECRET": SECRET,
            "OC_PLATFORM_ROOT": directory, "OC_STORAGE_ROOT": directory,
            "OC_CONTENT_PROVIDER": "local",
            "OC_AUTHORIZATION_ENFORCED": "0",
        })
        environment.pop("OC_APP_TOKEN_VERIFIER", None)
        process = subprocess.Popen(
            [sys.executable, "-m", "oc_app.hosts.service.main"],
            cwd=REPO, env=environment, stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE, text=True,
        )
        try:
            # A cold full-graph compile is CPU-heavy and can take longer when
            # this process runs beside the graph/runtime suites. Keep startup
            # bounded, but allow the same configurable budget as other live
            # OC App process checks.
            startup_timeout = float(os.environ.get("OC_TEST_STARTUP_TIMEOUT", "60"))
            deadline = time.monotonic() + startup_timeout
            while time.monotonic() < deadline:
                if process.poll() is not None:
                    raise AssertionError(f"OC App exited: {process.stderr.read()}")
                try:
                    status, _, _ = _request(port, "GET", "/health/live")
                except OSError:
                    status = 0
                if status == 200:
                    break
                time.sleep(0.05)
            else:
                stderr = ""
                if process.poll() is not None and process.stderr is not None:
                    stderr = process.stderr.read()
                raise AssertionError(
                    f"OC App did not start within {startup_timeout:g} seconds"
                    + (f": {stderr}" if stderr else "")
                )

            status, _, metadata = _json(
                port, "GET", "/.well-known/oauth-authorization-server"
            )
            assert status == 200 and metadata["issuer"] == origin
            assert metadata["registration_endpoint"] == origin + "/oauth/register"
            status, _, protected = _json(
                port, "GET", "/.well-known/oauth-protected-resource"
            )
            assert status == 200 and protected == {
                "resource": resource, "authorization_servers": [origin],
                "scopes_supported": ["oc:mcp"], "bearer_methods_supported": ["header"],
                "resource_name": "One Creator MCP",
            }

            status, _, rejected = _json(port, "POST", "/oauth/register", {
                "client_name": "Bad", "redirect_uris": ["http://evil.example/callback"],
            })
            assert status == 400 and rejected["error"] == "invalid_redirect_uri"
            redirect_uri = "http://127.0.0.1:49152/callback"
            status, _, client = _json(port, "POST", "/oauth/register", {
                "client_name": "OAuth HTTP Test", "redirect_uris": [redirect_uri],
                "grant_types": ["authorization_code", "refresh_token"],
                "token_endpoint_auth_method": "none",
            })
            assert status == 201 and client["client_id"].startswith("oc_")
            authorize = {
                "response_type": "code", "client_id": client["client_id"],
                "redirect_uri": redirect_uri, "scope": "oc:mcp", "resource": resource,
                "state": "desktop-state", "code_challenge": CHALLENGE,
                "code_challenge_method": "S256",
            }
            path = "/oauth/authorize?" + urlencode(authorize)
            status, headers, _ = _request(port, "GET", path)
            assert status == 303 and headers["location"].startswith("/v1/auth/start?")
            status, headers, consent = _request(
                port, "GET", path, headers={"cookie": f"oc_session={session}"},
            )
            assert status == 200 and b"OAuth HTTP Test" in consent
            assert "frame-ancestors 'none'" in headers["content-security-policy"]
            assert "form-action 'self' http://127.0.0.1:49152;" in headers["content-security-policy"]
            # A real Chromium form POST otherwise carries ``Origin: null`` and
            # is rejected by the transport before OAuth sees the request.
            # Only the issuer origin, never this one-time query, may be sent.
            assert headers["referrer-policy"] == "origin"

            approval = urlencode({**authorize, "decision": "approve"}).encode()
            status, headers, _ = _request(
                port, "POST", "/oauth/authorize", body=approval,
                headers={
                    "content-type": "application/x-www-form-urlencoded",
                    "cookie": f"oc_session={session}", "origin": origin,
                },
            )
            assert status == 303
            callback = urlsplit(headers["location"])
            code = parse_qs(callback.query)["code"][0]
            assert parse_qs(callback.query)["state"] == ["desktop-state"]

            token_form = urlencode({
                "grant_type": "authorization_code", "client_id": client["client_id"],
                "redirect_uri": redirect_uri, "code": code,
                "code_verifier": VERIFIER, "resource": resource,
            }).encode()
            status, _, raw = _request(
                port, "POST", "/oauth/token", body=token_form,
                headers={"content-type": "application/x-www-form-urlencoded"},
            )
            tokens = json.loads(raw)
            assert status == 200 and tokens["scope"] == "oc:mcp"
            status, _, denied = _json(
                port, "GET", "/v1/account/self",
                headers={"authorization": "Bearer " + tokens["access_token"]},
            )
            assert status == 403 and denied["error"] == "mcp_only_credential"
            status, _, denied = _json(
                port, "GET", "/v1/distribution/targets/codex/manifest",
                headers={"authorization": "Bearer " + tokens["access_token"]},
            )
            assert status == 401 and denied["error"] == "unauthorized"

            initialize = json.dumps({
                "jsonrpc": "2.0", "id": 1, "method": "initialize",
                "params": {"protocolVersion": "2025-11-25", "capabilities": {},
                           "clientInfo": {"name": "oauth-http-test", "version": "1"}},
            }).encode()
            status, _, initialized = _request(
                port, "POST", "/mcp", body=initialize,
                headers={
                    "content-type": "application/json", "accept": "application/json, text/event-stream",
                    "authorization": "Bearer " + tokens["access_token"],
                },
            )
            assert status == 200 and b'"result"' in initialized

            refresh_form = urlencode({
                "grant_type": "refresh_token", "client_id": client["client_id"],
                "refresh_token": tokens["refresh_token"], "resource": resource,
            }).encode()
            status, _, raw = _request(
                port, "POST", "/oauth/token", body=refresh_form,
                headers={"content-type": "application/x-www-form-urlencoded"},
            )
            rotated = json.loads(raw)
            assert status == 200 and rotated["refresh_token"] != tokens["refresh_token"]
            revoke_form = urlencode({"token": rotated["access_token"]}).encode()
            status, _, _ = _request(
                port, "POST", "/oauth/revoke", body=revoke_form,
                headers={"content-type": "application/x-www-form-urlencoded"},
            )
            assert status == 200
            status, headers, _ = _request(
                port, "POST", "/mcp", body=initialize,
                headers={
                    "content-type": "application/json", "accept": "application/json, text/event-stream",
                    "authorization": "Bearer " + rotated["access_token"],
                },
            )
            assert status == 401
            assert "resource_metadata=" in headers["www-authenticate"]
        finally:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)

    print("MCP OAuth HTTP: discovery, consent, PKCE, MCP, refresh and revoke pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
