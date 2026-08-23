#!/usr/bin/env python3
"""oc_runner/mcp_client.py — 手侧最小 MCP over HTTP 客户端(stdlib only,ADR 0094 / brief §3)。

不引入 `mcp` 包:runner 只需要 initialize → tools/call 这一小段协议,拖一整个 SDK 换一次
握手不值得(还得给远端手多装一个依赖)。JSON-RPC 2.0 over streamable HTTP ——
`POST {base}/mcp`,会话 id 走 `mcp-session-id` 响应头,之后每次请求原样带回
(header 名取自 mcp 1.28 `MCP_SERVER_SESSION_ID_HEADER`)。

瞬断先原样重试一次再报错——执行环的人版(`/next`)那条路上记过的实测:
headless 会话偶发"工具已加载但调用不通"。
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.request


class McpError(RuntimeError):
    """协议 / 传输层错误(连接失败、非 2xx、JSON-RPC error 对象、工具执行失败)。

    业务层返回值(工具正常应答但 payload 里带 "error" 键,如 work_next 的
    scope 错误)**不算这个**——那是调用方该读的正常返回值,不是异常。
    """


class McpClient:
    # mcp 1.28.1 `mcp.types.LATEST_PROTOCOL_VERSION`——服务端按自己支持的版本协商,
    # 这里只需给一个合法值起手,不必逐字节对齐服务端实现版本。
    PROTOCOL_VERSION = "2025-11-25"
    SESSION_HEADER = "mcp-session-id"
    # Contexture intentionally exposes four fixed gateway tools, never one MCP
    # wire name per domain operation.  Runner keeps using stable logical refs;
    # translate them at this client boundary rather than recreating a Brain
    # compatibility server.  This closed set is the Runner's actual read path.
    READ_ONLY_REFS = frozenset({
        "account/get-my-account", "work-execution/card-context",
        "work-execution/check-run",
        "work-execution/pending-work",
    })

    def __init__(self, base_url, token=None, *, timeout=30, client_name="oc-runner"):
        self.base_url = base_url.rstrip("/")
        self.endpoint = base_url.rstrip("/") + "/mcp"
        self.token = token
        self.timeout = timeout
        self.client_name = client_name
        self._session_id = None
        self._initialized = False
        self._next_id = 1

    def clone(self, suffix="worker"):
        """Create an independent MCP session for another worker thread."""
        return type(self)(self.base_url, self.token, timeout=self.timeout,
                          client_name="%s-%s" % (self.client_name, suffix))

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
        """从 `data: <json>\\n\\n` 事件流里取最后一条消息(单次工具调用只关心终态那条)。"""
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
        """`tools/call` 一次;瞬断(传输失败)原样重试一次再报错。

        不重试**工具返回的业务错误**(如未知 board)——那不是瞬断,重试也不会变好,
        只会把"这张卡有问题"的信号拖延一倍延迟才报出来。
        """
        arguments = arguments or {}
        # Legacy Brain used one wire tool per operation.  OC App is a
        # Contexture application: a slash ref is its stable logical operation
        # and must go through one of the two Contexture invocation doors.
        # Non-slash names remain available for provider-native MCP calls.
        if "/" in str(tool):
            outer_tool = ("contexture_invoke_read_only" if tool in self.READ_ONLY_REFS
                          else "contexture_invoke")
            outer_arguments = {"ref": tool, "arguments": arguments}
        else:
            outer_tool, outer_arguments = tool, arguments
        last_err = None
        for attempt in (1, 2):
            try:
                self._ensure_initialized()
                result = self._rpc("tools/call", {"name": outer_tool, "arguments": outer_arguments})
                return _unwrap_tool_result(result)
            except McpError as e:
                last_err = e
                self._initialized = False
                self._session_id = None
                if attempt == 1:
                    time.sleep(2)
                    continue
                raise
        raise last_err  # pragma: no cover — 上面 raise 已覆盖全部路径


def _unwrap_tool_result(result):
    """FastMCP `tools/call` 结果形状:`{"content":[...], "structuredContent": {...}, "isError": bool}`。

    OC 的 work_* 工具都标注 `-> dict` 返回,FastMCP 据此自动生成 `structuredContent` ==
    工具原样返回的 dict——优先取它;拿不到才退回解析第一段 text content 里的 JSON
    (兼容旧版/未声明输出 schema 的工具,防止空手而归)。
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
