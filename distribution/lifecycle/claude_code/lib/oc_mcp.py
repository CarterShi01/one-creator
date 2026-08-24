#!/usr/bin/env python3
"""A minimal Contexture OC App client, streamable-HTTP / JSON-RPC, pure stdlib.

Shared by every hand-side hook and adapter script, and never depends on e2e test
code, which has its own client. Zone-0 only reads/writes data intent and runs no
model, so it is free.

  url  = the configured OC App URL, or an env override
  call(url, tool, args, timeout) → payload, or None on any failure

fail-safe: any transport or protocol error is swallowed into None, so a hook
never errors or hangs because the OC App is unreachable.
"""
import json
import os
import urllib.request

PROTO = "2024-11-05"


def app_url():
    if os.environ.get("OC_APP_BASE_URL"):
        return os.environ["OC_APP_BASE_URL"].rstrip("/") + "/mcp"
    try:
        cfg = json.load(open(os.path.expanduser("~/.claude.json"), encoding="utf-8"))
        return cfg.get("mcpServers", {}).get("oc-app", {}).get("url", "")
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
        if "text/event-stream" not in ctype:           # plain JSON, or an empty 202
            raw = r.read().decode("utf-8", "replace").strip()
            return sid2, (json.loads(raw) if raw.startswith("{") else None)
        for bline in r:                                 # SSE: return on the first JSON-RPC message, without waiting for the stream to close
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
    """Like call(), but distinguishes the kind of failure → (payload|None, kind), where
    kind is ok, transport (unreachable, timeout, handshake failure), or tool
    (connected but a tool-level error — absent from this surface, bad arguments,
    denied). This exists because a tool absent from a thin surface was once
    misreported as the OC App being unreachable, silently forking the local squad."""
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
    """Call an OC App capability ref. Success returns the payload; any failure returns
    None, fail-safe and undifferentiated."""
    payload, _kind = call_ex(url, tool, args, timeout)
    return payload
