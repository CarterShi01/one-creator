#!/usr/bin/env python3
"""Private Hermes Provider metadata API.

Provider Home is Hermes-owned state.  OC App must not mount or interpret its
native files, so this host projects the small metadata-only view needed by OC
maintenance workers.  It deliberately exposes no prompts, memories, session
content, credentials, or filesystem paths.
"""
from __future__ import annotations

import hmac
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def _usage_file(path: str) -> dict:
    try:
        with open(path, encoding="utf-8") as stream:
            value = json.load(stream)
    except (OSError, ValueError):
        return {}
    if not isinstance(value, dict):
        return {}
    rows = {}
    for name, raw in value.items():
        if not isinstance(raw, dict):
            continue
        try:
            use_count = max(0, int(raw.get("use_count") or 0))
            view_count = max(0, int(raw.get("view_count") or 0))
        except (TypeError, ValueError):
            use_count = view_count = 0
        rows[str(name)[:128]] = {
            "use_count": use_count,
            "view_count": view_count,
            "state": str(raw.get("state") or "unknown")[:32],
            "pinned": bool(raw.get("pinned")),
        }
    return rows


def skill_usage(home: str) -> dict[str, dict]:
    """Return metadata-only native skill usage grouped by Provider profile."""
    rows = {"_base": _usage_file(os.path.join(home, "skills", ".usage.json"))}
    profiles = os.path.join(home, "profiles")
    try:
        names = sorted(os.listdir(profiles))
    except OSError:
        names = []
    for name in names:
        if not name or name.startswith(".") or "/" in name:
            continue
        rows[name[:128]] = _usage_file(
            os.path.join(profiles, name, "skills", ".usage.json")
        )
    return {profile: skills for profile, skills in rows.items() if skills}


class Handler(BaseHTTPRequestHandler):
    server_version = "oc-hermes-provider/1"

    def log_message(self, _format, *_args):
        return

    def _send(self, status: int, value: dict) -> None:
        body = json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _authorized(self) -> bool:
        expected = os.environ.get("OC_HERMES_PROVIDER_KEY", "")
        supplied = self.headers.get("Authorization", "")
        prefix = "Bearer "
        return bool(expected and supplied.startswith(prefix) and hmac.compare_digest(
            supplied[len(prefix):], expected
        ))

    def do_GET(self):  # noqa: N802 - stdlib handler contract
        if self.path == "/health":
            self._send(200, {"ok": True, "provider": "hermes"})
            return
        if not self._authorized():
            self._send(401, {"ok": False, "error": "unauthorized"})
            return
        if self.path == "/v1/usage/skills":
            home = os.environ.get("HERMES_HOME", "/home/hermes/.hermes")
            self._send(200, {"ok": True, "profiles": skill_usage(home)})
            return
        self._send(404, {"ok": False, "error": "not_found"})


def main() -> None:
    host = os.environ.get("OC_HERMES_PROVIDER_HOST", "0.0.0.0")
    port = int(os.environ.get("OC_HERMES_PROVIDER_PORT", "8651"))
    ThreadingHTTPServer((host, port), Handler).serve_forever()


if __name__ == "__main__":
    main()
