"""Panel login and page queries use one OC App base and Account-owned session."""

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


REPO = Path(__file__).resolve().parents[2]
PANEL = REPO / "cockpit" / "panel"
SECRET = "panel-account-session-test-secret-more-than-32-bytes"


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
) -> tuple[int | None, dict, str | None]:
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(url, method=method, data=data, headers={
        "Accept": "application/json",
        **({"Content-Type": "application/json"} if data is not None else {}),
        **({"Cookie": cookie} if cookie else {}),
    })
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return (
                int(response.status),
                json.loads(response.read() or b"{}"),
                response.headers.get("Set-Cookie"),
            )
    except urllib.error.HTTPError as error:
        return int(error.code), json.loads(error.read() or b"{}"), error.headers.get("Set-Cookie")
    except urllib.error.URLError:
        return None, {}, None


def _wait(process: subprocess.Popen, url: str, name: str) -> None:
    deadline = time.monotonic() + float(os.environ.get('OC_TEST_STARTUP_TIMEOUT', '20'))
    while time.monotonic() < deadline:
        if process.poll() is not None:
            stderr = process.stderr.read() if process.stderr is not None else ""
            raise AssertionError(f"{name} exited: {stderr}")
        status, _, _ = _request(url)
        if status == 200:
            return
        time.sleep(0.05)
    raise AssertionError(f"{name} did not become live")


def check() -> None:
    app_port, panel_port = _port(), _port()
    app_base = f"http://127.0.0.1:{app_port}"
    panel_base = f"http://127.0.0.1:{panel_port}"
    with tempfile.TemporaryDirectory(prefix="oc-panel-facade-") as directory:
        from oc_app.bootstrap.storage import activate_sql_storage, configure_storage
        from storage.api import StorageCatalog
        from oc_app.tests.account_sql_fixture import account_store, bind
        store = account_store(StorageCatalog(storage_root=directory).location('oc.object-db').path)
        catalog, runtime = configure_storage(storage_root=directory)
        activate_sql_storage(
            catalog=catalog, runtime=runtime, mode="fresh",
            source_digest="panel-facade-test",
        )
        writer = store.factory.connect()
        with bind(store):
            users.ensure_owner("owner-c", plain="correct horse battery staple")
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

        common = dict(os.environ)
        common.update({
            "OC_PLATFORM_ROOT": directory,
            "OC_STORAGE_ROOT": directory,
            "OC_ACCOUNT_SESSION_SECRET": SECRET,
            "OC_ACCOUNT_SESSION_TTL_SECONDS": "3600",
            "OC_CONTENT_PROVIDER": "openviking",
            "OC_OPENVIKING_URL": "http://127.0.0.1:1",
            "OC_OPENVIKING_API_KEY": "cold-fixture-no-server",
            "OC_OPENVIKING_ROOT_URI": "viking://resources/oc-content",
            "OC_OPENVIKING_COORDINATION_DIR": str(Path(directory) / "openviking-coordination"),
            "OC_DESK_OWNER": "founder",
        })
        app_env = dict(common)
        app_env.update({
            "PYTHONPATH": os.pathsep.join((
                str(REPO),
                app_env.get("PYTHONPATH", ""),
            )),
            "OC_APP_HOST": "127.0.0.1",
            "OC_APP_PORT": str(app_port),
            "OC_APP_AUTH_ISSUER": "https://issuer.test",
            "OC_APP_AUTH_RESOURCE": app_base + "/mcp",
        })
        app_env.pop("OC_APP_TOKEN_VERIFIER", None)
        panel_env = dict(common)
        panel_env.update({
            "OC_APP_BASE_URL": app_base,
            "OC_PANEL_HOST": "127.0.0.1",
            "OC_PANEL_PORT": str(panel_port),
            "OC_COOKIE_SECURE": "0",
            "OC_LOGIN_USER": "",
            "OC_LOGIN_PASSWORD": "",
            "OC_PARTNER_USERS": "[]",
            "OC_ACCESS_TOKENS": "",
        })

        app_process = subprocess.Popen(
            [sys.executable, "-m", "oc_app.hosts.service.main"], cwd=REPO, env=app_env,
            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True,
        )
        panel_process = None
        try:
            _wait(app_process, app_base + "/health/live", "OC App")
            panel_process = subprocess.Popen(
                ["node", "dist/panel/src/server.js"], cwd=PANEL, env=panel_env,
                stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True,
            )
            _wait(panel_process, panel_base + "/api/health", "Panel")

            status, body, _ = _request(panel_base + "/api/me")
            assert status == 200 and body["login_required"] is True and body["authed"] is False

            status, body, set_cookie = _request(
                panel_base + "/api/login", method="POST",
                body={"user": "owner-c", "password": "correct horse battery staple"},
            )
            assert status == 200, (status, body)
            principal = body["principal"]
            assert principal["kind"] == "founder" and principal["id"] == "owner-c"
            assert "runtime.workbench" in principal["permissions"]
            assert type(principal["permission_revision"]) is int \
                and principal["permission_revision"] >= 1
            assert set_cookie and "oc_session=oc1." in set_cookie and "HttpOnly" in set_cookie
            cookie = set_cookie.split(";", 1)[0]

            status, body, _ = _request(panel_base + "/api/me", cookie=cookie)
            assert status == 200 and body["authed"] is True and body["user"] == "owner-c"

            status, body, _ = _request(panel_base + "/api/overview", cookie=cookie)
            assert status == 200 and isinstance(body.get("assembled_at"), str), (status, body)
            assert isinstance(body.get("sources"), dict)
            status, body, _ = _request(panel_base + "/api/cockpit", cookie=cookie)
            assert status == 404, (status, body)

            with bind(store):
                users.revoke_sessions("owner-c")
            status, body, _ = _request(panel_base + "/api/me", cookie=cookie)
            assert status == 200 and body["authed"] is False
            # Logout still clears the browser cookie after server-side
            # revocation has already taken effect.
            status, body, cleared = _request(
                panel_base + "/api/logout", method="POST", cookie=cookie,
            )
            assert status == 200 and body["ok"] is True
            assert cleared and "Max-Age=0" in cleared
            status, body, _ = _request(panel_base + "/api/me", cookie=cookie)
            assert status == 200 and body["authed"] is False
        finally:
            writer.close()
            if panel_process is not None:
                panel_process.terminate()
                try:
                    panel_process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    panel_process.kill()
                if panel_process.stderr is not None:
                    panel_process.stderr.close()
            app_process.terminate()
            try:
                app_process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                app_process.kill()
            if app_process.stderr is not None:
                app_process.stderr.close()


def main() -> int:
    check()
    print("Panel single facade: Account login/cookie/page-query/triage/revoke pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
