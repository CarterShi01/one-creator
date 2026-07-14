#!/usr/bin/env python3
"""oc_mcp.py — 生产侧极简 brain-mcp 客户端(streamable-HTTP / JSON-RPC,纯 stdlib)。

手侧 hook / adapter 脚本(oc-gate、squad-sync…)共用这一份,**不依赖 e2e**(e2e 是测试代码,
有它自己的 mcp_call)。Zone-0 只读/写数据意图,不跑模型 → 免费。

  url  = ~/.claude.json 里 mcpServers.brain-mcp.url(或 OC_BRAIN_URL 覆盖)
  call(url, tool, args, timeout) → payload(dict/解析后的 JSON) 或 None(脑不可达/工具不在面/出错)

fail-safe:任何传输/协议错都吞成 None,绝不让 hook 因脑不在而报错或卡住。
"""
import json
import os
import urllib.request

PROTO = "2024-11-05"


def brain_url():
    if os.environ.get("OC_BRAIN_URL"):
        return os.environ["OC_BRAIN_URL"]
    try:
        cfg = json.load(open(os.path.expanduser("~/.claude.json"), encoding="utf-8"))
        return cfg.get("mcpServers", {}).get("brain-mcp", {}).get("url", "")
    except Exception:
        return ""


def _post(url, payload, timeout, sid=None):
    hdr = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
    if sid:
        hdr["mcp-session-id"] = sid
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), headers=hdr, method="POST")
    r = urllib.request.urlopen(req, timeout=timeout)
    sid2 = r.headers.get("mcp-session-id")
    ctype = (r.headers.get("Content-Type") or "").lower()
    try:
        if "text/event-stream" not in ctype:           # plain JSON / 空 202
            raw = r.read().decode("utf-8", "replace").strip()
            return sid2, (json.loads(raw) if raw.startswith("{") else None)
        for bline in r:                                 # SSE:取到第一条 JSON-RPC 就返回,不等流关
            ln = bline.decode("utf-8", "replace").strip()
            if ln.startswith("data:"):
                chunk = ln[5:].strip()
                if chunk and chunk != "[DONE]":
                    try:
                        return sid2, json.loads(chunk)
                    except Exception:
                        continue
        return sid2, None
    finally:
        r.close()


def call_ex(url, tool, args, timeout=4.0):
    """同 call(),但区分失败种类 → (payload|None, kind):
    kind ∈ "ok" | "transport"(连不上/超时/握手败)| "tool"(连上了但工具级错:不在本面/参数错/denied)。
    背景:曾把 thin 面「工具不存在」误报成「脑不可达」并静默分叉本地 squad(Mode B 实测 2026-07-08)。"""
    if not url:
        return None, "transport"
    try:
        sid, init = _post(url, {"jsonrpc": "2.0", "id": 1, "method": "initialize",
                                "params": {"protocolVersion": PROTO, "capabilities": {},
                                           "clientInfo": {"name": "oc-mcp", "version": "1"}}}, timeout)
        if not init or "result" not in init:
            return None, "transport"
        try:
            _post(url, {"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}}, timeout, sid)
        except Exception:
            pass
        _, msg = _post(url, {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                             "params": {"name": tool, "arguments": args}}, timeout, sid)
        if not msg or "error" in msg:
            return None, "tool"
        if msg.get("result", {}).get("isError"):
            return None, "tool"
        text = "".join(c.get("text", "") for c in msg.get("result", {}).get("content", [])
                       if c.get("type") == "text")
        try:
            return json.loads(text), "ok"
        except Exception:
            return None, "tool"
    except Exception:
        return None, "transport"


def call(url, tool, args, timeout=4.0):
    """调 brain-mcp <tool>(args)。成功 → payload(dict);任何失败 → None(fail-safe,不分种类)。"""
    payload, _kind = call_ex(url, tool, args, timeout)
    return payload
