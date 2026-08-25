#!/usr/bin/env python3
"""Runner presence is outbound, credential-bound, and fail-closed before claim."""
from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import tempfile
from threading import Thread
from unittest.mock import patch

from runner.oc_runner import presence


class Handler(BaseHTTPRequestHandler):
    beats: list[dict] = []
    healthy = True

    def log_message(self, *_args):
        pass

    def _send(self, value: dict) -> None:
        raw = json.dumps(value).encode()
        self.send_response(200)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if self.path == "/health":
            return self._send({"ok": self.healthy,
                               "status": "healthy" if self.healthy else "unhealthy"})
        self.send_error(404)

    def do_POST(self):
        raw = self.rfile.read(int(self.headers.get("content-length", 0)))
        if self.path != "/v1/runner/heartbeat":
            return self.send_error(404)
        self.__class__.beats.append(json.loads(raw or b"{}"))
        self._send({"ok": True})


def main() -> int:
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    Thread(target=server.serve_forever, daemon=True).start()
    try:
        with tempfile.TemporaryDirectory(prefix="oc-runner-presence-") as directory:
            cfg = {
                "runner_id": "runner-a", "hand_ref": "hand://runner-a",
                "driver": "hermes-acp", "projects": {"demo": directory},
                "workspace": {"isolation": "shared", "allow_shared": True},
                "gateway": {"url": f"http://127.0.0.1:{server.server_port}"},
                "drivers": {"hermes-acp": {"enabled": True, "transport": "acp",
                    "gateway": {"url": f"http://127.0.0.1:{server.server_port}"}}},
                "presence": {"heartbeat_seconds": 30, "capacity": 1},
            }
            env = {"OC_APP_BASE_URL": f"http://127.0.0.1:{server.server_port}",
                   "OC_TOKEN": "runner-token"}
            with patch.dict(os.environ, env, clear=False):
                presence.validate_identity(cfg)
                assert presence.readiness(cfg, "demo").ready
                reporter = presence.PresenceReporter(cfg)
                assert reporter.report_once(project="demo").ready
                reporter.change_active(1)
                assert Handler.beats[-1]["node_id"] == "runner-a"
                assert Handler.beats[-1]["kind"] == "runner"
                assert Handler.beats[-1]["projects"] == ["demo"]
                assert Handler.beats[-1]["active"] == 1

                Handler.healthy = False
                blocked = reporter.report_once(project="demo")
                assert not blocked.ready and Handler.beats[-1]["health"] == "blocked"
                Handler.healthy = True

                broken = {**cfg, "projects": {"demo": str(Path(directory) / "missing")}}
                assert not presence.readiness(broken, "demo").ready
                try:
                    presence.validate_identity({**cfg, "hand_ref": ""})
                except ValueError:
                    pass
                else:
                    raise AssertionError("missing hand_ref was accepted")
    finally:
        server.shutdown()
        server.server_close()
    print("Runner presence: heartbeat, capacity and pre-claim readiness gates pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
