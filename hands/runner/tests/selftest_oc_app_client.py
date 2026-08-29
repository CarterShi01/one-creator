#!/usr/bin/env python3
"""Runner's default control client uses REST routes and stable replay keys."""

from __future__ import annotations

import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path: sys.path.insert(0, str(ROOT))

from hands.runner.oc_runner.oc_app_client import OcAppClient, OcAppError


class Handler(BaseHTTPRequestHandler):
    calls = []
    def log_message(self, *_args): pass
    def _send(self):
        self.__class__.calls.append((self.command, self.path, self.headers.get("Idempotency-Key")))
        raw = json.dumps({"ok": True}).encode(); self.send_response(200)
        self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(raw)))
        self.end_headers(); self.wfile.write(raw)
    do_GET = _send
    def do_POST(self): self.rfile.read(int(self.headers.get("content-length", 0))); self._send()


def main() -> int:
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    Thread(target=server.serve_forever, daemon=True).start()
    try:
        client = OcAppClient(f"http://127.0.0.1:{server.server_port}", "token")
        client.call("activity/activity-beat", {"node_id": "r", "projects": ["demo"]})
        client.call("work-execution/next-work", {"runner_id": "r#prefect:1", "project": "demo"})
        client.call("work-execution/card-context", {"card_id": "1", "board": "demo/unit"})
        client.call("work-execution/complete-card", {"runner_id": "r", "run_id": "1",
                    "card_id": "1", "board": "demo/unit", "result": "done"})
        assert Handler.calls[0] == ("POST", "/v1/runner/heartbeat", None)
        assert Handler.calls[1] == ("POST", "/v1/runner/claims", "claim:r#prefect:1")
        assert Handler.calls[2][0] == "GET" and Handler.calls[2][1].startswith("/v1/runner/context?")
        assert Handler.calls[3][2].startswith("complete-card:r:1:demo/unit:1")
        client.call("work-execution/block-card", {
            "runner_id": "r#prefect:" + "1" * 36, "run_id": "2" * 36,
            "card_id": "123", "board": "demo/" + "long-unit-" * 20,
            "reason": "bounded replay key",
        })
        long_key = Handler.calls[4][2]
        assert long_key.startswith("block-card:sha256:") and len(long_key.encode()) <= 128
        client.call("hands/create-managed-session", {
            "runner_id": "r#prefect:1", "idempotency_key": "runtime:flow-1:card-1:execute",
            "project_ref": "project://demo", "provider_agent_ref": "agent",
            "executor_kind": "codex",
        })
        assert Handler.calls[5][2] == "runtime-create:runtime:flow-1:card-1:execute"
        client.call("work-execution/create-orchestration", {
            "runner_id": "r#prefect:1", "project_ref": "project://demo",
            "idempotency_key": "runtime-orchestration:flow-1:card-1",
        })
        assert Handler.calls[6] == (
            "POST", "/v1/runner/execution/orchestrations",
            "runtime-create:runtime-orchestration:flow-1:card-1",
        )
        client.call("work-execution/orchestration-get", {"orchestration_id": "rto_1"})
        assert Handler.calls[7][0] == "GET"
        assert Handler.calls[7][1].startswith(
            "/v1/runner/execution/orchestration?orchestration_id=rto_1"
        )
        client.call("work-execution/append-orchestration-step", {
            "runner_id": "r#prefect:1", "orchestration_id": "rto_1",
            "step_key": "developer-1",
        })
        assert Handler.calls[8][2] == "runtime-step:rto_1:developer-1"
        client.call("work-execution/close-orchestration", {
            "runner_id": "r#prefect:1", "orchestration_id": "rto_1",
            "outcome": "failed", "expected_revision": 2,
        })
        assert Handler.calls[9][2] == "runtime-close:rto_1:failed:2"
        client.call("hands/archive-managed-session", {
            "runner_id": "r#prefect:1", "binding_id": "rtb_1",
            "expected_revision": 3,
        })
        assert Handler.calls[10] == (
            "POST", "/v1/runner/hands/archive",
            "runtime-control:archive-managed-session:rtb_1:3",
        )
        client.call("hands/release-binding", {
            "runner_id": "r#prefect:1", "binding_id": "rtb_1",
            "expected_revision": 4,
        })
        assert Handler.calls[11] == (
            "POST", "/v1/runner/hands/release",
            "runtime-control:release-binding:rtb_1:4",
        )
        try: client.call("provider/unknown", {})
        except OcAppError: pass
        else: raise AssertionError("unknown control operation was forwarded")
    finally:
        server.shutdown(); server.server_close()
    print("Runner OC App REST client: mapping, auth and idempotency key gates pass")
    return 0


if __name__ == "__main__": raise SystemExit(main())
