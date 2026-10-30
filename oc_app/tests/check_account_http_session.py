"""Account owns browser session issuance, verification and epoch revocation."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import patch

from oc_app.modules.account.adapters import users
from oc_app.modules.account.adapters.session_tokens import issue, verify
from oc_app.tests.account_sql_fixture import account_store, bind
from oc_app.tests.content_fixture import content_fixture
from oc_app.modules.account.domain import PERMISSIONS
from oc_app.modules.authorization.domain.errors import AuthorizationUnavailable
from oc_app.http_api.account import LoginThrottle, _service_error_status
from oc_app.http_api.identity_assertion import canonical_identity_assertion


REPO = Path(__file__).resolve().parents[2]
SECRET = "account-session-test-secret-with-more-than-32-bytes"
IDENTITY_SECRET = "identity-assertion-test-secret-with-more-than-32-bytes"
DEVICE_VERIFIER = "a" * 43
DEVICE_CHALLENGE = base64.urlsafe_b64encode(
    hashlib.sha256(DEVICE_VERIFIER.encode()).digest()
).rstrip(b"=").decode()


def _port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def _request(
    url: str,
    *,
    method: str = "GET",
    token: str | None = None,
    body: dict | None = None,
) -> tuple[int | None, dict]:
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(url, method=method, data=data, headers={
        "Accept": "application/json",
        **({"Content-Type": "application/json"} if data is not None else {}),
        **({"Authorization": f"Bearer {token}"} if token else {}),
    })
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return int(response.status), json.loads(response.read() or b"{}")
    except urllib.error.HTTPError as error:
        return int(error.code), json.loads(error.read() or b"{}")
    except urllib.error.URLError:
        return None, {}


def _token_contract(directory: str) -> None:
    class EmptyProjects:
        def list_projects(self) -> dict:
            return {"count": 0, "projects": []}

    with bind(account_store(Path(directory) / 'token.db', project_api=EmptyProjects())):
        account = users.ensure_owner("owner-a", plain="correct horse battery staple")["user"]
        token = issue(account, secret=SECRET, ttl_seconds=300, now=1_000)
        principal = verify(token, secret=SECRET, now=1_001)
        assert principal is not None and principal.subject == "owner-a"
        assert not principal.scopes
        assert principal.claims == {
            "account_epoch": 1,
            "session_epoch": 1,
            "credential_kind": "account_session",
        }
        assert verify(token + "x", secret=SECRET, now=1_001) is None
        assert verify(token, secret=SECRET, now=1_300) is None
        users.revoke_sessions("owner-a")
        assert verify(token, secret=SECRET, now=1_001) is None


def _http_contract(directory: str) -> None:
    from storage.api import StorageCatalog
    store = account_store(StorageCatalog(storage_root=directory).location('oc.object-db').path)
    from oc_app.bootstrap.storage import configure_storage, activate_sql_storage
    catalog, runtime = configure_storage(storage_root=directory)
    activate_sql_storage(catalog=catalog, runtime=runtime, mode='fresh', source_digest='account-http-fixture')
    writer = store.factory.connect()
    writer.close()  # no keeper: HTTP starts after the last managed writer closes
    with bind(store):
        users.ensure_owner("owner-b", plain="correct horse battery staple")
        users.authorize_identity("owner-b", "owner-b@example.com")
        invite = users.invite("member-b")["code"]

    port = _port()
    base = f"http://127.0.0.1:{port}"
    environment = dict(os.environ)
    environment.update({
        "PYTHONPATH": os.pathsep.join((
            str(REPO),
            environment.get("PYTHONPATH", ""),
        )),
        "OC_APP_HOST": "127.0.0.1",
        "OC_APP_PORT": str(port),
        "OC_APP_AUTH_ISSUER": "https://issuer.test",
        "OC_APP_AUTH_RESOURCE": base + "/mcp",
        "OC_ACCOUNT_SESSION_SECRET": SECRET,
        "OC_ACCOUNT_SESSION_TTL_SECONDS": "3600",
        "OC_IDENTITY_ASSERTION_SECRET": IDENTITY_SECRET,
        "OC_IDENTITY_ISSUER": "https://api.workos.com/",
        "OC_PLATFORM_ROOT": directory,
        "OC_STORAGE_ROOT": directory,
        "OC_CONTENT_PROVIDER": "openviking",
        "OC_OPENVIKING_URL": "http://127.0.0.1:1",
        "OC_OPENVIKING_API_KEY": "cold-fixture-no-server",
        "OC_OPENVIKING_ROOT_URI": "viking://resources/oc-content",
        "OC_OPENVIKING_COORDINATION_DIR": str(Path(directory) / "openviking-coordination"),
        # This contract exercises the bounded legacy HTTP fixture.  Production
        # hosts default to Authorization; access-v2 has dedicated live tests.
        "OC_AUTHORIZATION_ENFORCED": "0",
    })
    environment.pop("OC_APP_TOKEN_VERIFIER", None)
    process = subprocess.Popen(
        [sys.executable, "-m", "oc_app.hosts.service.main"], cwd=REPO, env=environment,
        stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True,
    )
    try:
        # WSL /mnt/c cold imports can exceed 20s; the default gate is unchanged.
        deadline = time.monotonic() + float(os.environ.get("OC_TEST_STARTUP_TIMEOUT", "20"))
        while time.monotonic() < deadline:
            if process.poll() is not None:
                raise AssertionError(f"OC App exited: {process.stderr.read()}")
            status, _ = _request(base + "/health/live")
            if status == 200:
                break
            time.sleep(0.05)
        else:
            raise AssertionError("OC App did not become live")

        status, body = _request(
            base + "/v1/account/authenticate", method="POST",
            body={"user_id": "owner-b", "password": "wrong-password"},
        )
        assert status == 401 and body["error"] == "bad_credentials"

        status, body = _request(
            base + "/v1/account/authenticate", method="POST",
            body={"user_id": "owner-b", "password": "correct horse battery staple"},
        )
        assert status == 200 and body["account"]["id"] == "owner-b"
        token = body["session_token"]
        assert token.startswith("oc1.") and body["expires_in"] == 3600

        identity = {
            "issuer": "https://api.workos.com",
            "subject": "user_http_fixture",
            "email": "owner-b@example.com",
            "display_name": "Owner B",
            "issued_at": int(time.time()),
            "nonce": "identity-http-fixture-nonce-000001",
        }
        identity["signature"] = hmac.new(
            IDENTITY_SECRET.encode(), canonical_identity_assertion(identity), hashlib.sha256,
        ).hexdigest()
        status, body = _request(
            base + "/v1/account/identity-session", method="POST", body=identity,
        )
        assert status == 200 and body["account"]["id"] == "owner-b"
        assert body["session_token"].startswith("oc1.")
        status, replayed = _request(
            base + "/v1/account/identity-session", method="POST", body=identity,
        )
        assert status == 400 and replayed["error"] == "identity_assertion_replayed"

        status, device = _request(
            base + "/v1/account/device-authorizations", method="POST",
            body={
                "agent": "pi",
                "machine_ref": "machine://singapore-2-a1b2c3d4",
                "machine_label": "Singapore 2",
                "code_challenge": DEVICE_CHALLENGE,
                "project_hint": "algorithm_practice",
            },
        )
        assert status == 201 and device["state"] == "pending"
        assert device["verification_uri_complete"].endswith("?request=" + device["user_code"])
        status, detail = _request(
            base + "/v1/account/device-authorizations/" + device["user_code"], token=token,
        )
        assert status == 200 and detail["machine_label"] == "Singapore 2"
        status, approved = _request(
            base + "/v1/account/device-authorizations/" + device["user_code"],
            method="POST", token=token, body={},
        )
        assert status == 200 and approved["state"] == "approved"
        authorization_code = approved["authorization_code"]
        status, rejected = _request(
            base + "/v1/account/device-authorizations/exchange", method="POST",
            body={"authorization_code": authorization_code, "code_verifier": "b" * 43},
        )
        assert status == 400 and rejected["error"] == "invalid_grant"
        status, enrolled = _request(
            base + "/v1/account/device-authorizations/exchange", method="POST",
            body={"authorization_code": authorization_code, "code_verifier": DEVICE_VERIFIER},
        )
        assert status == 200 and enrolled["principal_ref"] == "principal://owner-b"
        assert enrolled["machine_ref"] == "machine://singapore-2-a1b2c3d4"
        assert enrolled["client_credential"].startswith("oc_client_")
        status, consumed = _request(
            base + "/v1/account/device-authorizations/exchange", method="POST",
            body={"authorization_code": authorization_code, "code_verifier": DEVICE_VERIFIER},
        )
        assert status == 400 and consumed["error"] == "invalid_grant"
        status, issued_from_device = _request(
            base + "/v1/account/hands", method="POST",
            token=enrolled["client_credential"],
            body={"label": "device-pi-future-adapter", "engine": "codex"},
        )
        assert status == 201 and issued_from_device["kind"] == "hand"

        status, body = _request(base + "/v1/account/self", token=token)
        assert status == 200 and body["account"]["role"] == "owner"
        assert "account.manage" in body["account"]["effective_permissions"]
        status, body = _request(base + "/v1/account/permission-catalog", token=token)
        assert status == 200 and len(body["catalog"]["permissions"]) == len(PERMISSIONS)
        status, body = _request(base + "/v1/account/accounts", token=token)
        assert status == 200 and {row["id"] for row in body["users"]} == {"owner-b", "member-b"}
        status, body = _request(
            base + "/v1/account/accounts/invite", method="POST", token=token,
            body={"user_id": "owner-c", "display_name": "Owner C", "role": "owner"},
        )
        assert status == 422 and body["error"] == "owner_role_is_not_delegable"
        status, body = _request(
            base + "/v1/account/accounts/permissions", method="POST", token=token,
            body={
                "user_id": "member-b", "permission_profile": "full-collaborator",
                "permission_overrides": {"assistant.use": False},
            },
        )
        assert status == 422 and body["error"] == "expected_permission_revision_required"

        status, body = _request(base + "/v1/account/hands", method="POST", token=token,
                                body={"label": "owner-laptop", "engine": "cc"})
        assert status == 201 and body["kind"] == "hand"
        hand_token = body["token"]
        status, body = _request(
            base + "/v1/account/accounts/credentials?user_id=owner-b", token=token,
        )
        assert status == 200 and any(row["label"] == "owner-laptop" for row in body["credentials"])
        status, body = _request(
            base + "/v1/account/accounts/credentials?user_id=owner-b", token=hand_token,
        )
        assert status == 403 and body["permission"] == "account.manage"
        status, body = _request(
            base + "/v1/account/architecture-credentials", method="POST", token=token,
            body={"label": "owner-architecture", "engine": "codex"},
        )
        assert status == 201 and body["kind"] == "architecture"
        architecture_token = body["token"]
        status, body = _request(
            base + "/mcp", method="POST", token=architecture_token,
            body={"jsonrpc": "2.0", "id": 1, "method": "initialize",
                  "params": {"protocolVersion": "2025-03-26", "capabilities": {},
                             "clientInfo": {"name": "wrong-surface", "version": "1"}}},
        )
        assert status == 403 and body["error"] == "hand_credential_required"
        status, body = _request(base + "/v1/account/client-credentials", method="POST",
                                token=token, body={"label": "owner-laptop-client"})
        assert status == 201 and body["kind"] == "client" and body["engine"] == "client"
        client_token = body["token"]
        status, body = _request(base + "/v1/projects", token=client_token)
        assert status == 401 and body["error"] == "unauthorized"
        status, body = _request(base + "/v1/account/hands", method="POST", token=client_token,
                                body={"label": "owner-codex", "engine": "codex"})
        assert status == 201 and body["kind"] == "hand"
        status, body = _request(base + "/v1/account/client-credentials", method="POST",
                                token=client_token, body={"label": "escalation"})
        assert status == 403 and body["error"] == "account_session_required"
        status, body = _request(base + "/v1/account/hands", token=token)
        assert status == 200 and any(
            row["label"] == "owner-laptop" for row in body["hands"]
        )
        status, body = _request(base + "/v1/bootstrap/sessions", method="POST", token=token,
                                body={"label": "join-once", "engine": "cc", "ttl_seconds": 120})
        assert status == 201 and body["kind"] == "bootstrap" and body["expires_in"] == 120
        bootstrap_token = body["token"]
        status, _ = _request(base + "/v1/distribution/targets/claude-code/manifest",
                             token=bootstrap_token)
        assert status == 200
        status, body = _request(base + "/mcp", method="POST", token=bootstrap_token,
                                body={"jsonrpc": "2.0", "id": 1, "method": "initialize",
                                      "params": {"protocolVersion": "2025-03-26", "capabilities": {},
                                                 "clientInfo": {"name": "bad", "version": "1"}}})
        assert status == 403 and body["error"] == "hand_credential_required"
        status, body = _request(base + "/v1/account/hands/owner-laptop", method="DELETE", token=token)
        assert status == 200 and body["ok"]
        status, _ = _request(base + "/v1/distribution/targets/claude-code/manifest", token=hand_token)
        assert status == 401

        status, body = _request(
            base + "/v1/account/activate", method="POST",
            body={"code": invite, "password": "member secure password"},
        )
        assert status == 200 and body["account"]["id"] == "member-b"
        member_token = body["session_token"]
        status, body = _request(base + "/v1/account/self", token=member_token)
        assert status == 200 and body["account"]["role"] == "member"
        status, body = _request(base + "/v1/account/permission-catalog", token=member_token)
        assert status == 200 and len(body["catalog"]["permissions"]) == len(PERMISSIONS)
        status, body = _request(
            base + "/v1/account/accounts/credentials?user_id=member-b", token=member_token,
        )
        assert status == 403 and body["permission"] == "account.manage"
        status, body = _request(
            base + "/v1/account/architecture-credentials", method="POST",
            token=member_token, body={"label": "member-architecture", "engine": "cc"},
        )
        assert status == 201 and body["kind"] == "architecture"
        status, body = _request(
            base + "/v1/account/accounts/permissions", method="POST", token=token,
            body={
                "user_id": "member-b",
                "permission_profile": "full-collaborator",
                "permission_overrides": {"architecture.use": False},
                "expected_revision": 1,
            },
        )
        assert status == 200 and body["user"]["permission_revision"] == 2
        status, body = _request(
            base + "/v1/account/accounts/permissions", method="POST", token=token,
            body={
                "user_id": "member-b",
                "permission_profile": "full-collaborator",
                "permission_overrides": {},
                "expected_revision": 1,
            },
        )
        assert status == 409 and body["error"] == "revision_conflict"
        assert body["current"]["permission_revision"] == 2
        status, body = _request(
            base + "/v1/account/architecture-credentials", method="POST",
            token=member_token, body={"label": "member-architecture-2", "engine": "cc"},
        )
        assert status == 403 and body == {
            "error": "permission_required", "permission": "architecture.use",
        }
        status, body = _request(
            base + "/v1/account/accounts/credentials?user_id=member-b", token=token,
        )
        assert status == 200 and any(
            row["label"] == "member-architecture" and not row["revoked"]
            for row in body["credentials"]
        )
        status, body = _request(
            base + "/v1/account/accounts/credentials/revoke", method="POST", token=token,
            body={
                "user_id": "member-b", "label": "member-architecture",
                "kind": "architecture",
            },
        )
        assert status == 200 and body["ok"] is True
        status, body = _request(base + "/v1/account/accounts", token=member_token)
        assert status == 403 and body["permission"] == "account.manage"
        status, body = _request(
            base + "/v1/account/session-epoch?user_id=owner-b", token=member_token
        )
        assert status == 403 and body["permission"] == "account.manage"

        status, body = _request(base + "/v1/projects", token=token)
        assert status == 200 and isinstance(body.get("projects"), list)

        status, unknown_request = _request(
            base + "/v1/account/password-reset-requests", method="POST",
            body={"user_id": "missing-user"},
        )
        assert status == 202
        status, known_request = _request(
            base + "/v1/account/password-reset-requests", method="POST",
            body={"user_id": "member-b"},
        )
        assert status == 202 and known_request == unknown_request == {"ok": True, "accepted": True}
        status, accounts = _request(base + "/v1/account/accounts", token=token)
        assert status == 200 and [
            row["user_id"] for row in accounts["password_reset_requests"]
        ] == ["member-b"]
        status, issued_reset = _request(
            base + "/v1/account/accounts/password-reset", method="POST", token=token,
            body={"user_id": "member-b", "ttl_minutes": 30},
        )
        assert status == 201 and issued_reset["code"].startswith("oc_reset_")
        status, reset = _request(
            base + "/v1/account/password-reset", method="POST",
            body={"code": issued_reset["code"], "password": "member replacement password"},
        )
        assert status == 200 and reset["account"]["id"] == "member-b"
        replacement_token = reset["session_token"]
        status, body = _request(base + "/v1/account/self", token=member_token)
        assert status == 401 and body["error"] == "unauthorized"
        status, body = _request(base + "/v1/account/self", token=replacement_token)
        assert status == 200 and body["account"]["id"] == "member-b"
        status, closed = _request(
            base + "/v1/account/owner-bootstrap/status", method="POST",
            body={"code": "oc_bootstrap_unknown"},
        )
        assert status == 200 and closed["state"] == "closed"

        with bind(store):
            users.revoke_sessions("owner-b")
        status, body = _request(base + "/v1/account/self", token=token)
        assert status == 401 and body["error"] == "unauthorized"
    finally:
        writer.close()
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=10)
        if process.stderr is not None:
            process.stderr.close()


def _bootstrap_http_contract(directory: str) -> None:
    from storage.api import StorageCatalog
    from oc_app.bootstrap.storage import configure_storage, activate_sql_storage

    store = account_store(StorageCatalog(storage_root=directory).location("oc.object-db").path)
    catalog, runtime = configure_storage(storage_root=directory)
    activate_sql_storage(
        catalog=catalog, runtime=runtime, mode="fresh",
        source_digest="account-bootstrap-http-fixture",
    )
    with bind(store):
        bootstrap = users.issue_owner_bootstrap(15)
    port = _port()
    base = f"http://127.0.0.1:{port}"
    environment = dict(os.environ)
    environment.update({
        "PYTHONPATH": os.pathsep.join((
            str(REPO),
            environment.get("PYTHONPATH", ""),
        )),
        "OC_APP_HOST": "127.0.0.1",
        "OC_APP_PORT": str(port),
        "OC_APP_AUTH_ISSUER": "https://issuer.test",
        "OC_APP_AUTH_RESOURCE": base + "/mcp",
        "OC_ACCOUNT_SESSION_SECRET": SECRET,
        "OC_ACCOUNT_SESSION_TTL_SECONDS": "3600",
        "OC_PLATFORM_ROOT": directory,
        "OC_STORAGE_ROOT": directory,
        "OC_CONTENT_PROVIDER": "openviking",
        "OC_OPENVIKING_URL": "http://127.0.0.1:1",
        "OC_OPENVIKING_API_KEY": "cold-fixture-no-server",
        "OC_OPENVIKING_ROOT_URI": "viking://resources/oc-content",
        "OC_OPENVIKING_COORDINATION_DIR": str(Path(directory) / "openviking-coordination"),
        "OC_AUTHORIZATION_ENFORCED": "0",
    })
    environment.pop("OC_APP_TOKEN_VERIFIER", None)
    process = subprocess.Popen(
        [sys.executable, "-m", "oc_app.hosts.service.main"], cwd=REPO, env=environment,
        stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True,
    )
    try:
        deadline = time.monotonic() + float(os.environ.get("OC_TEST_STARTUP_TIMEOUT", "20"))
        while time.monotonic() < deadline:
            if process.poll() is not None:
                raise AssertionError(f"OC App exited: {process.stderr.read()}")
            status, _ = _request(base + "/health/live")
            if status == 200:
                break
            time.sleep(0.05)
        else:
            raise AssertionError("OC App did not become live")

        status, available = _request(
            base + "/v1/account/owner-bootstrap/status", method="POST",
            body={"code": bootstrap["code"]},
        )
        assert status == 200 and available["state"] == "available"
        status, created = _request(
            base + "/v1/account/owner-bootstrap", method="POST",
            body={
                "code": bootstrap["code"], "user_id": "first-owner",
                "display_name": "First Owner", "password": "correct horse battery staple",
            },
        )
        assert status == 200 and created["account"]["role"] == "owner"
        assert created["session_token"].startswith("oc1.")
        assert created.get("lifecycle_receipt", {}).get("ok") is True
        status, closed = _request(
            base + "/v1/account/owner-bootstrap/status", method="POST",
            body={"code": bootstrap["code"]},
        )
        assert status == 200 and closed["state"] == "closed"
        status, repeated = _request(
            base + "/v1/account/owner-bootstrap", method="POST",
            body={
                "code": bootstrap["code"], "user_id": "second-owner",
                "display_name": "Second Owner", "password": "correct horse battery staple",
            },
        )
        assert status == 400 and repeated["error"] == "invalid_bootstrap"
    finally:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=10)
        if process.stderr is not None:
            process.stderr.close()


def check() -> None:
    assert _service_error_status(AuthorizationUnavailable("authorization_authority_inactive")) == 503
    assert _service_error_status(RuntimeError("owner_role_is_not_delegable")) == 422
    assert _service_error_status(ValueError("membership_revision_conflict")) == 409
    assert _service_error_status(PermissionError("project_not_found")) == 404
    assert _service_error_status(PermissionError("tenant_owner_required")) == 403
    assert _service_error_status(ValueError("invalid_tenant_role")) == 422
    throttle = LoginThrottle()
    for _ in range(8):
        throttle.fail("source-a", 1_000.0)
    assert throttle.blocked_for("source-a", 1_001.0) > 0
    assert throttle.blocked_for("source-b", 1_001.0) == 0
    throttle.reset("source-a")
    assert throttle.blocked_for("source-a", 1_001.0) == 0
    with tempfile.TemporaryDirectory(prefix="oc-account-session-") as directory:
        _token_contract(directory)
    with (tempfile.TemporaryDirectory(prefix="oc-account-http-") as directory,
          content_fixture(directory) as content,
          patch.dict(os.environ, content.environment)):
        _http_contract(directory)
    with (tempfile.TemporaryDirectory(prefix="oc-account-bootstrap-http-") as directory,
          content_fixture(directory) as content,
          patch.dict(os.environ, content.environment)):
        _bootstrap_http_contract(directory)


def main() -> int:
    check()
    print("oc_app Account HTTP: session, recovery and first-Owner contracts pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
