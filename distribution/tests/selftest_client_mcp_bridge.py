#!/usr/bin/env python3
"""The Agent reaches MCP using only OC Client's private bootstrap state."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


class Handler(BaseHTTPRequestHandler):
    seen: list[dict] = []
    requests = 0
    transient_initialize_failures = 1

    def do_POST(self) -> None:  # noqa: N802
        Handler.requests += 1
        expected = {
            "/mcp": "private-hand-token",
            "/architecture/mcp": "private-architecture-token",
        }
        assert self.path in expected
        assert self.headers.get("Authorization") == "Bearer " + expected[self.path]
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if (body.get("method") == "initialize"
                and Handler.transient_initialize_failures > 0):
            Handler.transient_initialize_failures -= 1
            payload = b'{"error":"temporarily_unavailable"}'
            self.send_response(503)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return
        Handler.seen.append({"body": body, "session": self.headers.get("Mcp-Session-Id")})
        response = {"jsonrpc": "2.0", "id": body.get("id"), "result": {"ok": True}}
        payload = json.dumps(response, separators=(",", ":")).encode()
        if len(Handler.seen) == 1:
            payload = b"event: message\ndata: " + payload + b"\n\n"
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Mcp-Session-Id", "session-1")
        else:
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, _format: str, *_args: object) -> None:
        return


def main() -> int:
    Handler.seen = []
    Handler.requests = 0
    Handler.transient_initialize_failures = 1
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with tempfile.TemporaryDirectory(prefix="oc-mcp-bridge-") as directory:
            home = Path(directory)
            client = home / ".oc" / "client"
            (client / "credentials" / "hands").mkdir(parents=True)
            (client / "credentials" / "architecture").mkdir(parents=True)
            (client / "app-base-url").write_text(
                f"http://127.0.0.1:{server.server_port}\n", encoding="utf-8")
            (client / "credentials" / "hands" / "claude-code").write_text(
                "private-hand-token\n", encoding="utf-8")
            (client / "architecture-base-url").write_text(
                f"http://127.0.0.1:{server.server_port}\n", encoding="utf-8")
            (client / "credentials" / "architecture" / "claude-code").write_text(
                "private-architecture-token\n", encoding="utf-8")
            (client / "app-base-url").chmod(0o600)
            (client / "credentials" / "hands" / "claude-code").chmod(0o600)
            (client / "architecture-base-url").chmod(0o600)
            (client / "credentials" / "architecture" / "claude-code").chmod(0o600)
            messages = [
                {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
                {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
            ]
            environment = {
                **os.environ, "HOME": str(home), "PYTHONPATH": str(ROOT),
                "OC_MCP_INITIALIZE_RETRY_DELAY": "0",
            }
            environment.pop("OC_TOKEN", None)
            environment.pop("OC_APP_BASE_URL", None)
            result = subprocess.run(
                [sys.executable, "-m", "distribution.client.mcp_bridge"], cwd=ROOT,
                env=environment, input="".join(json.dumps(row) + "\n" for row in messages),
                text=True, capture_output=True, timeout=10,
            )
            assert result.returncode == 0, result.stderr
            replies = [json.loads(line) for line in result.stdout.splitlines()]
            assert [row["id"] for row in replies] == [1, 2]
            assert Handler.seen[0]["session"] is None
            assert Handler.seen[1]["session"] == "session-1"
            assert Handler.requests == 3, "initialize should retry one transient 503"
            Handler.seen = []
            Handler.transient_initialize_failures = 0
            result = subprocess.run(
                [sys.executable, "-m", "distribution.client.mcp_bridge",
                 "--surface", "architecture"], cwd=ROOT,
                env=environment, input="".join(json.dumps(row) + "\n" for row in messages),
                text=True, capture_output=True, timeout=10,
            )
            assert result.returncode == 0, result.stderr
            replies = [json.loads(line) for line in result.stdout.splitlines()]
            assert [row["id"] for row in replies] == [1, 2]
            assert Handler.seen[0]["body"]["method"] == "initialize"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
    print("OC Client MCP bridge: file credential, SSE/JSON, session continuity pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
