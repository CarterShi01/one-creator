"""Exercise the additive single-process MCP + REST OC App Host."""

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

from contexture.server import compile_application

from oc_app.bootstrap.service import build_service_host
from oc_app.http_api.routes import HUMAN_ROUTES, HANDS_CONTROL_ROUTES
from oc_app.hosts.service.main import options_from_environment


REPO = Path(__file__).resolve().parents[2]


def _port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def _get(url: str, *, token: str | None = None, host: str | None = None) -> tuple[int | None, dict]:
    request = urllib.request.Request(url, headers={
        "Accept": "application/json",
        **({"Authorization": f"Bearer {token}"} if token else {}),
        **({"Host": host} if host else {}),
    })
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return int(response.status), json.loads(response.read() or b"{}")
    except urllib.error.HTTPError as error:
        raw = error.read()
        try:
            body = json.loads(raw or b"{}")
        except json.JSONDecodeError:
            body = {"raw": raw.decode("utf-8", "replace")}
        return int(error.code), body
    except urllib.error.URLError:
        return None, {}


def _structure() -> None:
    environment = {
        "OC_APP_HOST": "127.0.0.1",
        "OC_APP_PORT": "8932",
        "OC_APP_TOKEN_VERIFIER": "oc_app.bootstrap.authentication:EnvironmentTokenVerifier",
        "OC_APP_AUTH_ISSUER": "https://issuer.test",
        "OC_APP_AUTH_RESOURCE": "https://oc.test/mcp",
        "OC_APP_TOKENS_JSON": '{"token":{"subject":"member"}}',
    }
    with patch.dict(os.environ, environment, clear=True):
        with patch(
            "oc_app.bootstrap.service.compile_application",
            wraps=compile_application,
        ) as compile_spy:
            facade = build_service_host(options_from_environment())
    assert compile_spy.call_count == 1
    assert facade.compiled.index is facade.server.index
    assert facade.compiled.index.channels is facade.http.module_routes.channels
    assert facade.compiled.index.channels is facade.http.hands_control_routes.channels
    assert len(HUMAN_ROUTES) == 142
    assert len({(route.method, route.path) for route in HUMAN_ROUTES}) == 142
    assert [(route.method, route.path) for route in HANDS_CONTROL_ROUTES] == [
        ("POST", "/v1/hands/host-links"),
        ("POST", "/v1/workspaces/observe"),
    ]


def _real_process() -> None:
    port = _port()
    base = f"http://127.0.0.1:{port}"
    with tempfile.TemporaryDirectory(prefix="oc-app-facade-") as directory:
        environment = dict(os.environ)
        environment.update({
            "PYTHONPATH": os.pathsep.join((
                str(REPO), str(REPO / "vendor/contexture"),
                environment.get("PYTHONPATH", ""),
            )),
            "OC_APP_HOST": "127.0.0.1",
            "OC_APP_PORT": str(port),
            "OC_APP_TOKEN_VERIFIER": "oc_app.bootstrap.authentication:EnvironmentTokenVerifier",
            "OC_APP_AUTH_ISSUER": "https://issuer.test",
            "OC_APP_AUTH_RESOURCE": base + "/mcp",
            "OC_APP_TOKENS_JSON": json.dumps({
                "member-token": {
                    "subject": "member",
                    "claims": {
                        "projects": ["alpha"],
                        "permissions": ["team.govern"],
                    },
                },
            }),
            "OC_PLATFORM_ROOT": directory,
            "OC_STORAGE_ROOT": directory,
        })
        process = subprocess.Popen(
            [sys.executable, "-m", "oc_app.hosts.service.main"],
            cwd=REPO,
            env=environment,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
        )
        try:
            deadline = time.monotonic() + 20
            while time.monotonic() < deadline:
                if process.poll() is not None:
                    raise AssertionError(f"unified OC App exited: {process.stderr.read()}")
                status, _ = _get(base + "/health/live")
                if status == 200:
                    break
                time.sleep(0.05)
            else:
                raise AssertionError("unified OC App did not become live")

            status, body = _get(base + "/health/live")
            assert status == 200 and body == {"ok": True, "service": "oc-app"}

            status, body = _get(base + "/v1/team/drafts")
            assert status == 401 and body["error"] == "unauthorized"

            status, _ = _get(
                base + "/v1/team/drafts", token="member-token", host="evil.test"
            )
            assert status == 421

            status, body = _get(base + "/v1/team/drafts", token="member-token")
            assert status == 200 and isinstance(body.get("drafts"), list), (status, body)

            status, body = _get(base + "/v1/workitems", token="member-token")
            assert status == 404 and body["error"] == "not_found"

            status, body = _get(base + "/v1/work-plan/card", token="member-token")
            assert status == 404 and body["error"] == "not_found"

            status, body = _get(base + "/v1/not-published", token="member-token")
            assert status == 404 and body["error"] == "not_found"

            status, body = _get(base + "/v1/agent-runs/run_1", token="member-token")
            assert status == 404 and body == {"error": "not_found"}
        finally:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
            if process.stderr is not None:
                process.stderr.close()


def check() -> None:
    _structure()
    _real_process()


def main() -> int:
    check()
    print("oc_app single facade: one compilation serves authenticated MCP + REST")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
