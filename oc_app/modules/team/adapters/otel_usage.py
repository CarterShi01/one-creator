#!/usr/bin/env python3
"""OTLP-to-Team-usage protocol adapter.

A lightweight OTLP/HTTP-JSON receiver. CC natively emits
`claude_code.skill_activated` events, the cleanest dedicated skill-activation
signal, and this folds them into `oc_usage.record(name, kind=skill,
hand=claude-code)`. MCP is not counted here — leaf-mcp is already aggregated by
the gateway, and counting it here would double-count.

Platform neutral: any hand emitting OTLP `*.skill_activated` (or a tool_result's
skill_name) is folded, so adding a platform changes nothing here. Metadata only:
just the event name and skill name, never arguments or content.

CC-side switches:
  CLAUDE_CODE_ENABLE_TELEMETRY=1  OTEL_LOGS_EXPORTER=otlp  OTEL_LOG_TOOL_DETAILS=1
  OTEL_EXPORTER_OTLP_PROTOCOL=http/json
  OTEL_EXPORTER_OTLP_LOGS_ENDPOINT=http://<this host>:4318/v1/logs

Usage:
  otel_ingest.py [--port 4318]      # start the receiver
  otel_ingest.py --selftest
"""
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
from . import usage as oc_usage

SKILL_EVENT = "claude_code.skill_activated"
TOOL_RESULT = "claude_code.tool_result"


def _attr_val(v):
    """OTLP anyValue → a Python scalar, preferring stringValue."""
    if not isinstance(v, dict):
        return v
    for k in ("stringValue", "intValue", "boolValue", "doubleValue"):
        if k in v:
            return v[k]
    return None


def _attrs(rec):
    """logRecord.attributes([{key,value}]) → {key: scalar}."""
    out = {}
    for a in rec.get("attributes", []) or []:
        k = a.get("key")
        if k:
            out[k] = _attr_val(a.get("value"))
    return out


def fold(otlp):
    """An OTLP/JSON logs payload → skill usage events as [(name, kind, hand)], a pure
    testable function. `claude_code.skill_activated` is the primary source, with a
    Skill-tool tool_result as a fallback. MCP is not counted here."""
    events = []
    for rl in (otlp or {}).get("resourceLogs", []) or []:
        for sl in rl.get("scopeLogs", []) or []:
            for rec in sl.get("logRecords", []) or []:
                a = _attrs(rec)
                ev = rec.get("eventName") or a.get("event.name")   # the current field, or the older attribute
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


def ingest(otlp, *, store, source=None):
    """No producer event IDs in this protocol: each accepted push is distinct.

    Failed pushes are visible gaps; a client retry may duplicate a successful
    push. Neither content hashes nor trace IDs are legitimate invocation IDs.
    """
    if not source:
        raise ValueError('stable OTEL receiver instance source not configured')
    evs = fold(otlp)
    recorded = 0
    for name, kind, hand in evs:
        recorded += store.record(name, kind=kind, hand=hand, source=source)
    return recorded


class _Handler(BaseHTTPRequestHandler):
    def _ok(self, code=200, rejected=0):
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps({'partialSuccess': {'rejectedLogRecords': rejected,
            'errorMessage': 'usage persistence gap; no durable push buffer'}} if rejected else {}).encode())

    def do_POST(self):
        rejected = 0
        try:
            n = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(n) if n else b""
            if self.path.rstrip("/").endswith("v1/logs"):
                try:
                    payload = json.loads(body.decode("utf-8", "replace"))
                    rejected = len(fold(payload)) - ingest(payload, store=self.server.usage_store,
                                                          source=self.server.usage_source)
                except Exception:  # noqa: BLE001
                    self.server.usage_store.warning()
                    rejected = 1
            self._ok(rejected=rejected)
        except Exception:  # noqa: BLE001
            self.server.usage_store.warning()
            self._ok(rejected=1)

    def log_message(self, *a):   # silent, to avoid flooding the log
        pass


def serve(port=4318, *, store, source=None):
    if not source:
        raise ValueError('stable OTEL receiver instance source not configured')
    srv = HTTPServer(("0.0.0.0", port), _Handler)
    srv.usage_store, srv.usage_source = store, source
    print(f"otel_ingest 接收器 listening :{port}/v1/logs → oc_usage(skill 用量,ADR 0053 层③)")
    try:
        srv.serve_forever()
    finally:
        srv.server_close()


def _selftest():
    import tempfile
    ok = True

    def chk(n, c):
        nonlocal ok
        print(("✓" if c else "✗"), n)
        ok = ok and c

    # a real CC OTLP/JSON payload: skill_activated, a Skill-tool tool_result, and a non-skill event
    payload = {"resourceLogs": [{"scopeLogs": [{"logRecords": [
        {"eventName": "claude_code.skill_activated",
         "attributes": [{"key": "skill.name", "value": {"stringValue": "notebook-gardening"}},
                        {"key": "invocation_trigger", "value": {"stringValue": "user-slash"}}]},
        {"attributes": [{"key": "event.name", "value": {"stringValue": "claude_code.skill_activated"}},
                        {"key": "skill.name", "value": {"stringValue": "notebook-gardening"}}]},   # the older attribute form
        {"eventName": "claude_code.tool_result",
         "attributes": [{"key": "tool_name", "value": {"stringValue": "Skill"}},
                        {"key": "tool_parameters", "value": {"stringValue": "{\"skill_name\": \"write-adr\"}"}}]},
        {"eventName": "claude_code.tool_result",   # an ordinary tool, not counted
         "attributes": [{"key": "tool_name", "value": {"stringValue": "Read"}}]},
    ]}]}]}
    evs = fold(payload)
    chk("fold:skill_activated(新 eventName + 旧 event.name)+ Skill-tool 都抽出,普通 Read 不数",
        sorted(evs) == sorted([("notebook-gardening", "skill", "claude-code"),
                               ("notebook-gardening", "skill", "claude-code"),
                               ("write-adr", "skill", "claude-code")]))
    chk("空/坏 payload 不抛", fold(None) == [] and fold({}) == [])
    from oc_app.tests.team_sql_fixture import fixture
    import threading, urllib.request
    with fixture() as runtime, fixture() as second:
        store = oc_usage.UsageStore(factory=runtime.relational)
        chk("ingest 记 3 条", ingest(payload, store=store, source='otel:test') == 3)
        chk("台账聚合(notebook-gardening=2 write-adr=1)",
            store.usage_counts() == {"notebook-gardening": 2, "write-adr": 1})
        receiver = oc_usage.UsageStore(factory=second.relational)
        srv = HTTPServer(("127.0.0.1", 0), _Handler)
        srv.timeout = 5
        srv.usage_store, srv.usage_source = receiver, 'otel:test'
        thread = threading.Thread(target=srv.handle_request)
        thread.start()
        try:
            req = urllib.request.Request(f"http://127.0.0.1:{srv.server_address[1]}/v1/logs",
                data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=5) as response:
                chk("HTTP 端到端:POST /v1/logs → 200 + 台账有计数",
                    response.status == 200 and receiver.usage_counts().get('notebook-gardening') == 2)
        finally:
            thread.join(10)
            srv.server_close()
            assert not thread.is_alive()
    print("\n" + ("== otel_ingest selftest PASS ==" if ok else "== otel_ingest selftest FAIL =="))
    return 0 if ok else 1


def main(argv=None, *, store=None, source=None):
    arguments = list(sys.argv[1:] if argv is None else argv)
    if "--selftest" in arguments:
        return _selftest()
    port = 4318
    if "--port" in arguments:
        port = int(arguments[arguments.index("--port") + 1])
    if store is None:
        from oc_app.bootstrap.operations import build_team_operations
        return build_team_operations().run_otel_ingest(arguments)
    serve(port, store=store, source=source)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
