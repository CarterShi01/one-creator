#!/usr/bin/env python3
"""mcp_call.py — minimal brain-mcp HTTP (Streamable-HTTP / JSON-RPC) client.

The e2e harness uses this to ACT and ASSERT over the SAME wire a real Claude Code
hand uses (brain-mcp at :8930 thin / :8932 orchestrator) — no in-process import of
vendor hermes_cli (vendor/ is container-only on the host). Zone-0 data ops only;
this never invokes a model, so calling it is FREE.

Usage:
    mcp_call.py <endpoint> <tool> '<json-args>'
    mcp_call.py http://100.80.85.62:8932/mcp recall_board '{"view":"boards"}'
    mcp_call.py http://100.80.85.62:8932/mcp recall_board '{"view":"list","project":"oc-e2e-demo"}'
    mcp_call.py --list <endpoint>          # list available tools

Exit code 0 on success; prints the tool result as JSON to stdout. Non-zero +
diagnostic to stderr on transport/protocol error. Tool-level errors (isError)
print the error payload and exit 4 so the harness can assert on them.
"""
import json
import sys
import urllib.request
import urllib.error

PROTO = "2024-11-05"


def _post(endpoint, payload, session=None):
    """POST one JSON-RPC message; return (session_id, first_jsonrpc_message_or_None).

    brain-mcp is a Streamable-HTTP MCP server: it answers a tools/call with an SSE stream that
    carries the JSON-RPC result as a `data:` line — and may then KEEP THE STREAM OPEN for
    server→client notifications (more so while a bridge is emitting card events). So we must NOT
    `resp.read()` to EOF (that blocks until the server closes — which it may not). Instead read the
    SSE line-by-line and return as soon as the response JSON arrives, then close the connection.
    """
    body = json.dumps(payload).encode()
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
    }
    if session:
        headers["mcp-session-id"] = session
    req = urllib.request.Request(endpoint, data=body, headers=headers, method="POST")
    resp = urllib.request.urlopen(req, timeout=30)
    sid = resp.headers.get("mcp-session-id")
    ctype = (resp.headers.get("Content-Type") or "").lower()
    try:
        if "text/event-stream" not in ctype:
            # Plain JSON (or empty 202 for notifications) — small, safe to read fully.
            return sid, _parse_sse(resp.read().decode("utf-8", "replace"))
        # SSE: return on the first JSON-RPC message, don't wait for the stream to close.
        for bline in resp:
            line = bline.decode("utf-8", "replace").strip()
            if not line.startswith("data:"):
                continue
            chunk = line[len("data:"):].strip()
            if chunk and chunk != "[DONE]":
                try:
                    return sid, json.loads(chunk)
                except Exception:
                    continue
        return sid, None
    finally:
        resp.close()


def _parse_sse(raw):
    """Return the first JSON object carried in an SSE `data:` line (or plain JSON)."""
    raw = raw.strip()
    if not raw:
        return None
    if raw.startswith("{"):
        return json.loads(raw)
    for line in raw.splitlines():
        line = line.strip()
        if line.startswith("data:"):
            chunk = line[len("data:"):].strip()
            if chunk and chunk != "[DONE]":
                return json.loads(chunk)
    return None


def _handshake(endpoint):
    sid, init = _post(endpoint, {
        "jsonrpc": "2.0", "id": 1, "method": "initialize",
        "params": {"protocolVersion": PROTO, "capabilities": {},
                   "clientInfo": {"name": "oc-e2e", "version": "1"}},
    })
    if not init or "result" not in init:
        raise RuntimeError(f"initialize failed: {init}")
    # notifications/initialized (best-effort; some servers don't require it)
    try:
        _post(endpoint, {"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}}, session=sid)
    except Exception:
        pass
    return sid


def list_tools(endpoint):
    sid = _handshake(endpoint)
    _, msg = _post(endpoint, {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}, session=sid)
    tools = (msg or {}).get("result", {}).get("tools", [])
    return [t["name"] for t in tools]


def call(endpoint, tool, args):
    sid = _handshake(endpoint)
    _, msg = _post(endpoint, {
        "jsonrpc": "2.0", "id": 3, "method": "tools/call",
        "params": {"name": tool, "arguments": args},
    }, session=sid)
    if not msg:
        raise RuntimeError(f"empty response for {tool}")
    if "error" in msg:
        raise RuntimeError(f"jsonrpc error: {json.dumps(msg['error'])}")
    result = msg.get("result", {})
    is_error = result.get("isError", False)
    content = result.get("content", [])
    # MCP tool results carry text content; brain-mcp returns JSON text.
    text = ""
    for c in content:
        if c.get("type") == "text":
            text += c.get("text", "")
    payload = text
    try:
        payload = json.loads(text)
    except Exception:
        pass
    return is_error, payload


def main(argv):
    if len(argv) >= 2 and argv[0] == "--list":
        for name in list_tools(argv[1]):
            print(name)
        return 0
    if len(argv) < 2:
        print(__doc__, file=sys.stderr)
        return 64
    endpoint, tool = argv[0], argv[1]
    args = json.loads(argv[2]) if len(argv) > 2 and argv[2].strip() else {}
    try:
        is_error, payload = call(endpoint, tool, args)
    except urllib.error.URLError as e:
        print(f"TRANSPORT_ERROR: {e}", file=sys.stderr)
        return 3
    except Exception as e:
        print(f"PROTOCOL_ERROR: {e}", file=sys.stderr)
        return 2
    out = payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False, indent=2)
    print(out)
    if is_error:
        print("TOOL_ERROR (isError=true)", file=sys.stderr)
        return 4
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
