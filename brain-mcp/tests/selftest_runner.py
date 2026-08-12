#!/usr/bin/env python3
"""Offline selftest for `oc run` W0 skeleton.

Runs offline, without connecting to the brain or starting a real systemd/CLI process.
Pins down the current runner skeleton's behavior:
  1. Config reading/overriding is still YAML plus a nested merge.
  2. `enabled:false` and the legacy CLI driver's `ANTHROPIC_API_KEY` hard gate both work.
  3. The W0 loop only notifies once, records principal/last_poll_at, and never re-notifies
     for the same card+run_id.
  4. MCP tool result unwrapping handles structuredContent / text JSON / isError alike.
"""
import contextlib
import io
import json
import os
import stat
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
RUNNER = os.path.join(REPO, "team", "materialize", "client", "runner")
sys.path.insert(0, RUNNER)

import mcp_client as MC  # noqa: E402
import oc_runner as R  # noqa: E402
from drivers import hermes_acp  # noqa: E402
import gateway_client as GW  # noqa: E402

_results = []


def check(name, cond, detail=""):
    _results.append(bool(cond))
    print(("✅" if cond else "❌") + f" {name}" + (f"  — {detail}" if detail else ""))


def main():
    tmp = tempfile.mkdtemp(prefix="oc-runner-selftest-")
    cfg_path = os.path.join(tmp, "runner.yaml")
    state_path = os.path.join(tmp, "state.json")
    env_path = os.path.join(tmp, "runner.env")

    old = {
        "CONFIG_PATH": R.CONFIG_PATH,
        "STATE_PATH": R.STATE_PATH,
        "ENV_PATH": R.ENV_PATH,
        "OC_DIR": R.OC_DIR,
    }
    R.CONFIG_PATH = cfg_path
    R.STATE_PATH = state_path
    R.ENV_PATH = env_path
    R.OC_DIR = tmp

    # 1) config defaults and nested merge
    base = R.load_config(cfg_path)
    check("load_config 缺文件 → enabled:false", base["enabled"] is False)
    check("load_config 默认 ACP-first", base["engine"] == "hermes" and base["driver"] == "hermes-acp", base)
    with open(cfg_path, "w", encoding="utf-8") as f:
        f.write(
            "enabled: true\n"
            "projects: [one-creator]\n"
            "poll:\n"
            "  idle_seconds: 7\n"
            "runlog:\n"
            "  push: true\n"
        )
    merged = R.load_config(cfg_path)
    # `projects` moved from a list to a `{slug: workdir}` map, since it needs to
    # express both "which projects are served" and "which directory each one lives
    # in on this particular machine." The old list-style config is still accepted
    # (workdir=None -> the card can still be claimed, but execution blocks rather
    # than running in the wrong directory).
    check("配置覆盖标量字段", merged["enabled"] is True)
    check("旧 list 形态仍认,workdir 未知记成 None(不猜一个目录)",
          merged["projects"] == {"one-creator": None}, merged["projects"])
    check("map 形态:项目 → 本机工作目录",
          R.normalize_projects({"a": "/tmp/a"}) == {"a": "/tmp/a"})
    check("★ workdir 查不到就是 None,**绝不回落**(回落 = 在错的项目里改代码)",
          R.workdir_for({"projects": {"a": "/tmp/a"}}, "b") is None
          and R.workdir_for({"projects": {}}, "a") is None)
    check("配置 nested merge 保留未覆写默认", merged["poll"]["idle_seconds"] == 7
          and merged["poll"]["max_backoff_seconds"] == 300
          and merged["runlog"]["push"] is True
          and merged["runlog"]["keep_days"] == 30)

    # 2) enabled:false explicitly reports "not enabled" and exits 0
    with open(cfg_path, "w", encoding="utf-8") as f:
        f.write("enabled: false\nprojects: []\n")
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = R.cmd_start([])
    out = buf.getvalue()
    check("enabled:false 时 cmd_start 返回 0", rc == 0)
    check("enabled:false 时有明确提示", R.NOT_ENABLED_MSG in out, out.strip())

    # 3) the API key assertion only applies to the legacy CLI driver
    old_key = os.environ.get("ANTHROPIC_API_KEY")
    os.environ["ANTHROPIC_API_KEY"] = "test-key"
    try:
        try:
            R.assert_legacy_cli_env({"driver": "hermes-acp"})
            acp_guard = True
        except SystemExit:
            acp_guard = False
        try:
            R.assert_legacy_cli_env({"driver": "cli"})
            api_guard = False
            api_msg = ""
        except SystemExit as e:
            api_guard = True
            api_msg = str(e)
    finally:
        if old_key is None:
            os.environ.pop("ANTHROPIC_API_KEY", None)
        else:
            os.environ["ANTHROPIC_API_KEY"] = old_key
    check("ANTHROPIC_API_KEY 存在但 hermes-acp 不拒起", acp_guard)
    check("ANTHROPIC_API_KEY 存在且 legacy cli → runner 拒起",
          api_guard and "ANTHROPIC_API_KEY" in api_msg, api_msg)

    # 4) persisted env
    for k in ("OC_BRAIN", "OC_TOKEN", "OC_HAND"):
        os.environ.pop(k, None)
    os.environ["OC_BRAIN"] = "http://brain.example"
    os.environ["OC_TOKEN"] = "tok"
    os.environ["OC_HAND"] = "cc"
    R._persist_env()
    persisted = open(env_path, encoding="utf-8").read()
    mode = stat.S_IMODE(os.stat(env_path).st_mode)
    check("runner.env 写出 OC_BRAIN/OC_TOKEN/OC_HAND", "OC_BRAIN=http://brain.example" in persisted
          and "OC_TOKEN=tok" in persisted and "OC_HAND=cc" in persisted)
    check("runner.env 权限 0600", mode == 0o600, oct(mode))

    # 5) MCP result unwrapping
    check("structuredContent 优先返回",
          MC._unwrap_tool_result({"structuredContent": {"ok": True}, "content": []}) == {"ok": True})
    check("text content JSON 可回退解析",
          MC._unwrap_tool_result({"content": [{"type": "text", "text": "{\"x\": 1}"}]}) == {"x": 1})
    try:
        MC._unwrap_tool_result({"isError": True, "content": [{"text": "boom"}]})
        err_ok = False
        err_detail = ""
    except MC.McpError as e:
        err_ok = "boom" in str(e)
        err_detail = str(e)
    check("isError 转成 McpError", err_ok, err_detail)

    # 6) W0 loop: only notifies about new cards, never repeats for the same card+run_id; principal/last_poll_at gets persisted to state
    class FakeMcp:
        def __init__(self):
            self.calls = 0

        def call(self, tool, arguments=None):
            self.calls += 1
            assert tool == "work_next"
            assert arguments == {"project": "one-creator"}
            return {
                "principal": "principal://carter",
                "awaiting": [
                    {"id": "t1", "run_id": "r1", "title": "first"},
                    {"id": "t1", "run_id": "r1", "title": "first duplicate"},
                    {"id": "t2", "run_id": "r2", "title": "second"},
                ] if self.calls == 1 else [
                    {"id": "t1", "run_id": "r1", "title": "first duplicate again"},
                    {"id": "t2", "run_id": "r3", "title": "second new run"},
                ],
            }

    seen = []
    old_notify = R.notify
    old_sleep = R.time.sleep
    sleep_calls = {"n": 0}

    def fake_notify(card):
        seen.append((card.get("id"), card.get("run_id")))

    class StopLoop(Exception):
        pass

    def fake_sleep(_seconds):
        sleep_calls["n"] += 1
        if sleep_calls["n"] >= 2:
            raise StopLoop()

    R.notify = fake_notify
    R.time.sleep = fake_sleep
    try:
        try:
            R.loop({"projects": ["one-creator"], "poll": {"idle_seconds": 1, "max_backoff_seconds": 2}}, FakeMcp())
        except StopLoop:
            pass
    finally:
        R.notify = old_notify
        R.time.sleep = old_sleep
    state = json.load(open(state_path, encoding="utf-8"))
    check("W0 loop 只通知新 card+run_id", seen == [("t1", "r1"), ("t2", "r2"), ("t2", "r3")], seen)
    # `max_cards_per_poll` limits execution, not notification -- under-notifying
    # would make it look like only one card is waiting, which is a worse distortion
    # than not notifying at all. The assertion right above this pins exactly that
    # down: the default budget is 1, yet all three cards still get notified.
    check("W0 loop 记录 principal", state.get("principal") == "principal://carter", state)
    check("W0 loop 记录 last_poll_at", isinstance(state.get("last_poll_at"), str) and state["last_poll_at"].endswith("Z"),
          state.get("last_poll_at"))

    # 7) W3/W4/W5: executor mapping, the budget gate, and explicit degradation for future driver slots
    check("W3 work_next args 按 driver 带 executor=hermes",
          R._work_next_args({"driver": "hermes-acp"}, "one-creator") == {
              "project": "one-creator", "executor": "hermes"})
    check("W5 future driver 只保留 executor 映射,执行仍显式降级",
          R._work_next_args({"driver": "codex-acp"}, "one-creator") == {
              "project": "one-creator", "executor": "codex"})

    class ControlMcp:
        def __init__(self, expected_args):
            self.expected_args = expected_args
            self.calls = []

        def call(self, tool, arguments=None):
            arguments = arguments or {}
            self.calls.append((tool, arguments))
            if tool == "work_next":
                assert arguments == self.expected_args
                return {"awaiting": [{"id": "tb", "board": "wi_x", "run_id": "rb", "title": "budget"}]}
            if tool == "kanban_comment":
                return {"ok": True}
            if tool == "work_signal":
                return {"ok": True, "sig": arguments["sig"]}
            raise AssertionError(tool)

    budget_mcp = ControlMcp({"project": "one-creator", "executor": "hermes"})
    R.loop({"projects": ["one-creator"], "driver": "hermes-acp",
            "poll": {"idle_seconds": 1, "max_backoff_seconds": 2},
            "limits": {"weekly_session_minutes": 0},
            "runlog": {"dir": os.path.join(tmp, "runlogs"), "keep_days": 30}},
           budget_mcp, once=True)
    budget_signals = [c for c in budget_mcp.calls if c[0] == "work_signal"]
    check("W4 budget exceeded → 上浮 blocked,不进入 work_context",
          budget_signals and budget_signals[-1][1]["reason"].startswith("runner.budget_exceeded")
          and not any(c[0] == "work_context" for c in budget_mcp.calls),
          budget_mcp.calls)

    future_mcp = ControlMcp({"project": "one-creator", "executor": "claude-code"})
    R.loop({"projects": ["one-creator"], "driver": "claude-code-acp",
            "poll": {"idle_seconds": 1, "max_backoff_seconds": 2},
            "limits": {"weekly_session_minutes": 600},
            "runlog": {"dir": os.path.join(tmp, "runlogs"), "keep_days": 30}},
           future_mcp, once=True)
    future_signals = [c for c in future_mcp.calls if c[0] == "work_signal"]
    check("W5 future driver → 明确 blocked,不偷偷用 legacy CLI",
          future_signals and future_signals[-1][1]["reason"].startswith("runner.driver_future")
          and not any(c[0] == "work_context" for c in future_mcp.calls),
          future_mcp.calls)

    # 8) W1: hermes-acp driver completed → work_signal(done) + runlog
    old_start, old_observe = hermes_acp.GW.start_run, hermes_acp.GW.observe_run
    old_configured = hermes_acp.configured
    hermes_acp.configured = lambda cfg: True
    hermes_acp.GW.start_run = lambda *a, **k: {"run_id": "gw_1", "status": "started"}
    hermes_acp.GW.observe_run = lambda *a, **k: {
        "events": [
            {"type": "message.delta", "seq": 1, "payload": {"delta": "result line"}},
            {"type": "run.completed", "seq": 2, "terminal": True, "payload": {"output": "final summary"}},
        ],
        "status": "completed",
    }

    class ExecMcp:
        def __init__(self):
            self.calls = []

        def call(self, tool, arguments=None):
            self.calls.append((tool, arguments or {}))
            if tool == "work_alive":
                return {"alive": True}
            if tool == "kanban_comment":
                return {"ok": True}
            if tool == "work_signal":
                return {"ok": True, "sig": arguments["sig"]}
            raise AssertionError(tool)

    exec_mcp = ExecMcp()
    cfg_exec = {"projects": ["one-creator"], "driver": "hermes-acp",
                "gateway": {"observe_seconds": 0, "max_run_seconds": 10},
                "runlog": {"dir": os.path.join(tmp, "runlogs"), "keep_days": 30}}
    try:
        outcome = hermes_acp.run({"id": "t3", "title": "third", "board": "wi_x",
                                  "run_id": "r3", "assignee": "team-consult"},
                                 {"context": "do the thing"}, cfg_exec, exec_mcp)
    finally:
        hermes_acp.GW.start_run, hermes_acp.GW.observe_run = old_start, old_observe
        hermes_acp.configured = old_configured
    signal_calls = [c for c in exec_mcp.calls if c[0] == "work_signal"]
    check("W1 completed → work_signal(done)", outcome["sig"] == "done"
          and signal_calls[-1][1]["sig"] == "done", signal_calls)
    check("W1 completed → runlog 写盘", os.path.isfile(outcome["runlog"]), outcome.get("runlog"))

    # 9) W2: approval.requested → kanban_comment + work_signal(blocked)
    old_start, old_observe = hermes_acp.GW.start_run, hermes_acp.GW.observe_run
    old_configured = hermes_acp.configured
    hermes_acp.configured = lambda cfg: True
    hermes_acp.GW.start_run = lambda *a, **k: {"run_id": "gw_2", "status": "started"}
    hermes_acp.GW.observe_run = lambda *a, **k: {
        "events": [{"type": "approval.requested", "seq": 1,
                    "payload": {"approval_id": "ap_1", "summary": "install dependency"}}],
        "status": "awaiting_approval",
    }
    hitl_mcp = ExecMcp()
    try:
        outcome2 = hermes_acp.run({"id": "t4", "title": "fourth", "board": "wi_x",
                                   "run_id": "r4", "assignee": "team-consult"},
                                  {"context": "do guarded thing"}, cfg_exec, hitl_mcp)
    finally:
        hermes_acp.GW.start_run, hermes_acp.GW.observe_run = old_start, old_observe
        hermes_acp.configured = old_configured
    comments = [c for c in hitl_mcp.calls if c[0] == "kanban_comment"]
    blocks = [c for c in hitl_mcp.calls if c[0] == "work_signal"]
    # The assertion here changed contract, it wasn't deleted: the runner no longer
    #   assembles a marker comment itself -- that format and state machine moved into
    #   the brain side's `domains/execution/pending.py` (guarded there by
    #   selftest_pending). This now asserts what the runner actually sends instead:
    #   a single work_signal call, carrying ACP-shaped structured fields. The old
    #   assertion checked for a marker inside comment body text, and that was exactly
    #   the defect -- the format living in the runner's own private module.
    check("W2 approval → runner 不再自己写 HITL 评论(格式归大脑)", not comments, comments)
    ask = blocks[-1][1] if blocks else {}
    check("W2 approval → work_signal 带 ACP 形状的待人项",
          outcome2["sig"] == "blocked" and ask.get("sig") == "blocked"
          and ask.get("kind") == "permission" and ask.get("source") == "acp"
          and ask.get("question") and isinstance(ask.get("options"), list)
          and (ask.get("resume") or {}).get("gateway_run_id"), ask)

    # 9b) W2: a response with only an awaiting_approval status and no events still projects HITL, rather than waiting forever
    old_start, old_observe = hermes_acp.GW.start_run, hermes_acp.GW.observe_run
    old_configured = hermes_acp.configured
    hermes_acp.configured = lambda cfg: True
    hermes_acp.GW.start_run = lambda *a, **k: {"run_id": "gw_3", "status": "started"}
    hermes_acp.GW.observe_run = lambda *a, **k: {
        "events": [],
        "status": "awaiting_approval",
        "pending_approval_id": "ap_2",
        "question": "allow network?",
    }
    synthetic_mcp = ExecMcp()
    try:
        outcome3 = hermes_acp.run({"id": "t5", "title": "fifth", "board": "wi_x",
                                   "run_id": "r5", "assignee": "team-consult"},
                                  {"context": "do guarded thing"}, cfg_exec, synthetic_mcp)
    finally:
        hermes_acp.GW.start_run, hermes_acp.GW.observe_run = old_start, old_observe
        hermes_acp.configured = old_configured
    synthetic_asks = [c for c in synthetic_mcp.calls if c[0] == "work_signal"]
    check("W2 awaiting-only → 仍合成待人项(不无限等待)",
          outcome3["sig"] == "blocked"
          and synthetic_asks
          and synthetic_asks[-1][1].get("request_id") == "ap_2"
          and synthetic_asks[-1][1].get("kind") == "permission",
          synthetic_asks)

    # 10) Gateway client local contract
    check("Gateway configured 可读 cfg", GW.configured({"gateway": {"url": "http://127.0.0.1:1"}}))
    try:
        GW.respond_approval("run_1", "ap_1", "always", cfg={"gateway": {"url": "http://127.0.0.1:1"}})
        always_rejected = False
    except GW.GatewayInvalid:
        always_rejected = True
    check("Gateway approval 不放行 always", always_rejected)

    # wrap-up
    R.CONFIG_PATH = old["CONFIG_PATH"]
    R.STATE_PATH = old["STATE_PATH"]
    R.ENV_PATH = old["ENV_PATH"]
    R.OC_DIR = old["OC_DIR"]

    ok, total = sum(_results), len(_results)
    print(f"\n== {ok}/{total} checks passed ==")
    return 0 if ok == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
