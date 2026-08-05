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
RUNNER = os.path.join(REPO, "team", "materialize", "client", "runner")
sys.path.insert(0, RUNNER)

import mcp_client as MC  # noqa: E402
import oc_runner as R  # noqa: E402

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
    check("配置覆盖标量字段", merged["enabled"] is True and merged["projects"] == ["one-creator"])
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
    check("W0 loop 记录 principal", state.get("principal") == "principal://carter", state)
    check("W0 loop 记录 last_poll_at", isinstance(state.get("last_poll_at"), str) and state["last_poll_at"].endswith("Z"),
          state.get("last_poll_at"))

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
