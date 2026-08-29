#!/usr/bin/env python3
"""Repo-less stdio bridge from an Agent host to OC App's HTTP MCP endpoint.

The Agent owns stdin/stdout.  OC Client owns endpoint and credential discovery,
so a person never has to export a token after the one-time bootstrap.
"""

from __future__ import annotations

import json
import argparse
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

try:
    from .connection import ConnectionRegistry
except ImportError:  # Executed directly from a source checkout during migration.
    from connection import ConnectionRegistry


def _client_home() -> Path:
    configured = os.environ.get("OC_CLIENT_HOME")
    return (Path(configured).expanduser() if configured
            else Path.home() / ".oc" / "client").resolve()


def _connection(hand: str, surface: str = "runtime") -> tuple[str, str]:
    registry = ConnectionRegistry.resolve(_client_home())
    if surface == "architecture":
        return (
            registry.endpoint(surface) + "/architecture/mcp",
            registry.token(hand, surface=surface, allow_legacy=False),
        )
    return registry.endpoint() + "/mcp", registry.token(hand)


def _events(body: bytes, content_type: str) -> list[bytes]:
    if "text/event-stream" not in content_type.lower():
        value = body.strip()
        return [value] if value else []
    events: list[bytes] = []
    parts: list[bytes] = []
    for line in body.splitlines():
        if not line:
            if parts:
                events.append(b"\n".join(parts)); parts = []
            continue
        if line.startswith(b"data:"):
            parts.append(line[5:].lstrip())
    if parts:
        events.append(b"\n".join(parts))
    return [value for value in events if value]


def _error(identifier: object, message: str, *, code: int = -32000) -> bytes:
    return json.dumps({
        "jsonrpc": "2.0", "id": identifier,
        "error": {"code": code, "message": message},
    }, ensure_ascii=False, separators=(",", ":")).encode()


def run(hand: str = "claude-code", surface: str = "runtime") -> int:
    session_id = ""
    for raw in sys.stdin.buffer:
        raw = raw.strip()
        if not raw:
            continue
        try:
            message = json.loads(raw)
            if not isinstance(message, dict):
                raise ValueError("JSON-RPC message must be an object")
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as error:
            sys.stdout.buffer.write(_error(None, str(error), code=-32700) + b"\n")
            sys.stdout.buffer.flush()
            continue
        identifier = message.get("id")
        try:
            endpoint, token = _connection(hand, surface)
            headers = {
                "Authorization": f"Bearer {token}",
                "Accept": "application/json, text/event-stream",
                "Content-Type": "application/json",
            }
            if session_id:
                headers["Mcp-Session-Id"] = session_id
            request = urllib.request.Request(endpoint, method="POST", data=raw, headers=headers)
            with urllib.request.urlopen(request, timeout=30) as response:
                session_id = response.headers.get("Mcp-Session-Id", session_id)
                values = _events(response.read(), response.headers.get("Content-Type", ""))
        except urllib.error.HTTPError as error:
            # Remote response bodies may contain private policy detail.  Keep the
            # local protocol error bounded and never include credentials.
            values = [_error(identifier, f"OC App MCP returned HTTP {error.code}")]
        except (OSError, RuntimeError) as error:
            values = [_error(identifier, str(error))]
        for value in values:
            sys.stdout.buffer.write(value + b"\n")
        sys.stdout.buffer.flush()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="oc mcp proxy")
    parser.add_argument("--hand", default="claude-code",
                        choices=("cc", "claude-code", "codex", "hermes"))
    parser.add_argument("--surface", default="runtime",
                        choices=("runtime", "architecture"))
    args = parser.parse_args(argv)
    return run(args.hand, args.surface)


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = ["main", "run"]
