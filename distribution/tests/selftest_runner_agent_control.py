#!/usr/bin/env python3
"""Runner authorization/configuration remains an Agent-only Client journey."""

from __future__ import annotations

import json
import os
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

import yaml

from distribution.client.runner_authorization import authorize
from distribution.client.state import ClientLayout
from distribution.client.state.layout import atomic_private_write
from hands.runner.oc_runner import cli


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):  # noqa: N802
        assert self.path == "/v1/account/runner-credentials"
        assert self.headers["Authorization"] == "Bearer client-device"
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        assert body == {"label": "machine-a:codex", "projects": ["demo"]}
        result = json.dumps({**body, "token": "oc_runner_secret"}).encode()
        self.send_response(201); self.send_header("Content-Length", str(len(result)))
        self.end_headers(); self.wfile.write(result)

    def log_message(self, *_args):
        pass


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="oc-runner-agent-") as directory:
        root = Path(directory); project = root / "project"; project.mkdir()
        layout = ClientLayout.resolve(root / "client").ensure()
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start()
        try:
            base = f"http://127.0.0.1:{server.server_port}"
            atomic_private_write(layout.root / "app-base-url", (base + "\n").encode())
            atomic_private_write(layout.root / "credentials" / "client-device",
                                 b"client-device\n")
            result = authorize(runner_id="machine-a:codex", projects=["demo"], layout=layout)
            assert result["authorized"] and "token" not in result
            token = layout.root / "credentials" / "runner-token"
            assert token.read_text().strip() == "oc_runner_secret"
            assert token.stat().st_mode & 0o777 == 0o600

            config = root / "runner.yaml"
            with patch.dict(os.environ, {"OC_CLIENT_HOME": str(layout.root)}, clear=False):
                original = cli.CONFIG_PATH
                cli.CONFIG_PATH = str(config)
                actions = []
                try:
                    cli.cmd_configure([
                        "--runner-id", "machine-a:codex", "--hand-ref", "hand://dev-codex",
                        "--project", f"demo={project}",
                    ])
                    with patch.object(cli, "_service", side_effect=actions.append):
                        cli.cmd_enable([])
                        assert yaml.safe_load(config.read_text())["enabled"] is True
                        cli.cmd_disable([])
                    assert actions == ["start", "stop"]
                    configured = yaml.safe_load(config.read_text())
                    assert configured["enabled"] is False
                    assert configured["projects"]["demo"]["workdir"] == str(project)
                finally:
                    cli.CONFIG_PATH = original
        finally:
            server.shutdown(); server.server_close(); thread.join(timeout=2)
    print("Runner Agent control: private authorization, scoped config, enable/disable pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
