"""Ordinary stateless MCP client; no application imports or privileged fallback."""
from __future__ import annotations

import json
import threading
import urllib.request
from urllib.parse import urlparse


class MCPError(RuntimeError):
    pass


class MCPClient:
    def __init__(self, url: str, token: str, *, selection: str = "automation/reports", timeout=30):
        parsed = urlparse(url)
        if (parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username
            or parsed.password or parsed.query or parsed.fragment):
            raise ValueError("invalid MCP endpoint")
        if not token:
            raise ValueError("ordinary OC identity token is required")
        self.url, self.token, self.selection, self.timeout = url, token, selection, timeout
        self._request_id = 0
        self._session_id = None
        self._protocol = "2025-03-26"
        self._initialized = False
        self._lock = threading.RLock()

    def call(self, name: str, arguments: dict) -> dict:
        with self._lock:
            if not self._initialized:
                result = self._rpc("initialize", {
                    "protocolVersion": self._protocol, "capabilities": {},
                    "clientInfo": {"name": "hermes-resident-reporter", "version": "1.0"}})
                protocol = result.get("protocolVersion")
                if protocol not in {"2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25"}:
                    raise MCPError("unsupported MCP protocol version")
                self._protocol = protocol
                self._rpc("notifications/initialized", {}, notification=True)
                self._initialized = True
            return self._rpc("tools/call", {"name": name, "arguments": arguments})

    def _rpc(self, method, params, *, notification=False):
        self._request_id += 1
        body = {"jsonrpc": "2.0", "method": method, "params": params}
        if not notification:
            body["id"] = self._request_id
        headers = {
            "Content-Type": "application/json", "Accept": "application/json, text/event-stream",
            "Authorization": "Bearer " + self.token, "Contexture-Select": self.selection,
        }
        if method != "initialize":
            headers["MCP-Protocol-Version"] = self._protocol
        if self._session_id:
            headers["Mcp-Session-Id"] = self._session_id
        request = urllib.request.Request(self.url, data=json.dumps(body).encode(), headers=headers)
        # Never forward authorization through redirects or environment proxies.
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *args, **kwargs):
                return None
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
        try:
            with opener.open(request, timeout=self.timeout) as response:
                if method == "initialize":
                    self._session_id = response.headers.get("Mcp-Session-Id")
                if notification:
                    if response.status not in {200, 202, 204}:
                        raise MCPError("MCP notification rejected")
                    return {}
                raw = response.read(2_000_001)
                if len(raw) > 2_000_000:
                    raise MCPError("MCP response exceeds limit")
                if "text/event-stream" in response.headers.get("Content-Type", ""):
                    messages = [json.loads(line[5:].strip()) for line in raw.decode().splitlines()
                                if line.startswith("data:") and line[5:].strip() != "[DONE]"]
                    payload = next(row for row in messages if row.get("id") == body["id"])
                else:
                    payload = json.loads(raw)
        except Exception as error:
            # Exception URLs/HTTP bodies may contain credentials or private data.
            raise MCPError("MCP transport failed: " + type(error).__name__) from None
        if payload.get("id") != body["id"] or payload.get("error"):
            raise MCPError("MCP request rejected")
        result = payload.get("result")
        if not isinstance(result, dict) or result.get("isError"):
            raise MCPError("MCP tool rejected request")
        return result

    def invoke(self, ref: str, arguments: dict) -> dict:
        if not ref:
            raise MCPError("provider report ref has not been configured/discovered")
        return self.call("contexture_invoke", {"ref": ref, "arguments": arguments})

    @staticmethod
    def content(result: dict) -> dict:
        value = result.get("structuredContent")
        if value is None:
            texts = [row["text"] for row in result.get("content", [])
                     if row.get("type") == "text"]
            if len(texts) == 1:
                value = json.loads(texts[0])
        if not isinstance(value, dict) or value.get("ok") is False:
            raise MCPError("invalid MCP structured result")
        return value

    def report_refs(self) -> dict[str, str]:
        """Walk only the disclosed report roles; never construct operation refs.

        Agent reports live at ``automation/reports``. With the default selection
        that node is the disclosed root; with a wider one the walk enters it from
        the ``automation`` root.
        """
        root = self.content(self.call("contexture_discover", {}))
        roles = [r for r in root.get("roles", []) if r.get("name") in {"reports", "automation"}]
        if len(roles) != 1:
            raise MCPError("Report root not uniquely disclosed")
        prefix = ("reports",) if roles[0]["name"] == "automation" else ()
        queue = [(roles[0]["ref"], ())]
        expected = {
            (*prefix, "providers", "report-observation"): "capability",
            (*prefix, "definitions", "report"): "definition",
            (*prefix, "runs", "report"): "run",
        }
        found, seen = {}, set()
        while queue:
            ref, path = queue.pop(0)
            if ref in seen or len(seen) >= 16:
                raise MCPError("invalid report role graph")
            seen.add(ref)
            node = self.content(self.call("contexture_open", {"ref": ref}))
            for tool in node.get("tools", []):
                kind = expected.get((*path, tool.get("name")))
                if kind:
                    if kind in found or not tool.get("ref"):
                        raise MCPError("ambiguous report tool")
                    found[kind] = tool["ref"]
            for role in node.get("roles", []):
                child = (*path, role.get("name"))
                if any(key[:len(child)] == child for key in expected):
                    queue.append((role["ref"], child))
        if set(found) != set(expected.values()):
            raise MCPError("Report permissions/tools are unavailable")
        return found
