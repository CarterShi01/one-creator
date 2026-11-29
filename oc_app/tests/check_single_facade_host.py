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
from oc_app.http_api.routes import HUMAN_ROUTES
from oc_app.hosts.service.main import options_from_environment
from oc_app.tests.content_fixture import content_fixture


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
        with urllib.request.urlopen(request, timeout=float(os.environ.get("OC_TEST_REQUEST_TIMEOUT", "5"))) as response:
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
    with tempfile.TemporaryDirectory(prefix="oc-facade-cold-", dir="/tmp") as directory:
        environment["OC_STORAGE_ROOT"] = directory
        environment.update(OC_OPENVIKING_URL="http://127.0.0.1:1",
                           OC_OPENVIKING_API_KEY="cold-fixture-no-server",
                           OC_OPENVIKING_ROOT_URI="viking://resources/oc-content",
                           OC_OPENVIKING_COORDINATION_DIR=directory + "/coordination")
        with patch.dict(os.environ, environment, clear=True):
            with patch(
                "oc_app.bootstrap.service.compile_application",
                wraps=compile_application,
            ) as compile_spy:
                from oc_app.bootstrap.graph_managed import ManagedGraphSettings, managed_service_options
                facade = build_service_host(options_from_environment(), **managed_service_options(
                    ManagedGraphSettings("managed", Path(directory) / "graph")))
    assert compile_spy.call_count == 1
    assert facade.compiled.index.channels.services is facade.http.module_routes.channels
    human_routes = {(route.method, route.path) for route in HUMAN_ROUTES}
    # The user-facing Automation hub adds its explicit /v1/automation routes plus
    # /v1/attention. Retired execution-plane Hands and Runtime Center routes
    # remain absent; Automation is now a product resource, not that old plane.
    # The Agent module adds six /v1/agent/* paths; the /v1/reconciliation/*
    # paths stay as their aliases until clients move over.
    assert len(HUMAN_ROUTES) == 108
    assert len(human_routes) == 108
    assert not any(path.startswith(("/v1/hands/", "/v1/runtime-"))
                   for _, path in human_routes)
    assert {(method, path) for method, path in human_routes
            if path.startswith("/v1/automation/")} == {
        ("GET", "/v1/automation/overview"),
        ("GET", "/v1/automation/messages"),
        ("GET", "/v1/automation/message"),
        ("POST", "/v1/automation/seen"),
        ("POST", "/v1/automation/seat"),
        ("POST", "/v1/automation/seat/state"),
        ("POST", "/v1/automation/seat/remove"),
        ("GET", "/v1/automation/definition"),
        ("GET", "/v1/automation/definitions"),
        ("POST", "/v1/automation/definition"),
        ("POST", "/v1/automation/definition/restore"),
        ("POST", "/v1/automation/work/confirm"),
        ("GET", "/v1/automation/task-origin"),
        ("POST", "/v1/automation/seat/intent"),
        ("GET", "/v1/automation/schedules"),
        ("GET", "/v1/automation/schedule"),
        ("POST", "/v1/automation/schedule"),
        ("POST", "/v1/automation/schedule/state"),
        ("POST", "/v1/automation/schedule/remove"),
        ("POST", "/v1/automation/schedule/run-now"),
        ("POST", "/v1/automation/schedule/answer"),
    }
    assert ("GET", "/v1/attention") in human_routes
    assert not any(path.startswith("/v1/notebook") for _, path in human_routes)
    assert {("GET", "/v1/system/address"), ("POST", "/v1/system/address")} <= human_routes
    assert {("GET", "/v1/system/update"), ("POST", "/v1/system/update")} <= human_routes
    assert not any(path.startswith("/v1/team/draft-graph/") for _, path in human_routes)
    assert ("POST", "/v1/work/tasks/upgrade-profiles") in human_routes
    assert ("GET", "/v1/plan") in human_routes
    assert {
        ("GET", "/v1/work/lease"),
        ("GET", "/v1/work/dispatch"),
        ("POST", "/v1/work/session/control"),
    } <= human_routes
    assert not any(path.startswith(("/v1/project-workspace", "/v1/workspaces"))
                   for _, path in human_routes)
    assert ("POST", "/v1/reconciliation/request") in human_routes
    assert ("POST", "/v1/agent/sessions") in human_routes
    aliases = {route.path: route.alias_of for route in HUMAN_ROUTES if route.alias_of}
    assert set(aliases) == {path for _, path in human_routes if path.startswith("/v1/reconciliation/")}
    assert all(target.startswith("/v1/agent/") and any(path == target for _, path in human_routes)
               for target in aliases.values())
    assert not any(path.startswith("/v1/reconciliation/binding") for _, path in human_routes)


def _real_process() -> None:
    port = _port()
    base = f"http://127.0.0.1:{port}"
    with tempfile.TemporaryDirectory(prefix="oc-app-facade-") as directory, content_fixture(directory) as content:
        from oc_app.bootstrap.storage import storage_runtime
        from storage.api import StorageCatalog
        from oc_app.tests.account_sql_fixture import account_store
        store = account_store(StorageCatalog(storage_root=directory).location('oc.object-db').path)
        from oc_app.bootstrap.storage import configure_storage, activate_sql_storage
        catalog, runtime = configure_storage(storage_root=directory)
        activate_sql_storage(catalog=catalog, runtime=runtime, mode='fresh', source_digest='facade-http-fixture')
        from oc_app.bootstrap.owner_import import initialize_empty
        initialize_empty(dataset='team', factory=runtime.relational)
        writer = store.factory.connect()
        writer.close()  # explicitly exercise startup without a keeper
        environment = dict(os.environ)
        environment.update(content.environment)
        environment.update({
            "PYTHONPATH": os.pathsep.join((
                str(REPO),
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
            # The fixture intentionally uses a synthetic token principal and
            # exercises routing/transport compatibility rather than live AuthZ.
            "OC_AUTHORIZATION_ENFORCED": "0",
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
            # Explicit WSL harness budget, not a relaxed readiness assertion.
            deadline = time.monotonic() + float(os.environ.get("OC_TEST_STARTUP_TIMEOUT", "60"))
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
    _structure()
    _real_process()


def main() -> int:
    check()
    print("oc_app single facade: one compilation serves authenticated MCP + REST")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
