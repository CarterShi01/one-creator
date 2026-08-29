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

from hands.runner.oc_runner import presence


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

                before_runtime = len(Handler.beats)
                runtime_cfg = {**cfg, "driver": "codex-omnigent"}
                with patch(
                    "hands.runner.oc_runner.presence.readiness",
                    return_value=presence.Readiness(True),
                ):
                    assert presence.PresenceReporter(runtime_cfg).report_once(
                        project="demo"
                    ).ready
                assert len(Handler.beats) == before_runtime, (
                    "Omnigent Runner must not dual-write linked Activity truth"
                )

                mixed_cfg = {
                    **cfg,
                    "projects": {"demo": directory, "canary": directory},
                    "hands": {
                        "enabled": True, "session_provider": "omnigent",
                        "projects": ["canary"], "provider_host_ref": "host_core",
                    },
                }
                checked_projects: list[str | None] = []
                def mixed_readiness(_cfg, project=None):
                    checked_projects.append(project)
                    return presence.Readiness(
                        project != "canary", "runtime-down" if project == "canary" else "",
                    )
                with patch(
                    "hands.runner.oc_runner.presence.readiness", side_effect=mixed_readiness,
                ):
                    mixed = presence.PresenceReporter(mixed_cfg)
                    before_mixed = len(Handler.beats)
                    assert mixed.report_once().ready
                    assert Handler.beats[-1]["projects"] == ["demo"]
                    assert Handler.beats[-1]["driver"] == "hermes-acp"
                    assert checked_projects == ["demo"]
                    assert not mixed.report_once(project="canary").ready
                    assert len(Handler.beats) == before_mixed + 1, (
                        "canary project dual-wrote the legacy Activity row"
                    )

                with patch(
                    "hands.runner.oc_runner.presence.readiness",
                    return_value=presence.Readiness(False, "startup-blocked"),
                ):
                    try:
                        presence.PresenceReporter(cfg).start()
                    except RuntimeError as error:
                        assert "startup-blocked" in str(error)
                    else:
                        raise AssertionError("blocked initial readiness started a Worker")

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
