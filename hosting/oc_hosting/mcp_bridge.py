"""``oc-hosting mcp-bridge``: OC's MCP server for an Agent that only takes stdio MCP.

An Agent that does not accept an HTTP MCP server in ``session/new`` gets this
command instead. It reads one JSON-RPC message per line on stdin, POSTs it to
OC's ``/mcp`` with this machine's hosting credential (MCP streamable HTTP), and
writes every JSON-RPC message of the answer as one line on stdout.

Only the request/response part of streamable HTTP is carried: the session id
from ``initialize`` is sent back on every later request, a JSON or a
request-scoped event-stream answer is unpacked, and an empty ``202`` (for a
notification or a response) writes nothing. Server-initiated streams (GET) are
not opened; OC's tools do not need them.

The URL and credential come from the environment the engine set for the
Agent's MCP entry: ``OC_HOSTING_MCP_URL`` and ``OC_HOSTING_MCP_TOKEN``.
"""

from __future__ import annotations

import json
import os
import sys

from .http import HttpError, request

PROTOCOL_HEADER = "MCP-Protocol-Version"
SESSION_HEADER = "Mcp-Session-Id"


class Bridge:
    def __init__(self, url: str, token: str, *, send=request, timeout: float = 300.0) -> None:
        if not url or not token:
            raise ValueError("the bridge needs OC_HOSTING_MCP_URL and OC_HOSTING_MCP_TOKEN")
        self.url, self.token, self.send, self.timeout = url, token, send, timeout
        self.session: str | None = None
        self.protocol: str | None = None

    def _error(self, message: dict, code: int, text: str) -> list[dict]:
        if "id" not in message or "method" not in message:
            return []
        return [{"jsonrpc": "2.0", "id": message["id"], "error": {"code": code, "message": text[:300]}}]

    def forward(self, message: dict) -> list[dict]:
        headers = {"Accept": "application/json, text/event-stream",
                   "Authorization": "Bearer " + self.token}
        if self.session:
            headers[SESSION_HEADER] = self.session
        if self.protocol and message.get("method") != "initialize":
            headers[PROTOCOL_HEADER] = self.protocol
        try:
            status, response_headers, raw = self.send("POST", self.url, headers=headers,
                                                      body=message, timeout=self.timeout)
        except HttpError as error:
            if error.status == 404 and self.session:
                # OC forgot this MCP session (it restarted); the Agent re-initializes.
                self.session = None
            return self._error(message, -32001, f"OC answered {error.status or 'nothing'}: {error}")
        if message.get("method") == "initialize":
            self.session = response_headers.get("mcp-session-id") or self.session
        if status == 202 or not raw:
            return []
        kind = response_headers.get("content-type", "")
        try:
            if "text/event-stream" in kind:
                rows = [json.loads(line[5:].strip()) for line in raw.decode("utf-8").splitlines()
                        if line.startswith("data:") and line[5:].strip() not in {"", "[DONE]"}]
            else:
                value = json.loads(raw.decode("utf-8"))
                rows = value if isinstance(value, list) else [value]
        except ValueError:
            return self._error(message, -32002, "OC answered with something that is not JSON-RPC")
        rows = [row for row in rows if isinstance(row, dict)]
        if message.get("method") == "initialize":
            for row in rows:
                result = row.get("result")
                if isinstance(result, dict) and isinstance(result.get("protocolVersion"), str):
                    self.protocol = result["protocolVersion"]
        return rows

    def serve(self, stdin, stdout) -> int:
        for raw in iter(stdin.readline, b""):
            line = raw.decode("utf-8", errors="replace").strip()
            if not line:
                continue
            try:
                message = json.loads(line)
            except ValueError:
                out = [{"jsonrpc": "2.0", "id": None,
                        "error": {"code": -32700, "message": "parse error"}}]
            else:
                out = self.forward(message) if isinstance(message, dict) else []
            for row in out:
                stdout.write((json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
                             .encode("utf-8"))
                stdout.flush()
        return 0


def main(stdin=None, stdout=None) -> int:
    bridge = Bridge(os.environ.get("OC_HOSTING_MCP_URL", ""), os.environ.get("OC_HOSTING_MCP_TOKEN", ""))
    return bridge.serve(stdin or sys.stdin.buffer, stdout or sys.stdout.buffer)


__all__ = ["Bridge", "main"]
