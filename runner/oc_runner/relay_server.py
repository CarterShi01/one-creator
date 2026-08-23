#!/usr/bin/env python3
"""Private HTTP façade for Runner's interactive Gateway relay.

This is intentionally a tiny, separately deployed service.  It lets a public
Cockpit backend talk to Runner over the private network without acquiring a
Hermes Gateway credential or importing any business-domain code.
"""
from __future__ import annotations

import json
import os
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

from . import agent_relay as relay
from . import gateway_client as gateway

_RUN = r"[A-Za-z0-9_][A-Za-z0-9_.:-]{0,127}"
_PATH = re.compile(r"^/v1/agent-runs/(%s)(?:/(events|cancel|approval|clarify|message))?$" % _RUN)


def _token() -> str:
    return os.environ.get("OC_RUNNER_RELAY_TOKEN", "").strip()


def _authorised(headers) -> bool:
    required = _token()
    if not required:
        return False
    return headers.get("Authorization", "") == "Bearer " + required


def _object(body: bytes) -> dict:
    value = json.loads(body.decode("utf-8") or "{}")
    if not isinstance(value, dict): raise ValueError("body must be an object")
    return value


class Handler(BaseHTTPRequestHandler):
    server_version = "oc-runner-relay/1"

    def log_message(self, *_args):  # never echo request paths/body into container logs
        return

    def _send(self, status: int, body: object) -> None:
        payload = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers(); self.wfile.write(payload)

    def _body(self) -> dict:
        length = int(self.headers.get("Content-Length", "0") or "0")
        if length > 64 * 1024: raise ValueError("body too large")
        return _object(self.rfile.read(length))

    def do_GET(self) -> None:
        if not _authorised(self.headers): return self._send(401, {"error": "unauthorized"})
        path = urlparse(self.path).path
        if path == "/health": return self._send(200, {"ok": True})
        match = _PATH.fullmatch(path)
        if not match: return self._send(404, {"error": "not_found"})
        run_id, operation = match.groups()
        try:
            if operation == "events":
                cursor = urlparse(self.path).query.partition("cursor=")[2].split("&", 1)[0] or None
                return self._send(200, relay.observe(run_id, cursor))
            if operation is None: return self._send(200, relay.status(run_id))
            return self._send(405, {"error": "method_not_allowed"})
        except gateway.GatewayError as error:
            return self._send(502, {"error": error.code, "detail": str(error)})
        except Exception as error:  # no implementation paths escape
            return self._send(502, {"error": "gateway-runtime-unavailable", "detail": type(error).__name__})

    def do_POST(self) -> None:
        if not _authorised(self.headers): return self._send(401, {"error": "unauthorized"})
        path = urlparse(self.path).path
        try: body = self._body()
        except Exception: return self._send(400, {"error": "invalid_body"})
        try:
            if path == "/v1/agent-runs":
                message = body.get("message")
                if not isinstance(message, str): return self._send(400, {"error": "invalid_message"})
                # The panel is the authenticated audience boundary.  Preserve the
                # observed caller in provider metadata but never accept arbitrary
                # Gateway profile/provider/toolset controls from the browser.
                principal = self.headers.get("X-OC-Principal", "").strip()
                metadata = {"principal": principal} if principal else {}
                target = body.get("action_target_ref")
                # The old Brain relay compiled this server-side.  Preserve the
                # explicit target as provider metadata during the OC App
                # context-resolver cutover; never silently discard a caller's
                # requested scope.
                if isinstance(target, str) and target.strip():
                    metadata["action_target_ref"] = target.strip()[:200]
                return self._send(201, relay.start(message, session_id=body.get("session_id"), metadata=metadata))
            match = _PATH.fullmatch(path)
            if not match: return self._send(404, {"error": "not_found"})
            run_id, operation = match.groups()
            if operation == "cancel": result = relay.cancel(run_id)
            elif operation == "approval": result = relay.approve(run_id, body.get("approval_id", ""), body.get("choice", ""))
            elif operation == "clarify": result = relay.clarify(run_id, body.get("clarify_id", ""), body.get("response", ""))
            elif operation == "message": result = relay.message(run_id, body.get("message", ""), body.get("mode", "steer"))
            else: return self._send(405, {"error": "method_not_allowed"})
            return self._send(200, {"ok": True, "result": result})
        except gateway.GatewayInvalid as error:
            return self._send(400, {"error": error.code, "detail": str(error)})
        except gateway.GatewayError as error:
            return self._send(502, {"error": error.code, "detail": str(error)})
        except Exception as error:
            return self._send(502, {"error": "gateway-runtime-unavailable", "detail": type(error).__name__})


def main() -> None:
    token = _token()
    if not token: raise RuntimeError("OC_RUNNER_RELAY_TOKEN is required")
    host, port = os.environ.get("OC_RUNNER_RELAY_HOST", "0.0.0.0"), int(os.environ.get("OC_RUNNER_RELAY_PORT", "8970"))
    ThreadingHTTPServer((host, port), Handler).serve_forever()


if __name__ == "__main__": main()
