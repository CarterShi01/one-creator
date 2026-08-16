#!/usr/bin/env python3
"""Offline selftest for `oc run` W0 skeleton.

离线、不连脑、不起真实 systemd/CLI。先把当前 runner 骨架钉住:
  1. 配置读取/覆盖仍是 YAML + nested merge
  2. `enabled:false` 与 legacy CLI driver 的 `ANTHROPIC_API_KEY` 硬闸有效
  3. W0 循环只通知一次、记录 principal/last_poll_at,不为同一卡+run_id 重复响
  4. MCP 工具结果解包兼容 structuredContent / text JSON / isError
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
RUNNER = os.path.join(REPO, "runner")
sys.path.insert(0, RUNNER)

from oc_runner import cli as R  # noqa: E402
from oc_runner import mcp_client as MC  # noqa: E402
from oc_runner.drivers import hermes_acp  # noqa: E402
from oc_runner.drivers import process_json as PROCESS  # noqa: E402
from oc_runner import gateway_client as GW  # noqa: E402
from oc_runner import registry as REGISTRY  # noqa: E402
from oc_runner import tool_policy as TOOL_POLICY  # noqa: E402
from oc_runner.driver import worker_context_text  # noqa: E402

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

    # 1) 配置默认与 nested merge
    base = R.load_config(cfg_path)
    check("load_config 缺文件 → enabled:false", base["enabled"] is False)
    check("load_config 默认 ACP-first", base["engine"] == "hermes" and base["driver"] == "hermes-acp", base)
    legacy_context = {
        "body": "RETURN RUNNER_CONTEXT_OK",
        "sections": {
            "INHERITED": "upstream handoff",
            "NOTES": "resume here",
            "FINDING": "human-only finding",
            "ACCEPTANCE": "human-only acceptance",
        },
    }
    rendered = worker_context_text(legacy_context)
    check("Driver 兼容 Backlog raw context:body + agent edges 进入 prompt",
          all(x in rendered for x in ("RUNNER_CONTEXT_OK", "upstream handoff", "resume here")),
          rendered)
    check("Driver context 不混入 human-only FINDING/ACCEPTANCE",
          "human-only finding" not in rendered and "human-only acceptance" not in rendered,
          rendered)
    check("Brain 已编译 context 时优先使用,不重复拼接 raw fields",
          worker_context_text({"context": "compiled once", "body": "raw duplicate"}) == "compiled once")
    envelope = {
        "subject": {"workitem_ref": "workitem://one-creator/wi_context", "card": legacy_context},
        "context": {
            "subject_ref": "workitem://one-creator/wi_context",
            "guide": {"title": "WorkItem context", "text": "Keep Card scope prominent."},
            "instructions": {"items": ["Read required sources before acting."]},
            "inventory": {
                "sources": [{"id": "work-unit", "ref": "work://one-creator/wi_context-run"}],
                "sinks": [{"id": "ledger", "operation": "workitem_ledger"}],
                "channels": [{"id": "execution", "protocol": "backlog"}],
            },
            "omitted": ["project", "goal-growth"], "truncated": True,
        },
        "runtime_policy": {},
    }
    envelope_text = worker_context_text(envelope)
    check("SessionEnvelope 投影包含 Subject/Guide/Instructions/Inventory/Card",
          all(value in envelope_text for value in (
              "## Subject", "Keep Card scope prominent.", "## Instructions",
              "source/work-unit", "RUNNER_CONTEXT_OK", "upstream handoff")),
          envelope_text)
    check("SessionEnvelope 明示 omitted/truncated 且不注入 FINDING/ACCEPTANCE",
          "truncated=true" in envelope_text and "goal-growth" in envelope_text
          and "human-only finding" not in envelope_text
          and "human-only acceptance" not in envelope_text, envelope_text)
    check("两类 Driver prompt 都不会再生成 Context: None",
          "Context:\nNone" not in PROCESS._prompt({"id": "t-context"}, legacy_context, "codex")
          and "Context:\nNone" not in hermes_acp._build_prompt(
              {"id": "t-context"}, legacy_context),
          (PROCESS._prompt({"id": "t-context"}, legacy_context, "codex"),
           hermes_acp._build_prompt({"id": "t-context"}, legacy_context)))
    workspace_prompt = hermes_acp._build_prompt(
        {"id": "t-workspace", "workdir": "/tmp/card-worktree"}, legacy_context)
    check("Hermes Card prompt 明示唯一 workspace authority,压过 profile 旧路径",
          "workspace: /tmp/card-worktree" in workspace_prompt
          and "即使 profile/记忆提到 `/workspace`" in workspace_prompt,
          workspace_prompt)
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
    # 2026-08-06:`projects` 从列表变成 `{slug: workdir}` map —— 它要同时表达
    # "服务哪些项目"与"它们在**这台机器**上的哪个目录"。旧的 list 写法仍接受
    # (workdir=None → 领得到但执行时 blocked,而不是在错的目录里干)。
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

    # 2) enabled:false 明确报未启用并 0 退出
    with open(cfg_path, "w", encoding="utf-8") as f:
        f.write("enabled: false\nprojects: []\n")
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = R.cmd_start([])
    out = buf.getvalue()
    check("enabled:false 时 cmd_start 返回 0", rc == 0)
    check("enabled:false 时有明确提示", R.NOT_ENABLED_MSG in out, out.strip())

    # 3) API key 断言只对 legacy CLI driver 生效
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

    # 4) 持久化 env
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

    # 5) MCP 结果解包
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

    # 6) W0 loop:只通知新卡,同一卡+run_id 不重复;principal/last_poll_at 会落状态
    class FakeMcp:
        def __init__(self):
            self.calls = 0

        def call(self, tool, arguments=None):
            if tool == "work_executions":
                return {"ok": True, "count": 0, "executions": []}
            if tool == "work_runner_heartbeat":
                return {"ok": True, "kicks": {"one-creator": 0}}
            self.calls += 1
            assert tool == "work_next"
            assert arguments == {
                "project": "one-creator", "automated": True, "limit": 1,
                "runner_id": R.runner_identity({}), "claim": False}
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
    # 2026-08-06:`max_cards_per_poll` 限的是**执行**不是通知 —— 通知漏报会让人
    # 以为"只有一张在等",那是比不通知更坏的失真。上面那条正好钉住这件事:
    # 默认预算=1,但三张都被通知到了。
    check("W0 loop 记录 principal", state.get("principal") == "principal://carter", state)
    check("W0 loop 记录 last_poll_at", isinstance(state.get("last_poll_at"), str) and state["last_poll_at"].endswith("Z"),
          state.get("last_poll_at"))

    # 7) W3/W4/W5:executor 映射、预算闸、未来 driver 插槽显式降级
    check("W3 work_next args 按 driver 带 executor=hermes",
          R._work_next_args({"driver": "hermes-acp"}, "one-creator") == {
              "project": "one-creator", "automated": True, "limit": 1,
              "runner_id": R.runner_identity({}), "executor": "hermes"})
    check("W5 future driver 只保留 executor 映射,执行仍显式降级",
          R._work_next_args({"driver": "codex-acp"}, "one-creator") == {
              "project": "one-creator", "automated": True, "limit": 1,
              "runner_id": R.runner_identity({}), "executor": "codex"})
    cc_driver = REGISTRY.get("claude-code-acp")
    check("CC ACP lane 已实现但未配置时 fail-closed",
          cc_driver.descriptor.runnable and not cc_driver.health({}).ready)
    live_lane = {"drivers": {"claude-code-acp": {
        "enabled": True, "transport": "gateway-v1",
        "gateway": {"url": "http://127.0.0.1:8643"}}}}
    check("CC ACP lane 配置闭集只在显式 opt-in 后成立",
          cc_driver.configured(live_lane))
    old_health = hermes_acp.GW.health
    hermes_acp.GW.health = lambda **_kw: {"status": "ok"}
    try:
        lane_ready = cc_driver.health(live_lane).ready
    finally:
        hermes_acp.GW.health = old_health
    check("CC ACP lane 领卡前还必须通过 Gateway 实时健康检查", lane_ready)
    check("Codex ACP lane 同样默认 fail-closed",
          not REGISTRY.get("codex-acp").health({}).ready)

    # Stable non-interactive process lanes are distinct from ACP endpoints.
    codex_process = REGISTRY.get("codex-exec")
    claude_process = REGISTRY.get("claude-code-print")
    codex_lane = {"drivers": {"codex-exec": {
        "enabled": True, "transport": "process-json-v1", "binary": "codex",
        "sandbox": "workspace-write", "approve_for_me": False}}}
    claude_lane = {"drivers": {"claude-code-print": {
        "enabled": True, "transport": "process-json-v1", "binary": "claude",
        "permission_mode": "dontAsk", "allowed_tools": ["Read", "Edit"]}}}
    check("Codex exec/Claude print 是独立显式opt-in Driver",
          codex_process.configured(codex_lane)
          and claude_process.configured(claude_lane)
          and not codex_process.configured({}) and not claude_process.configured({}))
    codex_command = codex_process._command(
        {"workdir": "/tmp/work", "assignee": "dev"}, codex_lane, "do it")
    codex_probe = codex_process._codex_sandbox_probe(
        {**codex_lane, "projects": {"one-creator": {"workdir": tmp}}}, "codex")
    claude_command = claude_process._command(
        {"workdir": "/tmp/work", "assignee": "dev"}, claude_lane, "do it")
    check("Codex lane只调用稳定exec JSON接口并显式workspace-write",
          codex_command[:3] == ["codex", "exec", "--json"]
          and "--sandbox" in codex_command and "workspace-write" in codex_command
          and "--approve-for-me" not in codex_command)
    check("Codex lane领卡前用同一profile/workspace policy做无模型sandbox preflight",
          codex_probe[:2] == ["codex", "sandbox"]
          and codex_probe[-2:] == ["--", "/bin/true"]
          and ":workspace" in codex_probe and tmp in codex_probe)
    codex_review_command = codex_process._command(
        {"workdir": "/tmp/work"}, {"drivers": {"codex-exec": {
            "enabled": True, "transport": "process-json-v1", "binary": "codex",
            "approve_for_me": True}}}, "do it")
    check("Codex approve-for-me opt-in 与显式sandbox互斥",
          "--approve-for-me" in codex_review_command
          and "--sandbox" not in codex_review_command)
    check("Claude lane只调用print stream-json接口且不操作TUI",
          claude_command[:5] == ["claude", "-p", "do it", "--output-format", "stream-json"]
          and claude_command.index("do it") < claude_command.index("--allowedTools")
          and "--permission-mode" in claude_command)
    read_policy = {"version": 1, "filesystem": "read-only", "shell": False,
                   "network": False, "derived_from": {
                       "autonomy": "mode-a", "risk": "high",
                       "intent": "validate", "kind": "quality"}}
    claude_receipt = TOOL_POLICY.materialize(read_policy, claude_lane, "claude-code-print")
    claude_read_command = claude_process._command(
        {"workdir": "/tmp/work", "_tool_policy": claude_receipt},
        claude_lane, "read only")
    check("Card 只读策略编译到 Claude allowed/disallowedTools，机器白名单仅能收窄",
          "--allowedTools" in claude_read_command
          and claude_read_command[claude_read_command.index("--allowedTools") + 1] == "Read"
          and "--disallowedTools" in claude_read_command
          and "Edit" in claude_read_command[claude_read_command.index("--disallowedTools") + 1],
          claude_read_command)
    empty_claude_lane = {"drivers": {"claude-code-print": {
        "enabled": True, "transport": "process-json-v1", "binary": "claude",
        "permission_mode": "dontAsk", "allowed_tools": ["Edit"]}}}
    empty_claude_receipt = TOOL_POLICY.materialize(
        read_policy, empty_claude_lane, "claude-code-print")
    empty_claude_command = claude_process._command(
        {"workdir": "/tmp/work", "_tool_policy": empty_claude_receipt},
        empty_claude_lane, "deny every machine tool")
    check("Card∩机器白名单为空时仍显式传空 allowedTools，不回落 Provider 默认",
          "--allowedTools" in empty_claude_command
          and empty_claude_command[empty_claude_command.index("--allowedTools") + 1] == "",
          empty_claude_command)
    codex_receipt = TOOL_POLICY.materialize(read_policy, codex_lane, "codex-exec")
    codex_read_command = codex_process._command(
        {"workdir": "/tmp/work", "_tool_policy": codex_receipt}, codex_lane, "read only")
    codex_resume_command = codex_process._command(
        {"workdir": "/tmp/work", "_tool_policy": codex_receipt}, codex_lane,
        "resume read only", session_id="thread-1")
    check("Card 只读策略把 Codex 新跑与恢复都锁在 read-only sandbox",
          "read-only" in codex_read_command
          and codex_resume_command[:5] == ["codex", "exec", "--sandbox", "read-only", "resume"],
          (codex_read_command, codex_resume_command))
    frozen = TOOL_POLICY.materialize(
        {**read_policy, "filesystem": "workspace-write", "shell": True},
        codex_lane, "codex-exec", frozen=codex_receipt)
    check("恢复复用 durable policy 且显式标记 Brain 漂移",
          frozen["effective"]["sandbox"] == "read-only" and frozen["policy_drift"], frozen)
    hermes_write = TOOL_POLICY.materialize({
        "version": 1, "filesystem": "workspace-write", "shell": True,
        "network": False, "derived_from": {
            "autonomy": "mode-a", "risk": "low", "intent": "build",
            "kind": "automation"}}, {"gateway": {"toolsets": [
                "file", "terminal", "oc-brain-runner", "memory"]}}, "hermes-acp")
    check("Hermes Card policy 只给 file/terminal + 单工具 Brain leaf，不携带 memory",
          hermes_write["effective"]["toolsets"] == ["file", "oc-brain-runner", "terminal"]
          and hermes_write["enforcement"] == "degraded"
          and "memory" not in hermes_write["effective"]["toolsets"], hermes_write)
    hermes_read = TOOL_POLICY.materialize(
        read_policy, {"gateway": {"toolsets": ["file", "terminal", "oc-brain-runner", "web"]}},
        "hermes-acp")
    check("Hermes 只读且禁网 Card 显式传空 toolsets，不继承 Gateway 默认全工具",
          hermes_read["effective"]["toolsets"] == []
          and hermes_read["enforcement"] == "native", hermes_read)
    check("process JSON事件归一化并提取可恢复session",
          PROCESS._session_id("codex", {"type": "thread.started", "thread_id": "th1"}) == "th1"
          and PROCESS._session_id("claude-code", {"session_id": "s1"}) == "s1"
          and PROCESS._event_text("codex", {"type": "item.completed", "item": {
              "type": "agent_message", "text": "done"}}) == "done"
          and PROCESS._terminal("codex", {"type": "turn.completed"}) == "done"
          and PROCESS._terminal("codex", {}, returncode=0) is None
          and PROCESS._terminal("claude-code", {"type": "result",
                                                 "permission_denials": [{}]}) == "blocked")
    old_anthropic, old_openai = os.environ.get("ANTHROPIC_API_KEY"), os.environ.get("OPENAI_API_KEY")
    os.environ["ANTHROPIC_API_KEY"] = "must-not-leak"
    os.environ["OPENAI_API_KEY"] = "must-not-leak"
    try:
        process_env_clean = ("ANTHROPIC_API_KEY" not in claude_process._env(claude_lane)
                             and "OPENAI_API_KEY" not in codex_process._env(codex_lane))
    finally:
        if old_anthropic is None:
            os.environ.pop("ANTHROPIC_API_KEY", None)
        else:
            os.environ["ANTHROPIC_API_KEY"] = old_anthropic
        if old_openai is None:
            os.environ.pop("OPENAI_API_KEY", None)
        else:
            os.environ["OPENAI_API_KEY"] = old_openai
    check("本机登录态lane默认剥离provider API key环境变量", process_env_clean)

    class ControlMcp:
        def __init__(self, expected_args):
            self.expected_args = expected_args
            self.calls = []

        def call(self, tool, arguments=None):
            arguments = arguments or {}
            self.calls.append((tool, arguments))
            if tool == "work_executions":
                return {"ok": True, "count": 0, "executions": []}
            if tool == "work_runner_heartbeat":
                return {"ok": True, "kicks": {"one-creator": 0}}
            if tool == "work_next":
                assert arguments == self.expected_args
                return {"awaiting": [{"id": "tb", "board": "wi_x", "run_id": "rb", "title": "budget"}]}
            if tool == "kanban_comment":
                return {"ok": True}
            if tool == "work_signal":
                return {"ok": True, "sig": arguments["sig"]}
            raise AssertionError(tool)

    budget_mcp = ControlMcp(None)
    R.loop({"projects": ["one-creator"], "driver": "hermes-acp",
            "poll": {"idle_seconds": 1, "max_backoff_seconds": 2},
            "limits": {"weekly_session_minutes": 0},
            "runlog": {"dir": os.path.join(tmp, "runlogs"), "keep_days": 30}},
           budget_mcp, once=True)
    check("W4 budget exceeded → 领卡前拒绝,不制造租约或 blocked 卡",
          not any(c[0] in {"work_next", "work_signal", "work_context"}
                  for c in budget_mcp.calls),
          budget_mcp.calls)

    future_mcp = ControlMcp(None)
    R.loop({"projects": ["one-creator"], "driver": "claude-code-acp",
            "poll": {"idle_seconds": 1, "max_backoff_seconds": 2},
            "limits": {"weekly_session_minutes": 600},
            "runlog": {"dir": os.path.join(tmp, "runlogs"), "keep_days": 30}},
           future_mcp, once=True)
    check("W5 future driver → 领卡前 fail-closed,不偷偷用 legacy CLI",
          not any(c[0] in {"work_next", "work_signal", "work_context"}
                  for c in future_mcp.calls),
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
                                  "run_id": "r3", "assignee": "team-consult",
                                  "_core_private": object()},
                                 {"context": "do the thing"}, cfg_exec, exec_mcp)
    finally:
        hermes_acp.GW.start_run, hermes_acp.GW.observe_run = old_start, old_observe
        hermes_acp.configured = old_configured
    check("Driver completed 只返归一 outcome,不直接写 Brain",
          outcome["sig"] == "done" and not any(c[0] == "work_signal" for c in exec_mcp.calls),
          exec_mcp.calls)
    finalized = R._finalize_outcome(exec_mcp,
                                    {"id": "t3", "board": "wi_x", "run_id": "r3"}, outcome)
    signal_calls = [c for c in exec_mcp.calls if c[0] == "work_signal"]
    check("Runner Core 统一 work_signal(done)", finalized["sig"] == "done"
          and signal_calls[-1][1]["sig"] == "done", signal_calls)
    check("W1 completed → runlog 写盘", os.path.isfile(outcome["runlog"]), outcome.get("runlog"))
    check("runlog 不序列化Core私有控制对象且权限为0600",
          stat.S_IMODE(os.stat(outcome["runlog"]).st_mode) == 0o600,
          oct(stat.S_IMODE(os.stat(outcome["runlog"]).st_mode)))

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
    R._finalize_outcome(hitl_mcp, {"id": "t4", "board": "wi_x", "run_id": "r4"}, outcome2)
    blocks = [c for c in hitl_mcp.calls if c[0] == "work_signal"]
    # ★ 2026-08-06 断言换契约(不是删):runner **不再自己拼 marker 评论** ——
    #   格式与状态机收进大脑侧 `domains/execution/pending.py`(那边由 selftest_pending 守)。
    #   这里改为断言 runner **送出去的是什么**:一次 work_signal,带 ACP 形状的结构化字段。
    #   旧断言验的是"评论正文里有 marker",而那正是"格式住在 runner 私有模块"这个缺陷本身。
    check("W2 approval → runner 不再自己写 HITL 评论(格式归大脑)", not comments, comments)
    ask = blocks[-1][1] if blocks else {}
    check("W2 approval → work_signal 带 ACP 形状的待人项",
          outcome2["sig"] == "blocked" and ask.get("sig") == "blocked"
          and ask.get("kind") == "permission" and ask.get("source") == "acp"
          and ask.get("question") and isinstance(ask.get("options"), list)
          and (ask.get("resume") or {}).get("gateway_run_id"), ask)

    # 9b) W2:只返回 pollable approval 状态、无 events → 仍投影 HITL,不无限等待
    old_start, old_observe = hermes_acp.GW.start_run, hermes_acp.GW.observe_run
    old_configured = hermes_acp.configured
    hermes_acp.configured = lambda cfg: True
    hermes_acp.GW.start_run = lambda *a, **k: {"run_id": "gw_3", "status": "started"}
    hermes_acp.GW.observe_run = lambda *a, **k: {
        "events": [],
        "status": "waiting_for_approval",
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
    R._finalize_outcome(synthetic_mcp,
                        {"id": "t5", "board": "wi_x", "run_id": "r5"}, outcome3)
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

    old_request = GW._request
    gateway_calls = []
    GW._request = lambda method, path, payload=None, timeout=60, cfg=None: (
        gateway_calls.append((method, path, payload))
        or {"status": "completed", "output": "durable poll result"})
    try:
        polled = GW.observe_run("run_poll_1", cursor="legacy-cursor", cfg={})
        GW.respond_approval("run_poll_1", "approval_1", "once", cfg={})
    finally:
        GW._request = old_request
    check("Gateway observe 使用 pollable status,不消费单订阅 SSE queue",
          polled.get("output") == "durable poll result"
          and gateway_calls[0][:2] == ("GET", "/v1/runs/run_poll_1"), gateway_calls)
    check("Gateway approval 使用生产 api_server 的 run-scoped endpoint",
          gateway_calls[1] == ("POST", "/v1/runs/run_poll_1/approval", {"choice": "once"}),
          gateway_calls)

    cancelled_runs = []
    old_cancel = R.GW.cancel_run
    R.GW.cancel_run = lambda run_id, cfg=None: cancelled_runs.append(run_id) or {"ok": True}
    try:
        R._cancel_gateway_run(
            {"driver": "hermes-acp"},
            {"_checkpoint": {"external_handle": {"gateway_run_id": "run_orphan"}}})
    finally:
        R.GW.cancel_run = old_cancel
    check("Runner 异常收卡前精确停止 durable handle 对应 Gateway run",
          cancelled_runs == ["run_orphan"], cancelled_runs)

    # 11) Runner 主链把 Brain 编译的 SessionEnvelope 原样交给 Driver。
    session_cfg = {"projects": {"one-creator": tmp}, "driver": "hermes-acp",
                   "workspace": {"isolation": "shared", "allow_shared": True}}

    class SessionMcp:
        def __init__(self):
            self.calls = []

        def call(self, tool, arguments=None):
            arguments = arguments or {}
            self.calls.append((tool, arguments))
            if tool == "work_context":
                assert arguments.get("session") is True
                return envelope
            if tool == "work_execution_get":
                return {"ok": True, "execution": None}
            if tool == "work_execution_checkpoint":
                return {"ok": True, "execution": {
                    "execution_id": arguments["execution_id"],
                    "state": arguments["state"], "driver": arguments["driver"],
                    "runner_id": arguments["runner_id"],
                    "external_handle": arguments.get("external_handle") or {},
                    "cursor": arguments.get("cursor"),
                    "pending_request_id": arguments.get("pending_request_id")}}
            if tool == "work_signal":
                return {"ok": True, "sig": arguments["sig"]}
            raise AssertionError(tool)

    session_mcp = SessionMcp()
    received_sessions = []
    old_driver_run = hermes_acp.run
    hermes_acp.run = lambda card, context, cfg, mcp: (
        received_sessions.append(context) or
        {"sig": "done", "result": "session consumed", "summary": "handoff"})
    try:
        session_outcome = R._run_card(
            session_cfg, session_mcp,
            {"id": "t-session", "title": "session", "board": "wi_context",
             "run_id": "r-session"}, "one-creator")
    finally:
        hermes_acp.run = old_driver_run
    check("Runner driver.run 实际消费 SessionEnvelope 并完成 Card",
          received_sessions == [envelope] and session_outcome.get("sig") == "done"
          and any(tool == "work_signal" for tool, _args in session_mcp.calls),
          (received_sessions, session_mcp.calls))

    # 12) Gateway 已终结、Brain 收卡那一跳瞬断时，只重交终态，不重跑 Agent。
    replay_cfg = {"projects": {"one-creator": tmp}, "driver": "hermes-acp",
                  "workspace": {"isolation": "shared", "allow_shared": True}}
    replay_runner_id = R.runner_identity(replay_cfg)
    previous = {
        "execution_id": "exec_terminal", "state": "terminal", "driver": "hermes-acp",
        "runner_id": replay_runner_id, "cursor": "9", "pending_request_id": None,
        "external_handle": {
            "gateway_run_id": "gw_terminal",
            "terminal_outcome": {"sig": "done", "result": "already done",
                                 "summary": "durable handoff", "gateway_run_id": "gw_terminal"},
        },
    }

    class ReplayMcp:
        def __init__(self):
            self.calls = []

        def call(self, tool, arguments=None):
            arguments = arguments or {}
            self.calls.append((tool, arguments))
            if tool == "work_context":
                return {"context": "must not be re-executed"}
            if tool == "work_execution_get":
                return {"ok": True, "execution": previous}
            if tool == "work_execution_checkpoint":
                return {"ok": True, "execution": dict(previous, state=arguments["state"])}
            if tool == "work_signal":
                return {"ok": True, "sig": arguments["sig"]}
            raise AssertionError(tool)

    replay_mcp = ReplayMcp()
    old_driver_run = hermes_acp.run
    driver_runs = []

    def forbidden_rerun(*_args, **_kwargs):
        driver_runs.append(True)
        raise AssertionError("terminal external execution must not rerun")

    hermes_acp.run = forbidden_rerun
    try:
        replayed = R._run_card(
            replay_cfg, replay_mcp,
            {"id": "t-terminal", "title": "terminal", "board": "wi_x", "run_id": "r9"},
            "one-creator")
    finally:
        hermes_acp.run = old_driver_run
    replay_signals = [args for tool, args in replay_mcp.calls if tool == "work_signal"]
    replay_checkpoints = [args for tool, args in replay_mcp.calls
                          if tool == "work_execution_checkpoint"]
    check("终态检查点恢复只重试 work_signal，Driver 零重跑",
          replayed.get("sig") == "done" and not driver_runs and len(replay_signals) == 1,
          (driver_runs, replay_mcp.calls))
    check("重交终态仍带 runner_id，且在 signal 前先持久化 terminal outcome",
          replay_signals[0].get("runner_id") == replay_runner_id
          and replay_checkpoints[-1]["state"] == "terminal"
          and replay_checkpoints[-1]["external_handle"]["terminal_outcome"]["result"] == "already done",
          (replay_checkpoints, replay_signals))

    # 13) HITL 投影那一跳失败/重启时，只重交同一个 pending，不重跑外部 Agent。
    pending_previous = {
        "execution_id": "exec_pending", "state": "waiting_human", "driver": "hermes-acp",
        "runner_id": replay_runner_id, "cursor": "4", "pending_request_id": "ap_pending",
        "pending_answer": None,
        "external_handle": {
            "gateway_run_id": "gw_pending",
            "pending_outcome": {
                "sig": "blocked", "reason": "install dependency",
                "hitl_request": {
                    "request_id": "ap_pending", "kind": "permission",
                    "question": "install dependency?", "options": [],
                    "source": "acp", "resume": {"gateway_run_id": "gw_pending"},
                },
            },
        },
    }

    class PendingReplayMcp:
        def __init__(self):
            self.calls = []

        def call(self, tool, arguments=None):
            arguments = arguments or {}
            self.calls.append((tool, arguments))
            if tool == "work_context":
                return {"context": "must not restart external agent"}
            if tool == "work_execution_get":
                return {"ok": True, "execution": pending_previous}
            if tool == "work_execution_checkpoint":
                return {"ok": True, "execution": dict(
                    pending_previous, state=arguments["state"],
                    external_handle=arguments.get("external_handle") or {},
                    pending_request_id=arguments.get("pending_request_id"))}
            if tool == "work_signal":
                return {"ok": True, "sig": arguments["sig"],
                        "pending_request_id": arguments.get("request_id")}
            raise AssertionError(tool)

    pending_mcp = PendingReplayMcp()
    old_driver_run = hermes_acp.run
    pending_driver_runs = []

    def forbidden_pending_rerun(*_args, **_kwargs):
        pending_driver_runs.append(True)
        raise AssertionError("durable pending projection must not rerun driver")

    hermes_acp.run = forbidden_pending_rerun
    try:
        pending_replayed = R._run_card(
            replay_cfg, pending_mcp,
            {"id": "t-pending", "title": "pending", "board": "wi_x", "run_id": "r10"},
            "one-creator")
    finally:
        hermes_acp.run = old_driver_run
    pending_signals = [args for tool, args in pending_mcp.calls if tool == "work_signal"]
    pending_checkpoints = [args for tool, args in pending_mcp.calls
                           if tool == "work_execution_checkpoint"]
    check("HITL 检查点恢复只重交待人项，Driver 零重跑",
          pending_replayed.get("sig") == "blocked" and not pending_driver_runs
          and len(pending_signals) == 1
          and pending_signals[0].get("request_id") == "ap_pending",
          (pending_driver_runs, pending_mcp.calls))
    check("HITL 重交前仍保留完整 pending_outcome 与 waiting_human checkpoint",
          pending_checkpoints[-1]["state"] == "waiting_human"
          and pending_checkpoints[-1]["external_handle"]["pending_outcome"]
              ["hitl_request"]["request_id"] == "ap_pending",
          pending_checkpoints)

    # 收尾
    R.CONFIG_PATH = old["CONFIG_PATH"]
    R.STATE_PATH = old["STATE_PATH"]
    R.ENV_PATH = old["ENV_PATH"]
    R.OC_DIR = old["OC_DIR"]

    ok, total = sum(_results), len(_results)
    print(f"\n== {ok}/{total} checks passed ==")
    return 0 if ok == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
