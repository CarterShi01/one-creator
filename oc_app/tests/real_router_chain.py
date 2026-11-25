"""The router seat with a real resident Agent: check in, read the inbox, decide.

WARNING: run this only with a dedicated test account on the test machine, never
with someone's personal Agent account. Driving a subscription login through an
adapter, the Agent SDK or ``claude -p`` may break the vendor's terms and get the
account suspended.

Real OC MCP over HTTP with the automation and work roots; the Agent is the
signed-in Claude Code on this computer (``claude -p``), connected with a hand
credential the way a resident Agent connects. It spends a little of that
account's quota, so it is a manual check, never part of the test suite.

    PYTHONPATH=.:hosting:hosting/tests .venv/bin/python -m oc_app.tests.real_router_chain
"""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from unittest.mock import patch

from contexture import Channels, Contexture
from contexture.server import Auth, ContextureOptions, compile_application
import uvicorn

from oc_app.bootstrap.services import ApplicationServices
from oc_app.capabilities.automation import AutomationRole
from oc_app.capabilities.work import WorkRole
from oc_app.hosts.service.mcp import build_mcp_surface
from oc_app.modules.account.adapters import credentials, users
from oc_app.modules.account.adapters.credentials import AccountCredentialTokenVerifier
from oc_app.tests.account_sql_fixture import account_store, bind
from oc_app.tests.content_fixture import content_fixture

PROMPT = (
    "You are this person's router (中控) in OC, reached through the MCP server named oc. "
    "Open automation/router. Call check-in, then definition, then inbox. For every item "
    "inbox returns, call decide with outcome 'relay', its message_ref, the suggested type "
    "and a short note in Chinese. Then call check-in once more. Finally print one line: "
    "the number of items you decided."
)


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="router-real-") as directory, \
            content_fixture(directory) as content:
        root = Path(directory)
        path = root / "object.db"
        store = account_store(path)
        with bind(store):
            users.ensure_owner("alice")
            token = credentials.issue("muse", owner="alice", engine="mcp", kind="hand")["token"]
        environment = {**content.environment, "OC_RUNTIME_PROFILE": "personal",
                       "OC_ACCOUNT_SESSION_SECRET": "router-real-session-secret-0123456789"}
        with patch.dict(os.environ, environment, clear=False), bind(store):
            services = ApplicationServices(goal_db_path=path, storage_root=directory,
                                           principal="alice", founder=True)

            class Runtime(Channels):
                def __init__(self):
                    self.services = services

            compiled = compile_application(Contexture(
                name="router-real", roots=(WorkRole, AutomationRole), channels=Runtime))
            sock = socket.socket()
            sock.bind(("127.0.0.1", 0))
            base = f"http://127.0.0.1:{sock.getsockname()[1]}"
            auth = Auth(verifier=AccountCredentialTokenVerifier(store=store),
                        issuer="https://fixture.test", resource=base + "/mcp")
            surface = build_mcp_surface(compiled, ContextureOptions(
                transport="streamable-http", auth=auth, sdk_overrides={"json_response": True}))
            server = uvicorn.Server(uvicorn.Config(surface.application, log_level="critical",
                                                   lifespan="on"))
            thread = threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)
            thread.start()
            try:
                # The person names this connection the router, as the 中控 page does.
                automation = services.automation_api
                automation.set_seat(client_id="oc-hand-muse", label="Muse", agent="claude")
                sink = services.automation.message_sink("work.dispatch", None)
                with patch.dict(os.environ, {"OC_MESSAGE_RECIPIENT_REF": "principal://alice"}):
                    sink.publish(source_event_key="blocked:real:1", message_type="work.lease.blocked",
                                 summary="Task #7 的执行已阻塞：执行者报告无法继续",
                                 subject_refs=("work://task/7",), occurred_at="2026-11-24T10:00:00Z")
                before = automation.overview()
                print("before:", before["health"], before["counts"])
                config = root / "mcp.json"
                config.write_text(json.dumps({"mcpServers": {"oc": {
                    "type": "http", "url": base + "/mcp",
                    "headers": {"Authorization": f"Bearer {token}"}}}}), encoding="utf-8")
                run = subprocess.run(
                    ["claude", "-p", PROMPT, "--mcp-config", str(config), "--strict-mcp-config",
                     "--allowedTools", "mcp__oc", "--permission-mode", "default"],
                    cwd=directory, capture_output=True, text=True, timeout=600)
                print("claude said:", run.stdout.strip()[-600:], run.stderr.strip()[-300:])
                after = automation.overview()
                seat = after["seat"] or {}
                decisions = [row for row in after["recent"] if row["actor"]["kind"] == "router"]
                print("after:", after["health"], after["counts"],
                      "| check-ins:", len(seat.get("check_ins") or []),
                      "| router decisions:", [(row["outcome"], row["note"]) for row in decisions])
                return 0 if seat.get("check_ins") and decisions else 1
            finally:
                server.should_exit = True
                thread.join(10)
                sock.close()


if __name__ == "__main__":
    sys.exit(main())
