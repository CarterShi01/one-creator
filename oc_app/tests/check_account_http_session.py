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

from oc_app.modules.account.adapters import session_tokens, users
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


def _identity_assertion(subject: str, email: str, nonce: str) -> dict:
    identity = {
        "issuer": "https://api.workos.com",
        "subject": subject,
        "email": email,
        "display_name": subject,
        "issued_at": int(time.time()),
        "nonce": nonce,
    }
    identity["signature"] = hmac.new(
        IDENTITY_SECRET.encode(), canonical_identity_assertion(identity), hashlib.sha256,
    ).hexdigest()
    return identity


def _token_contract(directory: str) -> None:
    class EmptyProjects:
        def list_projects(self) -> dict:
            return {"count": 0, "projects": []}

    store = account_store(Path(directory) / 'token.db', project_api=EmptyProjects())
    with bind(store):
        account = users.ensure_owner("owner-a")["user"]
        token = issue(account, secret=SECRET, ttl_seconds=300, now=1_000)
        # Signing one session out leaves the epoch and every other session alive.
        signed_out = issue(account, secret=SECRET, ttl_seconds=300, now=1_000)
        assert verify(signed_out, secret=SECRET, now=1_001) is not None
        assert store.adapter(session_tokens).revoke_session(signed_out, secret=SECRET, now=1_001)
        assert verify(signed_out, secret=SECRET, now=1_001) is None
        assert not store.adapter(session_tokens).revoke_session(token + "x", secret=SECRET, now=1_001)
        # Rows are kept only until the token would have expired anyway.
        later = issue(account, secret=SECRET, ttl_seconds=300, now=2_000)
        assert store.adapter(session_tokens).revoke_session(later, secret=SECRET, now=2_000)
        assert [row[0] for row in store.factory.connect().execute(
            "SELECT user_id FROM oc_account_session_revocation")] == ["owner-a"]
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
        users.ensure_owner("owner-b")
        users.authorize_identity("owner-b", "owner-b@example.com")
        assert users.invite_identity("member-b", "member-b@example.com")["ok"]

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
        "OC_CONTENT_PROVIDER": "local",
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

        identity = _identity_assertion(
            "user_http_fixture", "owner-b@example.com",
            "identity-http-fixture-nonce-000001",
        )
        status, body = _request(
            base + "/v1/account/identity-session", method="POST", body=identity,
        )
        assert status == 200 and body["account"]["id"] == "owner-b"
        token = body["session_token"]
        assert token.startswith("oc1.") and body["expires_in"] == 3600
        status, replayed = _request(
            base + "/v1/account/identity-session", method="POST", body=identity,
        )
        assert status == 400 and replayed["error"] == "identity_assertion_replayed"

        # OC Autopilot (ADR 0155): a signed-in person gets a one-time install code;
        # the install command spends it once for this machine's MCP credential.
        status, registration = _request(
            base + "/v1/account/autopilot/registrations", method="POST", token=token, body={},
        )
        assert status == 201 and registration["token"].startswith("oc_bootstrap_"), registration
        assert registration["expires_in"] == 3600
        status, _ = _request(
            base + "/v1/account/autopilot/registrations", method="POST",
            token=registration["token"], body={},
        )
        assert status == 403
        status, wrong = _request(
            base + "/v1/account/autopilot/register", method="POST", token=token,
            body={"machine_ref": "machine://build-01"},
        )
        assert status == 403 and wrong["error"] == "autopilot_registration_required"
        status, bad_machine = _request(
            base + "/v1/account/autopilot/register", method="POST",
            token=registration["token"], body={"machine_ref": "build-01"},
        )
        assert status == 422 and bad_machine["error"] == "invalid_machine_ref"
        status, registered = _request(
            base + "/v1/account/autopilot/register", method="POST",
            token=registration["token"], body={"machine_ref": "machine://build-01"},
        )
        assert status == 201 and registered["token"].startswith("oc_hand_"), registered
        assert registered["label"] == "build-01-autopilot"
        assert registered["principal_ref"] == "principal://owner-b"
        status, _ = _request(
            base + "/v1/account/autopilot/register", method="POST",
            token=registration["token"], body={"machine_ref": "machine://build-01"},
        )
        assert status == 401, "a spent install code must not register a second machine"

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
            base + "/v1/account/accounts/identity-invite", method="POST", token=token,
            body={
                "user_id": "owner-c", "email": "owner-c@example.com",
                "display_name": "Owner C", "role": "owner",
            },
        )
        assert status == 422 and body["error"] == "owner_role_is_not_delegable"
        status, body = _request(
            base + "/v1/account/accounts/permissions", method="POST", token=token,
            body={
                "user_id": "member-b", "permission_profile": "full-collaborator",
                "permission_overrides": {"automation.manage": False},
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
            base + "/v1/account/identity-session", method="POST",
            body=_identity_assertion(
                "member_http_fixture", "member-b@example.com",
                "identity-http-fixture-member-00001",
            ),
        )
        assert status == 200 and body["account"]["id"] == "member-b"
        member_token = body["session_token"]
        status, body = _request(base + "/v1/account/self", token=member_token)
        assert status == 200 and body["account"]["role"] == "member"
        assert body["identity"] == {
            "email": "member-b@example.com",
            "display_name": "member_http_fixture",
        }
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
        for retired_path in (
            "/v1/account/authenticate",
            "/v1/account/activate",
            "/v1/account/password-reset-requests",
            "/v1/account/password-reset",
            "/v1/account/owner-bootstrap/status",
            "/v1/account/owner-bootstrap",
            "/v1/account/accounts/password-reset",
            "/v1/account/accounts/invite",
        ):
            retired_status, retired = _request(
                base + retired_path, method="POST", token=token, body={},
            )
            assert retired_status == 404 and retired["error"] == "not_found", retired_path

        # The anonymous admission export is gone (06-F27).
        import http.client

        def _status(path: str, headers: dict | None = None, method: str = "GET") -> int:
            connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            try:
                connection.request(method, path, headers=headers or {})
                response = connection.getresponse()
                response.read()
                return int(response.status)
            finally:
                connection.close()

        for retired_path in ("/admission", "/v1/account/admission"):
            assert _status(retired_path) in {401, 404}, retired_path
            assert _status(retired_path, {"Authorization": f"Bearer {token}"}) == 404, retired_path

        # Signing out ends only that browser session (06-F37): a copied token
        # stops working; the person's Agent credential and other sessions do not.
        status, body = _request(
            base + "/v1/account/identity-session", method="POST",
            body=_identity_assertion(
                "user_http_fixture", "owner-b@example.com",
                "identity-http-fixture-signout-0001",
            ),
        )
        assert status == 200
        leaving = body["session_token"]
        status, body = _request(base + "/v1/account/hands", method="POST", token=leaving,
                                body={"label": "owner-agent", "engine": "cc"})
        assert status == 201
        agent_token = body["token"]
        signed_out = _status("/v1/auth/logout", {
            "Cookie": "oc_session=" + leaving, "Origin": base, "Sec-Fetch-Site": "same-origin",
        }, method="POST")
        assert signed_out in {302, 303}, signed_out
        status, body = _request(base + "/v1/account/self", token=leaving)
        assert status == 401 and body["error"] == "unauthorized"
        status, _ = _request(base + "/v1/distribution/targets/claude-code/manifest",
                             token=agent_token)
        assert status == 200
        status, _ = _request(base + "/v1/account/self", token=token)
        assert status == 200
        # Installed clients revoke a machine's credential as ``hands/hand/<label>``.
        status, body = _request(base + "/v1/account/hands/hand/owner-agent", method="DELETE",
                                token=token)
        assert status == 200 and body["ok"], body
        status, _ = _request(base + "/v1/distribution/targets/claude-code/manifest",
                             token=agent_token)
        assert status == 401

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


def main() -> int:
    check()
    print("oc_app Account HTTP: WorkOS session, invitation, device and retired-password contracts pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
