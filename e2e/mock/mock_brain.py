#!/usr/bin/env python3
"""mock_brain — 私域 brain-mcp 的**传输层替身**(ADR 0072 本地验证用)。

为什么需要它:开发机是 Python 3.8.5,而 `mcp` SDK 要 3.10+(实测 pip 装不上),
真 brain-mcp 在本机起不来。但**隧道对代码是透明的** —— 生产与本地的唯一差别是
`OC_BRAIN_URL` 指向哪。只要有一个说同样话的私域端点,整条链路(gw → api → web)
就能在一台机上验完。

**只 mock 传输,不 mock 业务**:
  GET  /cockpit/snapshot  → 调**真的** brain-mcp/projection/snapshot.py::build()
  GET  /cockpit/health    → ok
  GET  /admission         → 调**真的** brain-mcp/serve/admission_routes.py::public_keys()
  POST /mcp               → JSON-RPC 子集
      tools/list  → 工具名取自**真的** brain-mcp/gate/persona.py 的 COCKPIT_SURFACE
      tools/call  → 声明层写工具走**真的** brain-mcp/intent/control/appliers.py 的 applier;
                    其余工具返回带 `"mock": true` 的占位(它们要 kanban.db/hermes 运行态)
  每个请求都调**真的** brain-mcp/gate/audit.py 记审计(验证 gw 的身份透传)

所以本 mock 验的是:网关转发是否正确 · 准入是否生效 · 身份是否透传 ·
声明层写是否真落盘 · 快照形状是否合法。**不**验 kanban 运行态(那需要真 hermes)。

用法:
    python3 e2e/mock/mock_brain.py                 # 默认 :8932
    python3 e2e/mock/mock_brain.py --port 8932 --surface cockpit
    python3 e2e/mock/mock_brain.py --port 8933 --surface cockpit-bot
    python3 e2e/mock/mock_brain.py --selftest      # 不起 HTTP,只验内部装配
"""
import argparse
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))          # e2e/mock → e2e → repo

for _p in (os.path.join(REPO, "brain-mcp"),
           os.path.join(REPO, "brain-mcp", "gate"),
           os.path.join(REPO, "brain-mcp", "serve"),
           os.path.join(REPO, "brain-mcp", "projection"),
           os.path.join(REPO, "brain-mcp", "projection", "adapters"),
           os.path.join(REPO, "brain-mcp", "intent", "control")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import _repo  # noqa: E402,F401   brain-mcp 的仓外引导(2026-07-28 前叫 dumper/_bootstrap)
import admission_routes  # noqa: E402  真准入清单(ADR 0072 终态)
import audit as AUDIT  # noqa: E402    真审计
import declare_api  # noqa: E402       真声明层写工具
import persona as PERSONA  # noqa: E402  真工具面常量
import snapshot  # noqa: E402          真快照构建器

# 声明层写:走真 applier。其余:mock 占位(需 kanban.db / hermes 运行态)。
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
    _ACTIVE_SURFACE = PERSONA.BOT_SURFACE if name == "cockpit-bot" else PERSONA.COCKPIT_SURFACE


def tool_names():
    """当前选择的真实 persona surface。"""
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
        except Exception as e:  # noqa: BLE001  真闸拒绝要如实回给调用方
            return {"jsonrpc": "2.0", "id": rid,
                    "error": {"code": -32000, "message": f"{type(e).__name__}: {e}"[:400]}}
    return {"jsonrpc": "2.0", "id": rid,
            "error": {"code": -32601, "message": f"method not found: {m}"}}


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):        # 静音默认访问日志(审计走 audit.py)
        pass

    def _send(self, code, payload, ctype="application/json"):
        if ctype == "application/json":
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        elif isinstance(payload, bytes):
            raw = payload                      # 已是字节(如 /oc 的脚本正文),别再 encode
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
            # 调**真的** admission_routes.public_keys() —— 替身只替传输层,不替业务。
            try:
                return self._send(200, admission_routes.public_keys())
            except Exception as e:  # noqa: BLE001
                return self._send(503, {"error": f"admission unavailable: {type(e).__name__}"})
        if path == "/oc":
            # 复刻 bundle_routes._oc 的**烙印语义**(ADR 0072 公网路径的关键):
            # 经网关来的请求带 X-OC-Public-Base → 烙公网地址;直连则烙本次请求 URL。
            # 烙错了,手装完拿到的是自己连不上的地址 —— 这条必须能在本地验。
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
    chk("cockpit-bot tools/list 恰好 9 个终端依赖",
        set(bot_names) == set(PERSONA.BOT_SURFACE) and len(bot_names) == 9, bot_names)
    chk("cockpit-bot 不含 worker/housekeeping",
        not set(bot_names) & {"work_next", "task_claim", "task_get", "task_list", "task_cancel",
                              "record_list", "kanban_sweep", "team_commit"}, bot_names)

    r2 = _rpc({"jsonrpc": "2.0", "id": 2, "method": "tools/call",
               "params": {"name": "no_such_tool", "arguments": {}}}, {})
    chk("未知工具 → JSON-RPC error", "error" in r2, r2)

    r3 = _rpc({"jsonrpc": "2.0", "id": 3, "method": "tools/call",
               "params": {"name": "task_send", "arguments": {}}}, {})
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
