#!/usr/bin/env python3
"""Private host adapter for the Account domain's browser-admission facts.

Contexture intentionally rejects anonymous calls for the business surface. A
login endpoint is different: it is necessarily reached before a principal
exists. Keeping this tiny adapter alongside Account makes that exception
explicit without weakening every Contexture Role.
"""
from __future__ import annotations

import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from .infrastructure import users
from ..project.infrastructure import declarations as projects


def _token() -> str: return os.environ.get("OC_ACCOUNT_API_TOKEN", "").strip()


class Handler(BaseHTTPRequestHandler):
    server_version = "oc-account-api/1"

    def log_message(self, *_args): return

    def _authorised(self) -> bool:
        token = _token()
        return bool(token) and self.headers.get("Authorization", "") == "Bearer " + token

    def _send(self, status: int, body: object) -> None:
        data = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self.send_response(status); self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store"); self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)

    def _body(self) -> dict:
        length = int(self.headers.get("Content-Length", "0") or "0")
        if length > 16 * 1024: raise ValueError("body too large")
        value = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
        if not isinstance(value, dict): raise ValueError("body must be object")
        return value

    def do_GET(self) -> None:
        if not self._authorised(): return self._send(401, {"error": "unauthorized"})
        parsed = urlparse(self.path)
        if parsed.path == "/health": return self._send(200, {"ok": True})
        if parsed.path == "/v1/account/session-epoch":
            user_id = (parse_qs(parsed.query).get("user_id") or [""])[0]
            account = users.get(user_id)
            return self._send(200, {"ok": True, "epoch": int(account.get("session_epoch", 1))
                                     if account and account.get("status") == "active" else 0})
        if parsed.path == "/v1/account/projects":
            principal = self.headers.get("X-OC-Principal", "").strip()
            if not principal: return self._send(403, {"error": "principal_required"})
            return self._send(200, {"ok": True, "projects": projects.projects_for_member(principal)})
        return self._send(404, {"error": "not_found"})

    def do_POST(self) -> None:
        if not self._authorised(): return self._send(401, {"error": "unauthorized"})
        try: body = self._body()
        except Exception: return self._send(400, {"error": "invalid_body"})
        if self.path == "/v1/account/authenticate":
            account = users.authenticate(body.get("user_id", ""), body.get("password", ""))
            if account is None: return self._send(200, {"ok": False, "error": "bad_credentials"})
            users.touch_login(account["id"]); return self._send(200, {"ok": True, "account": account})
        if self.path == "/v1/account/activate":
            return self._send(200, users.activate(body.get("code", ""), body.get("password", "")))
        return self._send(404, {"error": "not_found"})


def main() -> None:
    if not _token(): raise RuntimeError("OC_ACCOUNT_API_TOKEN is required")
    ThreadingHTTPServer((os.environ.get("OC_ACCOUNT_API_HOST", "0.0.0.0"),
                         int(os.environ.get("OC_ACCOUNT_API_PORT", "8941"))), Handler).serve_forever()


if __name__ == "__main__": main()
