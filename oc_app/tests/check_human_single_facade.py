"""Browsers reach the one OC App ``/v1`` human API with the Account session cookie."""

from __future__ import annotations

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
from oc_app.modules.account.adapters.session_tokens import issue


REPO = Path(__file__).resolve().parents[2]
SECRET = "human-account-session-test-secret-more-than-32-bytes"


def _port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def _request(
    url: str,
    *,
    method: str = "GET",
    body: dict | None = None,
    cookie: str | None = None,
    headers: dict[str, str] | None = None,
) -> tuple[int | None, dict, str | None]:
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(url, method=method, data=data, headers={
        "Accept": "application/json",
        **({"Content-Type": "application/json"} if data is not None else {}),
        **({"Cookie": cookie} if cookie else {}),
        **(headers or {}),
    })
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return (
                int(response.status),
                json.loads(response.read() or b"{}"),
                response.headers.get("Set-Cookie"),
            )
    except urllib.error.HTTPError as error:
        raw = error.read() or b"{}"
        try:
            value = json.loads(raw)
        except ValueError:
            value = {"raw": raw.decode("utf-8", "replace")}
        return int(error.code), value, error.headers.get("Set-Cookie")
    except (urllib.error.URLError, TimeoutError, ConnectionError):
        return None, {}, None


def _wait(process: subprocess.Popen, url: str, name: str) -> None:
    deadline = time.monotonic() + float(os.environ.get('OC_TEST_STARTUP_TIMEOUT', '180'))
    while time.monotonic() < deadline:
        if process.poll() is not None:
            stderr = process.stderr.read() if process.stderr is not None else ""
            raise AssertionError(f"{name} exited: {stderr}")
        status, _, _ = _request(url)
        if status == 200:
            return
        time.sleep(0.05)
    process.terminate()
    try:
        _, stderr = process.communicate(timeout=10)
    except subprocess.TimeoutExpired:
        process.kill()
        _, stderr = process.communicate()
    raise AssertionError(f"{name} did not become live: {(stderr or '')[-3000:]}")


def check() -> None:
    app_port = _port()
    app_base = f"http://127.0.0.1:{app_port}"
    with tempfile.TemporaryDirectory(prefix="oc-human-facade-") as directory:
        from oc_app.bootstrap.storage import activate_sql_storage, configure_storage
        from storage.api import StorageCatalog
        from oc_app.tests.account_sql_fixture import account_store, bind
        store = account_store(StorageCatalog(storage_root=directory).location('oc.object-db').path)
        catalog, runtime = configure_storage(storage_root=directory)
        activate_sql_storage(
            catalog=catalog, runtime=runtime, mode="fresh",
            source_digest="human-facade-test",
        )
        writer = store.factory.connect()
        with bind(store):
            owner = users.ensure_owner("owner-c")["user"]
            account_token = issue(owner, secret=SECRET, ttl_seconds=3600)
            accounts = users.list_users()["users"]

        from oc_app.modules.authorization.adapters import (
            LegacyAccountImporter,
            SqlAuthorizationRepository,
        )
        authorization = SqlAuthorizationRepository(factory=runtime.relational)
        importer = LegacyAccountImporter(authorization)
        plan = importer.plan(
            tenant_id="oc", accounts=accounts,
            now="2026-10-15T08:00:00+00:00",
        )
        importer.apply(
            plan, approved_digest=plan.source_digest,
            activated_at="2026-10-15T08:00:00+00:00",
        )

        app_env = dict(os.environ)
        app_env.update({
            "OC_PLATFORM_ROOT": directory,
            "OC_STORAGE_ROOT": directory,
            "OC_ACCOUNT_SESSION_SECRET": SECRET,
            "OC_ACCOUNT_SESSION_TTL_SECONDS": "3600",
            "OC_CONTENT_PROVIDER": "local",
            "OC_LOCAL_CONTENT_ROOT": str(Path(directory) / "content"),
            "PYTHONPATH": os.pathsep.join((str(REPO), os.environ.get("PYTHONPATH", ""))),
            "OC_APP_HOST": "127.0.0.1",
            "OC_APP_PORT": str(app_port),
            "OC_APP_AUTH_ISSUER": "https://issuer.test",
            "OC_APP_AUTH_RESOURCE": app_base + "/mcp",
            "OC_PRIVATE_PUBLIC_ORIGIN": app_base,
            "OC_APP_ALLOWED_ORIGINS": app_base,
            "OC_APP_ALLOWED_HOSTS": f"127.0.0.1:{app_port}",
            "OC_COOKIE_SECURE": "0",
            "CONTEXTOCTOPUS_RELEASE_VERSION": "0.0.0-test",
        })
        for name in ("OC_APP_TOKEN_VERIFIER", "OC_IDENTITY_PROVIDER", "OC_OIDC_PROVIDER_ENABLED",
                     "OC_LOGIN_BYPASS", "OC_LOGIN_BYPASS_PRINCIPAL_TOKEN"):
            app_env.pop(name, None)

        app_process = subprocess.Popen(
            [sys.executable, "-m", "oc_app.hosts.service.main"], cwd=REPO, env=app_env,
            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True,
        )
        try:
            _wait(app_process, app_base + "/health/live", "OC App")

            status, body, _ = _request(app_base + "/v1/server-info")
            assert status == 200 and body["schema"] == "oc.server-info/1", (status, body)
            assert body["product_version"] == "0.0.0-test" and body["api_contract"] == 1

            status, body, _ = _request(app_base + "/v1/me")
            assert status == 200 and body["login_required"] is True and body["authed"] is False
            assert body["login_url"] is None, body
            status, body, _ = _request(app_base + "/v1/auth/start")
            assert status == 503 and body["error"] == "identity_provider_not_configured"

            status, body, _ = _request(app_base + "/v1/plan")
            assert status == 401, (status, body)
            cookie = "oc_session=" + account_token

            status, body, _ = _request(app_base + "/v1/me", cookie=cookie)
            assert status == 200 and body["authed"] is True and body["user"] == "owner-c", body
            principal = body["principal"]
            assert principal["kind"] == "founder" and principal["id"] == "owner-c"
            assert "team.govern" in principal["permissions"]
            assert "runtime.workbench" not in principal["permissions"]  # retired (06-F18)
            assert type(principal["permission_revision"]) is int \
                and principal["permission_revision"] >= 1

            status, body, _ = _request(app_base + "/v1/account/self", cookie=cookie)
            assert status == 200 and body["account"]["id"] == "owner-c", (status, body)
            status, body, _ = _request(app_base + "/v1/receipts", cookie=cookie)
            assert status == 200, (status, body)
            status, body, _ = _request(app_base + "/v1/system/role-map", cookie=cookie)
            assert status == 200 and body["schema"] == "oc.mcp-role-map/2", status

            # A cookie-authenticated state change needs a same-origin proof.
            seen = {"subject_ref": "project://facade-check"}
            status, body, _ = _request(app_base + "/v1/automation/seen", method="POST", body=seen, cookie=cookie)
            assert status == 403 and body["error"] == "cross_site_request", (status, body)
            status, body, _ = _request(app_base + "/v1/automation/seen", method="POST", body=seen, cookie=cookie,
                                       headers={"Origin": "https://evil.example"})
            assert status == 403, (status, body)
            status, body, _ = _request(app_base + "/v1/automation/seen", method="POST", body=seen, cookie=cookie,
                                       headers={"Origin": app_base})
            assert status != 403, (status, body)

            # The same session works as an explicit bearer for non-browser clients.
            status, body, _ = _request(app_base + "/v1/me", headers={"Authorization": f"Bearer {account_token}"})
            assert status == 200 and body["authed"] is True

            with bind(store):
                users.revoke_sessions("owner-c")
            status, body, _ = _request(app_base + "/v1/me", cookie=cookie)
            assert status == 200 and body["authed"] is False
            status, body, _ = _request(app_base + "/v1/account/self", cookie=cookie)
            assert status == 401, (status, body)
        finally:
            writer.close()
            app_process.terminate()
            try:
                app_process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                app_process.kill()
                app_process.wait(timeout=10)
            if app_process.stderr is not None:
                app_process.stderr.close()
            runtime.relational.close_pooled()
            store.factory.close_pooled()


def main() -> int:
    check()
    print("Human single facade: /v1 cookie session, probe, cross-site guard and revocation pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
