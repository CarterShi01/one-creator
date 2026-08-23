#!/usr/bin/env python3
"""Narrow Cockpit host adapter for native Schedule operations only."""
from __future__ import annotations

import asyncio
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

from contexture.core.model.system_api import SystemAPI
from contexture.server.application import compile_parts

from oc_app.channels import OneCreatorChannels
from .controllers import ScheduleRole

_OPS = {
    "list": ("schedule/list-schedule", True), "get": ("schedule/get-schedule", True),
    "runs": ("schedule/schedule-runs", True), "output": ("schedule/schedule-run-output", True),
    "create": ("schedule/create-schedule", False), "update": ("schedule/update-schedule", False),
    "delete": ("schedule/delete-schedule", False), "pause": ("schedule/pause-schedule", False),
    "resume": ("schedule/resume-schedule", False), "run": ("schedule/run-schedule-now", False),
}


def _token() -> str: return os.environ.get("OC_SCHEDULE_API_TOKEN", "").strip()


class Handler(BaseHTTPRequestHandler):
    server_version = "oc-schedule-api/1"
    def log_message(self, *_args): return
    def _send(self, status: int, body: object) -> None:
        data = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode()
        self.send_response(status); self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store"); self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)
    def _context(self):
        if not _token() or self.headers.get("Authorization", "") != "Bearer " + _token():
            self._send(401, {"error": "unauthorized"}); return None
        principal = self.headers.get("X-OC-Principal", "").strip()
        if not principal or self.headers.get("X-OC-Founder", "") != "1":
            self._send(403, {"error": "founder_required"}); return None
        return SystemAPI(compile_parts(name="cockpit-schedule", roots=(ScheduleRole,),
                                       channels=OneCreatorChannels(principal=principal, founder=True)).disclosure)
    def _body(self) -> dict:
        length = int(self.headers.get("Content-Length", "0") or 0)
        if length > 64 * 1024: raise ValueError()
        body = json.loads(self.rfile.read(length).decode() or "{}")
        if not isinstance(body, dict): raise ValueError()
        return body
    def do_GET(self) -> None:
        if urlparse(self.path).path == "/health": return self._send(200, {"ok": True})
        return self._send(404, {"error": "not_found"})
    def do_POST(self) -> None:
        api = self._context()
        if api is None: return
        operation = urlparse(self.path).path.removeprefix("/v1/schedule/")
        target = _OPS.get(operation)
        if target is None: return self._send(404, {"error": "not_found"})
        try: body = self._body()
        except Exception: return self._send(400, {"error": "invalid_body"})
        tool, readonly = target
        try:
            value = asyncio.run(api.invoke_read_only(tool, body) if readonly else api.invoke(tool, body))
            return self._send(200, value)
        except PermissionError: return self._send(403, {"error": "founder_required"})
        except KeyError: return self._send(404, {"error": "not_found"})
        except (ValueError, TypeError): return self._send(400, {"error": "invalid_request"})
        except Exception as error: return self._send(502, {"error": "schedule_unavailable", "detail": type(error).__name__})


def main() -> None:
    if not _token(): raise RuntimeError("OC_SCHEDULE_API_TOKEN is required")
    ThreadingHTTPServer((os.environ.get("OC_SCHEDULE_API_HOST", "0.0.0.0"), int(os.environ.get("OC_SCHEDULE_API_PORT", "8943"))), Handler).serve_forever()


if __name__ == "__main__": main()
