#!/usr/bin/env python3
"""Private Cockpit adapter for the Conversation domain.

This is deliberately not a general OC App gateway.  A browser session has a
host-issued principal cookie, whereas the Contexture server requires a bearer
principal.  The adapter bridges only the five Conversation operations and
keeps their owner predicate inside the domain repository.
"""
from __future__ import annotations

import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

from .infrastructure import ConversationRepository


def _token() -> str:
    return os.environ.get("OC_CONVERSATION_API_TOKEN", "").strip()


class Handler(BaseHTTPRequestHandler):
    server_version = "oc-conversation-api/1"

    def log_message(self, *_args):
        return

    def _authorised(self) -> bool:
        return bool(_token()) and self.headers.get("Authorization", "") == "Bearer " + _token()

    def _principal(self) -> str | None:
        value = self.headers.get("X-OC-Principal", "").strip()
        return value if value and len(value) <= 128 else None

    def _send(self, status: int, body: object) -> None:
        data = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _body(self) -> dict:
        length = int(self.headers.get("Content-Length", "0") or "0")
        if length > 16 * 1024:
            raise ValueError("body too large")
        value = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
        if not isinstance(value, dict):
            raise ValueError("body must be object")
        return value

    def _context(self):
        if not self._authorised():
            self._send(401, {"error": "unauthorized"})
            return None
        principal = self._principal()
        if not principal:
            self._send(403, {"error": "principal_required"})
            return None
        return ConversationRepository(), principal

    def do_GET(self) -> None:
        context = self._context()
        if context is None:
            return
        repo, principal = context
        path = urlparse(self.path).path
        if path == "/health":
            return self._send(200, {"ok": True})
        if path == "/v1/conversations":
            return self._send(200, {"ok": True, **repo.list(principal)})
        if path.startswith("/v1/conversations/"):
            try:
                return self._send(200, {"ok": True, "session": repo.get(principal, path.rsplit("/", 1)[-1])})
            except KeyError:
                return self._send(404, {"error": "not_found"})
        return self._send(404, {"error": "not_found"})

    def do_POST(self) -> None:
        context = self._context()
        if context is None:
            return
        try:
            body = self._body()
        except Exception:
            return self._send(400, {"error": "invalid_body"})
        repo, principal = context
        path = urlparse(self.path).path
        try:
            if path == "/v1/conversations":
                return self._send(201, {"ok": True, "session": repo.create(principal, body.get("runtime", "panel"), body.get("anchor"))})
            if path.endswith("/turns") and path.startswith("/v1/conversations/"):
                session_id = path.removeprefix("/v1/conversations/").removesuffix("/turns")
                return self._send(200, {"ok": True, "session": repo.append_turn(principal, session_id, body.get("question", ""), body.get("run_id", ""), body.get("flow_id"))})
        except KeyError:
            return self._send(404, {"error": "not_found"})
        except ValueError as error:
            return self._send(400, {"error": str(error)})
        return self._send(404, {"error": "not_found"})

    def do_DELETE(self) -> None:
        context = self._context()
        if context is None:
            return
        repo, principal = context
        path = urlparse(self.path).path
        if not path.startswith("/v1/conversations/"):
            return self._send(404, {"error": "not_found"})
        try:
            repo.delete(principal, path.rsplit("/", 1)[-1])
        except KeyError:
            return self._send(404, {"error": "not_found"})
        return self._send(200, {"ok": True})


def main() -> None:
    if not _token():
        raise RuntimeError("OC_CONVERSATION_API_TOKEN is required")
    ThreadingHTTPServer((os.environ.get("OC_CONVERSATION_API_HOST", "0.0.0.0"),
                         int(os.environ.get("OC_CONVERSATION_API_PORT", "8942"))), Handler).serve_forever()


if __name__ == "__main__":
    main()
