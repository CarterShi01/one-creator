"""Small stdlib MCP client owned by the installed Activity probe."""
from __future__ import annotations

import json
import urllib.error
import urllib.request


class McpError(RuntimeError):
    pass


class McpClient:
    PROTOCOL_VERSION = "2025-11-25"
    SESSION_HEADER = "mcp-session-id"

    def __init__(self, base_url, token=None, *, timeout=30, client_name="oc-activity"):
        self.endpoint = base_url.rstrip("/") + "/mcp"
        self.token = token
        self.timeout = timeout
        self.client_name = client_name
        self.session_id = None
        self.next_id = 1
        self.initialized = False

    def _rpc(self, method, params=None, *, notification=False):
        payload = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            payload["params"] = params
        if not notification:
            payload["id"] = self.next_id
            self.next_id += 1
        headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
        if self.token:
            headers["Authorization"] = "Bearer %s" % self.token
        if self.session_id:
            headers[self.SESSION_HEADER] = self.session_id
        request = urllib.request.Request(
            self.endpoint, data=json.dumps(payload).encode(), headers=headers, method="POST")
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                self.session_id = response.headers.get(self.SESSION_HEADER) or self.session_id
                content_type = (response.headers.get("Content-Type") or "").lower()
                raw = response.read().decode()
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            raise McpError("transport failed: %s" % method) from error
        if notification:
            return None
        value = self._decode(raw, content_type)
        if not isinstance(value, dict) or "error" in value:
            raise McpError("invalid MCP response: %s" % method)
        return value.get("result")

    @staticmethod
    def _decode(raw, content_type):
        if "text/event-stream" not in content_type:
            return json.loads(raw)
        value = None
        for line in raw.splitlines():
            if line.strip().startswith("data:"):
                value = json.loads(line.split(":", 1)[1].strip())
        return value

    def _initialize(self):
        if self.initialized:
            return
        self._rpc("initialize", {
            "protocolVersion": self.PROTOCOL_VERSION,
            "capabilities": {},
            "clientInfo": {"name": self.client_name, "version": "1"},
        })
        self._rpc("notifications/initialized", notification=True)
        self.initialized = True

    def call(self, tool, arguments=None):
        self._initialize()
        result = self._rpc("tools/call", {"name": "contexture_invoke", "arguments": {
            "ref": tool, "arguments": arguments or {},
        }}) or {}
        if result.get("isError"):
            raise McpError("tool execution failed")
        if "structuredContent" in result:
            return result["structuredContent"]
        for item in result.get("content") or ():
            if item.get("type") == "text":
                try:
                    return json.loads(item.get("text") or "{}")
                except ValueError:
                    pass
        return {}
