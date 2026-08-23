"""Private HTTP adapter for the Cockpit read model."""
from __future__ import annotations

import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from .snapshot import build, card_detail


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
        parsed = urlparse(self.path)
        if parsed.path == "/health": return self._send(200, {"ok": True})
        if parsed.path == "/v1/snapshot":
            return self._send(200, build(principal=self.headers.get("X-OC-Principal") or None))
        if parsed.path.startswith("/v1/board/card/"):
            card_id = parsed.path.rsplit("/", 1)[-1]
            board = (parse_qs(parsed.query).get("board") or [""])[0]
            if not card_id or not board: return self._send(400, {"error": "card_and_board_required"})
            value = card_detail(principal=self.headers.get("X-OC-Principal") or None, board=board, card_id=card_id)
            return self._send(200, value) if value is not None else self._send(404, {"error": "not_found"})
        return self._send(404, {"error": "not_found"})


def main():
    if not os.environ.get("OC_COCKPIT_BACKEND_TOKEN"):
        raise RuntimeError("OC_COCKPIT_BACKEND_TOKEN is required")
    ThreadingHTTPServer((os.environ.get("OC_COCKPIT_BACKEND_HOST", "0.0.0.0"),
                         int(os.environ.get("OC_COCKPIT_BACKEND_PORT", "8942"))), Handler).serve_forever()


if __name__ == "__main__": main()
