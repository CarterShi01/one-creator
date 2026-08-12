#!/usr/bin/env python3
"""A minimal hand-side MCP-over-HTTP client, stdlib only.

Not the `mcp` package: the runner needs only initialize → tools/call, and pulling
in a whole SDK for that small a slice — plus a new dependency for every remote
hand — is not worth it. JSON-RPC 2.0 over streamable HTTP: `POST {base}/mcp`, a
session id carried in a response header and echoed back on every following
request.

A transient failure is retried once before erroring, following an observed
pattern on the human-loop path: headless sessions occasionally load a tool but
fail its call.
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.request


class McpError(RuntimeError):
    """A protocol- or transport-level error (connection failure, non-2xx, a JSON-RPC
    error object, tool execution failure).

    A business-level return value — a tool answering normally with an "error" key
    in its payload — does not count: that is a normal return the caller reads, not
    an exception.
    """


class McpClient:
    # a starting protocol version; the server negotiates down to what it supports,
    # so this only needs to be legal, not exactly matched
    PROTOCOL_VERSION = "2025-11-25"
    SESSION_HEADER = "mcp-session-id"

    def __init__(self, base_url, token=None, *, timeout=30, client_name="oc-runner"):
        self.endpoint = base_url.rstrip("/") + "/mcp"
        self.token = token
        self.timeout = timeout
        self.client_name = client_name
        self._session_id = None
        self._initialized = False
        self._next_id = 1

    def _headers(self):
        h = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        if self.token:
            h["Authorization"] = f"Bearer {self.token}"
        if self._session_id:
            h[self.SESSION_HEADER] = self._session_id
        return h

    def _post(self, payload):
        body = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(self.endpoint, data=body, headers=self._headers(), method="POST")
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            sid = resp.headers.get(self.SESSION_HEADER)
            if sid:
                self._session_id = sid
            ctype = (resp.headers.get("Content-Type") or "").lower()
            raw = resp.read().decode("utf-8")
        if not raw.strip():
            return None
        if "text/event-stream" in ctype:
            return self._parse_sse(raw)
        return json.loads(raw)

    @staticmethod
    def _parse_sse(raw):
        """Take the last message from an SSE event stream; a single tool call only
        cares about the terminal one."""
        last = None
        for line in raw.splitlines():
            line = line.strip()
            if line.startswith("data:"):
                chunk = line[len("data:"):].strip()
                if chunk:
                    last = json.loads(chunk)
        return last

    def _rpc(self, method, params=None, *, notification=False):
        payload = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            payload["params"] = params
        if not notification:
            payload["id"] = self._next_id
            self._next_id += 1
        try:
            resp = self._post(payload)
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
            raise McpError(f"传输失败:{method}: {e}") from e
        if notification:
            return None
        if resp is None:
            raise McpError(f"{method} 无响应体")
        if "error" in resp:
            err = resp["error"]
            raise McpError(f"{method} JSON-RPC 错误 {err.get('code')}: {err.get('message')}")
        return resp.get("result")

    def _ensure_initialized(self):
        if self._initialized:
            return
        self._rpc("initialize", {
            "protocolVersion": self.PROTOCOL_VERSION,
            "capabilities": {},
            "clientInfo": {"name": self.client_name, "version": "1"},
        })
        self._rpc("notifications/initialized", notification=True)
        self._initialized = True

    def call(self, tool, arguments=None):
        """Call `tools/call` once, retrying a transient (transport-level) failure once
        before erroring.

        A business-level error the tool returns is never retried: it is not
        transient, retrying will not fix it, and it only delays reporting the real
        problem.
        """
        arguments = arguments or {}
        last_err = None
        for attempt in (1, 2):
            try:
                self._ensure_initialized()
                result = self._rpc("tools/call", {"name": tool, "arguments": arguments})
                return _unwrap_tool_result(result)
            except McpError as e:
                last_err = e
                self._initialized = False
                self._session_id = None
                if attempt == 1:
                    time.sleep(2)
                    continue
                raise
        raise last_err  # pragma: no cover  every path above already raises


def _unwrap_tool_result(result):
    """The shape of a FastMCP `tools/call` result.

    OC's work_* tools all declare a dict return, from which FastMCP auto-generates
    `structuredContent` identical to the tool's own returned dict, and that is
    preferred; only when it is absent does this fall back to parsing JSON out of
    the first text content block, for tools without a declared output schema.
    """
    if result is None:
        return {}
    if result.get("isError"):
        content = result.get("content") or []
        text = content[0].get("text") if content else "unknown tool error"
        raise McpError(f"工具执行失败:{text}")
    if "structuredContent" in result:
        return result["structuredContent"]
    for item in result.get("content") or []:
        if item.get("type") == "text":
            try:
                return json.loads(item["text"])
            except (json.JSONDecodeError, KeyError):
                continue
    return {}
