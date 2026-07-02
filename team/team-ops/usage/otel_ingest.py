#!/usr/bin/env python3
"""otel_ingest.py — CC(及任何发 OTLP 的手)的 skill 用量 → oc_usage(ADR 0053 层③ skill-adapter)。

轻量 OTLP/HTTP-JSON 接收器:CC 原生发 `claude_code.skill_activated` 事件(属性 `skill.name`)——
这是【专用 skill 激活事件】,最干净。本接收器 fold 它 → `oc_usage.record(name, kind=skill, hand=claude-code)`。
**不数 MCP**(leaf-mcp 走 agentgateway 收敛,层①;在这数会和网关双计——ADR 0053)。

平台中立:任何手只要发 OTLP `*.skill_activated`(或 tool_result 的 skill_name)都被 fold —— 加平台零改本器。
metadata-only:只取事件名 + skill 名,不存 args/prompt/内容。

CC 侧开关(deploy):
  CLAUDE_CODE_ENABLE_TELEMETRY=1  OTEL_LOGS_EXPORTER=otlp  OTEL_LOG_TOOL_DETAILS=1
  OTEL_EXPORTER_OTLP_PROTOCOL=http/json
  OTEL_EXPORTER_OTLP_LOGS_ENDPOINT=http://<本器host>:4318/v1/logs

用法:
  otel_ingest.py [--port 4318]      # 起接收器(daemon)
  otel_ingest.py --selftest
"""
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
_TEAM = HERE
while os.path.basename(_TEAM) != "team" and _TEAM != os.path.dirname(_TEAM):
    _TEAM = os.path.dirname(_TEAM)
sys.path.insert(0, _TEAM)   # ADR 0055:走 materialize 公共门
from materialize import api  # noqa: E402
oc_usage = api.usage

SKILL_EVENT = "claude_code.skill_activated"
TOOL_RESULT = "claude_code.tool_result"


def _attr_val(v):
    """OTLP anyValue → python 标量(取 stringValue,兜底其余)。"""
    if not isinstance(v, dict):
        return v
    for k in ("stringValue", "intValue", "boolValue", "doubleValue"):
        if k in v:
            return v[k]
    return None


def _attrs(rec):
    """logRecord.attributes([{key,value}]) → {key: 标量}。"""
    out = {}
    for a in rec.get("attributes", []) or []:
        k = a.get("key")
        if k:
            out[k] = _attr_val(a.get("value"))
    return out


def fold(otlp):
    """OTLP/JSON logs payload → [(name, kind, hand)] 的 skill 用量事件(纯函数,可测)。
    ① claude_code.skill_activated → (skill.name, skill);② tool_result 且 tool_name=Skill →
    tool_parameters.skill_name(OTEL_LOG_TOOL_DETAILS=1 才有)兜底。不数 MCP(层①网关)。"""
    events = []
    for rl in (otlp or {}).get("resourceLogs", []) or []:
        for sl in rl.get("scopeLogs", []) or []:
            for rec in sl.get("logRecords", []) or []:
                a = _attrs(rec)
                ev = rec.get("eventName") or a.get("event.name")   # 新 eventName 字段 / 旧 event.name 属性
                if ev == SKILL_EVENT:
                    n = a.get("skill.name")
                    if n:
                        events.append((n, "skill", "claude-code"))
                elif ev == TOOL_RESULT and a.get("tool_name") == "Skill":
                    tp = a.get("tool_parameters")
                    try:
                        n = (json.loads(tp) if isinstance(tp, str) else (tp or {})).get("skill_name")
                    except Exception:  # noqa: BLE001
                        n = None
                    if n:
                        events.append((n, "skill", "claude-code"))
    return events


def ingest(otlp, usage_path=None):
    """fold + 记进 oc_usage。返回记了几条。"""
    evs = fold(otlp)
    for name, kind, hand in evs:
        oc_usage.record(name, kind=kind, hand=hand, path=usage_path)
    return len(evs)


class _Handler(BaseHTTPRequestHandler):
    def _ok(self, code=200):
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(b"{}")   # OTLP 期待 200 + (partial)success

    def do_POST(self):
        try:
            n = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(n) if n else b""
            if self.path.rstrip("/").endswith("v1/logs"):
                try:
                    ingest(json.loads(body.decode("utf-8", "replace")))
                except Exception:  # noqa: BLE001
                    pass   # fail-safe:遥测接收绝不 5xx 影响发送方
            self._ok()
        except Exception:  # noqa: BLE001
            self._ok()

    def log_message(self, *a):   # 静默(别刷屏)
        pass


def serve(port=4318):
    srv = HTTPServer(("0.0.0.0", port), _Handler)
    print(f"otel_ingest 接收器 listening :{port}/v1/logs → oc_usage(skill 用量,ADR 0053 层③)")
    srv.serve_forever()


def _selftest():
    import tempfile
    ok = True

    def chk(n, c):
        nonlocal ok
        print(("✓" if c else "✗"), n)
        ok = ok and c

    # 真实 CC OTLP/JSON 形态(skill_activated + 一个 Skill-tool tool_result + 一个非 skill 事件)
    payload = {"resourceLogs": [{"scopeLogs": [{"logRecords": [
        {"eventName": "claude_code.skill_activated",
         "attributes": [{"key": "skill.name", "value": {"stringValue": "notebook-gardening"}},
                        {"key": "invocation_trigger", "value": {"stringValue": "user-slash"}}]},
        {"attributes": [{"key": "event.name", "value": {"stringValue": "claude_code.skill_activated"}},
                        {"key": "skill.name", "value": {"stringValue": "notebook-gardening"}}]},   # 旧 event.name 属性形态
        {"eventName": "claude_code.tool_result",
         "attributes": [{"key": "tool_name", "value": {"stringValue": "Skill"}},
                        {"key": "tool_parameters", "value": {"stringValue": "{\"skill_name\": \"write-adr\"}"}}]},
        {"eventName": "claude_code.tool_result",   # 普通工具,不数
         "attributes": [{"key": "tool_name", "value": {"stringValue": "Read"}}]},
    ]}]}]}
    evs = fold(payload)
    chk("fold:skill_activated(新 eventName + 旧 event.name)+ Skill-tool 都抽出,普通 Read 不数",
        sorted(evs) == sorted([("notebook-gardening", "skill", "claude-code"),
                               ("notebook-gardening", "skill", "claude-code"),
                               ("write-adr", "skill", "claude-code")]))
    chk("空/坏 payload 不抛", fold(None) == [] and fold({}) == [])
    up = os.path.join(tempfile.mkdtemp(), "u.jsonl")
    chk("ingest 记 3 条", ingest(payload, usage_path=up) == 3)
    chk("台账聚合(notebook-gardening=2 write-adr=1)",
        oc_usage.usage_counts(path=up) == {"notebook-gardening": 2, "write-adr": 1})
    # 端到端:起服务 POST 一次
    import threading, urllib.request, time
    up2 = os.path.join(tempfile.mkdtemp(), "u2.jsonl")
    _orig = oc_usage.ledger_path
    oc_usage.ledger_path = lambda ensure_dir=False, hermes_home=None: up2   # 重定向台账到临时
    srv = HTTPServer(("127.0.0.1", 0), _Handler)
    threading.Thread(target=srv.handle_request, daemon=True).start()
    time.sleep(0.1)
    port = srv.server_address[1]
    try:
        req = urllib.request.Request(f"http://127.0.0.1:{port}/v1/logs",
                                     data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"})
        r = urllib.request.urlopen(req, timeout=3)
        chk("HTTP 端到端:POST /v1/logs → 200 + 台账有计数",
            r.status == 200 and oc_usage.usage_counts(path=up2).get("notebook-gardening") == 2)
    finally:
        oc_usage.ledger_path = _orig
    print("\n" + ("== otel_ingest selftest PASS ==" if ok else "== otel_ingest selftest FAIL =="))
    return 0 if ok else 1


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(_selftest())
    port = 4318
    if "--port" in sys.argv:
        port = int(sys.argv[sys.argv.index("--port") + 1])
    serve(port)
