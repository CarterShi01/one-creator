#!/usr/bin/env python3
"""Transport-layer stand-in for the private brain-mcp, for local verification.

The tunnel is transparent to the code: production and local differ only in where
`OC_BRAIN_URL` points. Given one private endpoint that speaks the same protocol,
the whole chain (gateway to api to web) can be verified on a single machine even
where the real brain-mcp cannot start.

Only the transport is mocked; the business logic is real:
  GET  /cockpit/snapshot  calls the real snapshot builder
  GET  /cockpit/health    ok
  GET  /admission         calls the real admission public_keys()
  POST /mcp               a JSON-RPC subset
      tools/list  tool names come from the real persona COCKPIT_SURFACE
      tools/call  declaration writes go through the real appliers; every other
                  tool returns a `"mock": true` placeholder, since they need
                  live kanban and hermes state
  Every request writes a real audit record, which is how identity pass-through
  from the gateway gets verified.

So this verifies gateway forwarding, admission, identity pass-through, that
declaration writes really land on disk, and that the snapshot shape is valid.
It does not verify kanban runtime state, which needs a real hermes.

Usage:
    python3 e2e/mock/mock_brain.py                 # defaults to :8932
    python3 e2e/mock/mock_brain.py --port 8932 --surface cockpit
    python3 e2e/mock/mock_brain.py --port 8933 --surface cockpit-bot
    python3 e2e/mock/mock_brain.py --selftest      # no HTTP, assembly checks only
"""
import argparse
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))          # e2e/mock -> e2e -> repo

for _p in (os.path.join(REPO, "brain-mcp"),
           os.path.join(REPO, "brain-mcp", "gate"),
           os.path.join(REPO, "brain-mcp", "serve"),
           os.path.join(REPO, "brain-mcp", "projection"),
           os.path.join(REPO, "brain-mcp", "projection", "adapters"),
           os.path.join(REPO, "brain-mcp", "intent", "control")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import _repo  # noqa: E402,F401   brain-mcp's out-of-tree bootstrap
import admission_routes  # noqa: E402  the real admission list
import audit as AUDIT  # noqa: E402    the real audit log
import declare_api  # noqa: E402       the real declaration-write tools
import persona as PERSONA  # noqa: E402  the real surface constants
import snapshot  # noqa: E402          the real snapshot builder

# Declaration writes use the real appliers; everything else is a placeholder,
# because those tools need live kanban and hermes state.
_REAL = {
    "project_upsert": lambda a: declare_api.project_upsert(
        a.get("slug"), a.get("description"), a.get("title"),
        a.get("category"), a.get("division")),
    "team_upsert": lambda a: declare_api.team_upsert(
        a.get("scope"), a.get("name"), a.get("body")),
}

_SURFACE_NAME = "cockpit"
_ACTIVE_SURFACE = PERSONA.COCKPIT_SURFACE


def select_surface(name):
    global _SURFACE_NAME, _ACTIVE_SURFACE
    _SURFACE_NAME = name
    _ACTIVE_SURFACE = PERSONA.PANEL_SURFACE if name == "cockpit-bot" else PERSONA.COCKPIT_SURFACE


def tool_names():
    """The currently selected real persona surface."""
    return sorted(_ACTIVE_SURFACE)


def _rpc(body, headers):
    m = body.get("method")
    rid = body.get("id")
    if m == "initialize":
        return {"jsonrpc": "2.0", "id": rid,
                "result": {"protocolVersion": "2024-11-05",
                           "capabilities": {"tools": {}},
                           "serverInfo": {"name": "mock-brain", "version": "0"}}}
    if m == "tools/list":
        return {"jsonrpc": "2.0", "id": rid,
                "result": {"tools": [{"name": n, "description": f"(mock) {n}",
                                      "inputSchema": {"type": "object"}}
                                     for n in tool_names()]}}
    if m == "tools/call":
        p = body.get("params") or {}
        name, args = p.get("name"), (p.get("arguments") or {})
        if name not in _ACTIVE_SURFACE:
            return {"jsonrpc": "2.0", "id": rid,
                    "error": {"code": -32601, "message": f"unknown tool: {name}"}}
        try:
            if name in _REAL:
                out = _REAL[name](args)
            else:
                out = {"mock": True, "tool": name,
                       "note": "本工具需 kanban.db/hermes 运行态,mock 只回执"}
            return {"jsonrpc": "2.0", "id": rid,
                    "result": {"content": [{"type": "text",
                                            "text": json.dumps(out, ensure_ascii=False)}]}}
        except Exception as e:  # noqa: BLE001  a real gate's refusal is reported verbatim to the caller
            return {"jsonrpc": "2.0", "id": rid,
                    "error": {"code": -32000, "message": f"{type(e).__name__}: {e}"[:400]}}
    return {"jsonrpc": "2.0", "id": rid,
            "error": {"code": -32601, "message": f"method not found: {m}"}}


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):        # Silence the default access log; auditing goes through audit.py
        pass

    def _send(self, code, payload, ctype="application/json"):
        if ctype == "application/json":
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        elif isinstance(payload, bytes):
            raw = payload                      # Already bytes (such as the /oc script body): do not encode again
        else:
            raw = payload.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _audit(self):
        AUDIT.record(self.path, self.command,
                     headers=dict(self.headers.items()),
                     client=self.client_address[0])

    def do_GET(self):  # noqa: N802
        self._audit()
        path = self.path.split("?", 1)[0]
        if path == "/cockpit/health":
            return self._send(200, "ok\n", ctype="text/plain")
        if path == "/cockpit/snapshot":
            try:
                doc = snapshot.build(generator="mock-brain")
            except Exception as e:  # noqa: BLE001
                return self._send(503, {"error": f"snapshot build failed: {type(e).__name__}"})
            return self._send(200, doc)
        if path == "/admission":
            # The real admission_routes.public_keys(): only transport is stood in for.
            try:
                return self._send(200, admission_routes.public_keys())
            except Exception as e:  # noqa: BLE001
                return self._send(503, {"error": f"admission unavailable: {type(e).__name__}"})
        if path == "/oc":
            # Mirror bundle_routes._oc's stamping semantics, which the public path needs:
            # a request through the gateway carries X-OC-Public-Base and gets the public
        # address stamped; a direct request gets this request's URL.
            # Stamping it wrong hands the installed agent an address it cannot reach,
        # so this must be verifiable locally.
            src = os.path.join(REPO, "team", "materialize", "client", "oc")
            if not os.path.isfile(src):
                return self._send(404, {"error": "oc client not found"})
            with open(src, "rb") as f:
                body = f.read()
            pub = (self.headers.get("X-OC-Public-Base") or "").strip().rstrip("/")
            url = (pub + "/oc") if pub.startswith(("http://", "https://")) \
                else f"http://{self.headers.get('Host', '127.0.0.1')}/oc"
            body = body.replace(b"__OC_SRC_URL__", url.encode())
            return self._send(200, body, ctype="text/x-shellscript")
        return self._send(404, {"error": "not found"})

    def do_POST(self):  # noqa: N802
        self._audit()
        if self.path.split("?", 1)[0] != "/mcp":
            return self._send(404, {"error": "not found"})
        n = int(self.headers.get("Content-Length") or 0)
        try:
            body = json.loads(self.rfile.read(n) or b"{}")
        except ValueError:
            return self._send(400, {"error": "bad json"})
        return self._send(200, _rpc(body, self.headers))


def selftest():
    ok = []

    def chk(d, c, got=None):
        print(("  ✓ " if c else "  ✗ ") + d + ("" if c else f"  | got: {got!r}"))
        ok.append(bool(c))

    select_surface("cockpit")
    names = tool_names()
    chk("Founder 工具清单取自真实 COCKPIT_SURFACE", set(names) == set(PERSONA.COCKPIT_SURFACE), len(names))
    chk("Founder 面含 squad", {"squad_get", "squad_set"} <= set(names))

    r = _rpc({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}, {})
    chk("Founder tools/list 形状合法", len(r["result"]["tools"]) == len(PERSONA.COCKPIT_SURFACE), r["result"]["tools"][:1])

    select_surface("cockpit-bot")
    bot_names = tool_names()
    chk("panel tools/list == PANEL_SURFACE(ADR 0088 后含会话与中继,不再写死条数)",
        set(bot_names) == set(PERSONA.PANEL_SURFACE), bot_names)
    chk("cockpit-bot 不含 worker/housekeeping",
        not set(bot_names) & {"work_next", "kanban_claim",
                              "record_list", "kanban_sweep", "team_commit"}, bot_names)

    r2 = _rpc({"jsonrpc": "2.0", "id": 2, "method": "tools/call",
               "params": {"name": "no_such_tool", "arguments": {}}}, {})
    chk("未知工具 → JSON-RPC error", "error" in r2, r2)

    r3 = _rpc({"jsonrpc": "2.0", "id": 3, "method": "tools/call",
               "params": {"name": "kanban_card", "arguments": {}}}, {})
    chk("Bot 面非声明层工具回 mock 占位", "mock" in r3["result"]["content"][0]["text"], r3)

    r4 = _rpc({"jsonrpc": "2.0", "id": 4, "method": "tools/call",
               "params": {"name": "project_upsert",
                          "arguments": {"slug": "mock-bad", "description": "x",
                                        "category": "NOT-A-CATEGORY"}}}, {})
    chk("声明层写走真闸(非法 category 被拒)", "error" in r4, r4)

    doc = snapshot.build(generator="mock-brain")
    chk("快照构建器是真的", isinstance(doc, dict) and "sources" in doc, type(doc).__name__)

    print(f"\nmock_brain selftest: {sum(ok)} 过 · {len(ok) - sum(ok)} 败")
    return all(ok)


def main():
    ap = argparse.ArgumentParser(description="私域 brain-mcp 的传输层替身(本地验证用)")
    ap.add_argument("--port", type=int, default=int(os.environ.get("OC_MOCK_BRAIN_PORT", "8932")))
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--surface", choices=("cockpit", "cockpit-bot"), default="cockpit")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return 0 if selftest() else 1
    select_surface(a.surface)
    srv = HTTPServer((a.host, a.port), Handler)
    print(f"mock-brain[{_SURFACE_NAME}] on http://{a.host}:{a.port}  "
          f"(/cockpit/snapshot · /cockpit/health · /mcp;{len(tool_names())} 工具)")
    srv.serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
