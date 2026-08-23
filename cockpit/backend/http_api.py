"""Private HTTP adapter for the Cockpit read model."""
from __future__ import annotations

import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .snapshot import build


class Handler(BaseHTTPRequestHandler):
    server_version = "oc-cockpit-backend/1"
    def log_message(self, *_args): return
    def _send(self, status: int, body: object):
        data = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode()
        self.send_response(status); self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store"); self.send_header("Content-Length", str(len(data)))
        self.end_headers(); self.wfile.write(data)
    def do_GET(self):
        token = os.environ.get("OC_COCKPIT_BACKEND_TOKEN", "")
        if not token or self.headers.get("Authorization") != "Bearer " + token:
            return self._send(401, {"error": "unauthorized"})
        if self.path.split("?", 1)[0] == "/health": return self._send(200, {"ok": True})
        if self.path.split("?", 1)[0] == "/v1/snapshot":
            return self._send(200, build(principal=self.headers.get("X-OC-Principal") or None))
        return self._send(404, {"error": "not_found"})


def main():
    if not os.environ.get("OC_COCKPIT_BACKEND_TOKEN"):
        raise RuntimeError("OC_COCKPIT_BACKEND_TOKEN is required")
    ThreadingHTTPServer((os.environ.get("OC_COCKPIT_BACKEND_HOST", "0.0.0.0"),
                         int(os.environ.get("OC_COCKPIT_BACKEND_PORT", "8942"))), Handler).serve_forever()


if __name__ == "__main__": main()
