"""The only conversation hosting has with OC: the Work lease contract over MCP.

Tools are reached through Contexture's ``contexture_invoke`` with their path
refs (``work/claim/next-task`` …).  Every call uses this computer's hosting
credential, the same one hosting hands to the sessions it starts, so the
session and hosting act as one lease holder.
"""

from __future__ import annotations

import json
import threading

from .http import HttpError, request

CLAIM = "work/claim"
PROTOCOLS = {"2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25"}


class OCError(RuntimeError):
    """OC refused a call or could not be reached."""

    def __init__(self, message: str, *, reachable: bool = True) -> None:
        super().__init__(message)
        self.reachable = reachable


class McpSession:
    """One streamable-HTTP MCP session to OC's ``/mcp``."""

    def __init__(self, oc_url: str, token: str, *, timeout: float = 30.0) -> None:
        if not token:
            raise ValueError("an OC MCP credential is required")
        self.url = oc_url.rstrip("/") + "/mcp"
        self.token = token
        self.timeout = timeout
        self._id = 0
        self._session: str | None = None
        self._protocol = "2025-03-26"
        self._ready = False
        self._lock = threading.RLock()
        self._tool_refs: dict[str, tuple[str, bool]] = {}

    def _rpc(self, method: str, params: dict, *, notification: bool = False) -> dict:
        self._id += 1
        body: dict = {"jsonrpc": "2.0", "method": method, "params": params}
        if not notification:
            body["id"] = self._id
        headers = {"Accept": "application/json, text/event-stream",
                   "Authorization": "Bearer " + self.token}
        if method != "initialize":
            headers["MCP-Protocol-Version"] = self._protocol
        if self._session:
            headers["Mcp-Session-Id"] = self._session
        try:
            _, response_headers, raw = request("POST", self.url, headers=headers, body=body,
                                               timeout=self.timeout)
        except HttpError as error:
            if error.status == 404 and self._session:
                # The server forgot this MCP session; start a new one.
                self._ready, self._session = False, None
                # Contexture references belong to both the graph and the MCP
                # session that discovered them.  A server restart commonly
                # accompanies an OC upgrade, so retaining these references
                # here would make every later poll invoke the retired graph.
                self._tool_refs.clear()
                raise _Restart() from None
            if error.status in {401, 403}:
                raise OCError("OC 拒绝了这台电脑的托管凭据，请重新开启托管（或运行 oc-hosting connect）") from None
            # A gateway/server outage and throttling are connectivity failures,
            # not evidence that OC revoked this lease.  The driver must keep
            # the local session and retry; dropping it here can strand a live
            # lease until its TTL expires and lose completed work at exactly
            # the moment the center is recovering.
            semantic = (error.status is not None and error.status < 500
                        and error.status not in {408, 425, 429})
            raise OCError(f"无法连接 OC：{error}", reachable=semantic) from None
        if method == "initialize":
            self._session = response_headers.get("mcp-session-id")
        if notification:
            return {}
        if "text/event-stream" in response_headers.get("content-type", ""):
            messages = [json.loads(line[5:].strip()) for line in raw.decode("utf-8").splitlines()
                        if line.startswith("data:") and line[5:].strip() not in {"", "[DONE]"}]
            payload = next((row for row in messages if row.get("id") == body["id"]), None)
        else:
            payload = json.loads(raw.decode("utf-8")) if raw else None
        if not isinstance(payload, dict):
            raise OCError("OC 返回了无法识别的 MCP 响应")
        if payload.get("error"):
            message = (payload["error"] or {}).get("message") if isinstance(payload["error"], dict) else ""
            raise OCError(f"OC 拒绝了请求：{message or 'MCP error'}")
        result = payload.get("result")
        if not isinstance(result, dict):
            raise OCError("OC 返回了无法识别的 MCP 结果")
        return result

    def _initialize(self) -> None:
        result = self._rpc("initialize", {
            "protocolVersion": self._protocol, "capabilities": {},
            "clientInfo": {"name": "oc-hosting", "version": "1"},
        })
        protocol = result.get("protocolVersion")
        if protocol not in PROTOCOLS:
            raise OCError("OC 的 MCP 协议版本不受支持")
        self._protocol = protocol
        self._rpc("notifications/initialized", {}, notification=True)
        self._ready = True

    def call_tool(self, name: str, arguments: dict) -> dict:
        with self._lock:
            for _ in range(2):
                try:
                    if not self._ready:
                        self._initialize()
                    return self._rpc("tools/call", {"name": name, "arguments": arguments})
                except _Restart:
                    continue
            raise OCError("OC 的 MCP 会话反复失效")

    @staticmethod
    def _structured(result: dict, action: str) -> dict:
        if result.get("isError"):
            raise OCError(_text_of(result) or f"{action} 失败")
        value = result.get("structuredContent")
        if not isinstance(value, dict):
            raise OCError(f"{action} 返回了无法识别的结果")
        return value

    def _resolve_tool(self, path: str) -> tuple[str, bool]:
        """Resolve a human-stable role/tool path to this OC runtime's opaque ref.

        Contexture refs are intentionally instance- and graph-bound. Persisting or
        guessing them would make hosting fail after an OC upgrade, so every MCP
        session discovers the current graph and caches only for that session.
        """

        cached = self._tool_refs.get(path)
        if cached:
            return cached
        parts = [part for part in path.split("/") if part]
        if len(parts) < 2:
            raise OCError(f"无效的 OC 工具路径：{path}")
        discovered = self._structured(self.call_tool("contexture_discover", {}), "读取 OC 能力")
        roles = discovered.get("roles") or []
        role = next((row for row in roles if isinstance(row, dict) and row.get("name") == parts[0]), None)
        if not role or not role.get("ref"):
            raise OCError(f"这个 OC 没有 {parts[0]} 能力；请先升级 OC")
        current = role
        opened: dict = {}
        for part in parts[1:-1]:
            opened = self._structured(
                self.call_tool("contexture_open", {"ref": current["ref"]}), f"打开 OC 能力 {part}")
            current = next((row for row in opened.get("roles") or []
                            if isinstance(row, dict) and row.get("name") == part), None)
            if not current or not current.get("ref"):
                raise OCError(f"这个 OC 没有 {path}；请先升级 OC")
        opened = self._structured(
            self.call_tool("contexture_open", {"ref": current["ref"]}), f"打开 OC 工具 {path}")
        tool = next((row for row in opened.get("tools") or []
                     if isinstance(row, dict) and row.get("name") == parts[-1]), None)
        if not tool or not tool.get("ref"):
            raise OCError(f"这个 OC 没有 {path}；请先升级 OC")
        target = str(tool["ref"]), tool.get("read_only") is True
        self._tool_refs[path] = target
        return target

    def invoke(self, ref: str, arguments: dict) -> dict:
        """Call one Contexture Tool by ref and return its structured result."""

        for attempt in range(2):
            opaque, read_only = self._resolve_tool(ref)
            door = "contexture_invoke_read_only" if read_only else "contexture_invoke"
            result = self.call_tool(door, {"ref": opaque, "arguments": arguments})
            value = result.get("structuredContent")
            if value is None:
                text = next((row.get("text") for row in result.get("content") or ()
                             if isinstance(row, dict) and row.get("type") == "text"), None)
                try:
                    value = json.loads(text) if text else None
                except json.JSONDecodeError:
                    value = {"error": text}
            if result.get("isError"):
                detail = ""
                if isinstance(value, dict):
                    detail = str(value.get("error") or value.get("message")
                                 or value.get("detail") or "")
                elif text_value := _text_of(result):
                    detail = text_value
                # A managed graph can migrate while this long-running process
                # is alive.  Re-discover exactly once instead of turning one
                # retired opaque reference into a permanent polling failure.
                if attempt == 0 and "stale_reference" in detail:
                    self._tool_refs.pop(ref, None)
                    continue
                raise OCError(detail[:300] or f"{ref} 失败")
            if isinstance(value, dict) and "result" in value and len(value) == 1 \
                    and isinstance(value["result"], dict):
                value = value["result"]
            if not isinstance(value, dict):
                raise OCError(f"{ref} 返回了无法识别的结果")
            return value
        raise OCError(f"{ref} 能力引用已过期，请重试")


class _Restart(Exception):
    pass


def _text_of(result: dict) -> str:
    return " ".join(str(row.get("text") or "") for row in result.get("content") or ()
                    if isinstance(row, dict))[:300]


class LeaseClient:
    """``work/claim`` and the few ``work`` calls hosting needs, for one Agent kind."""

    def __init__(self, session: McpSession, agent: str, *, machine: str) -> None:
        self.session, self.agent, self.machine = session, agent, machine

    def _claim(self, tool: str, arguments: dict) -> dict:
        return self.session.invoke(f"{CLAIM}/{tool}", arguments)

    def register(self, *, label: str, capacity: int, version: str,
                 projects: list[str]) -> dict:
        return self._claim("register-agent", {
            "agent": self.agent, "wake": "hosted", "machine": self.machine,
            "machine_label": label, "capacity": capacity, "version": version,
            "projects": projects,
        })

    def next_task(self, slot: int) -> dict:
        return self._claim("next-task", {"agent": self.agent, "machine": self.machine,
                                         "slot": slot})

    def check(self, token: str, *, session: dict | None = None) -> dict:
        return self._claim("check-lease", {"lease": token, **({"session": session} if session else {})})

    def report(self, token: str, summary: str, *, session: dict | None = None) -> dict:
        return self._claim("report-progress", {"lease": token, "summary": summary[:480],
                                                **({"session": session} if session else {})})

    def ask_permission(self, token: str, question: str, *, tool: dict,
                       options: list[str]) -> dict:
        """Relay an Agent's permission request to the person (``ask-human``, kind permission)."""

        return self._claim("ask-human", {"lease": token, "question": question[:2000],
                                         "options": options, "kind": "permission",
                                         "tool": tool})

    def release(self, token: str, reason: str, *, blocked: bool = False) -> dict:
        return self._claim("release-task", {"lease": token, "reason": reason[:480],
                                            "blocked": blocked})

    def create_task(self, arguments: dict) -> dict:
        return self.session.invoke("work/create-task", arguments)


__all__ = ["CLAIM", "LeaseClient", "McpSession", "OCError"]
