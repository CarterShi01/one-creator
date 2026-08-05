#!/usr/bin/env python3
"""工具调用审计 —— `gate/tool_audit.py`。

它补的是审计面的一个真实缺口:既有审计只记 HTTP 的 `path`,而 MCP 的 path 恒为 `/mcp`
—— **那份审计答不了"调了什么"**。同时它是旅程 e2e 的前置:
调用序列不可观测就没法测,没法测就只能靠 prompt 纪律,而纪律会被省略。

本测试钉四件事:
  ① 默认**关**(生产不为测试付常驻写盘成本);
  ② 包装**不改工具签名** —— 这是最危险的一处:包装器悄悄改掉签名会表现成
     "某个参数在 wire 上消失了",而那是最难查的一类失败;
  ③ 不记参数(卡正文 / 待人项答复 / 记忆内容都可能在参数里,记了就是第二个数据驻留面);
  ④ 记录失败**永不带停真实调用**(审计是旁路)。

纯离线。Run:  PYTHONPATH=brain-mcp python3 brain-mcp/tests/selftest_tool_audit.py
"""
import asyncio
import inspect
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import _paths  # noqa: F401,E402

import tool_audit as TA  # noqa: E402

results = []


def check(name, cond, detail=""):
    results.append(bool(cond))
    print(("✅" if cond else "❌") + f" {name}" + (f"  — {detail}" if detail else ""))


class FakeMCP:
    """只记录被注册的函数,行为与 FastMCP 的 `tool()` 装饰器同构。"""

    def __init__(self):
        self.tools = {}

    def tool(self):
        def decorate(fn):
            self.tools[fn.__name__] = fn
            return fn
        return decorate


def main():
    tmp = tempfile.mkdtemp()
    os.environ["OC_TOOL_AUDIT_LOG"] = os.path.join(tmp, "tool-calls.jsonl")
    os.environ.pop("OC_TOOL_AUDIT", None)
    try:
        mcp = FakeMCP()
        TA.instrument(mcp)

        @mcp.tool()
        async def sample_tool(task_id: str, run_id: int = 3,
                              board: str | None = None) -> dict:
            """样本意图。"""
            return {"ok": True, "task_id": task_id}

        @mcp.tool()
        def sync_tool(project: str | None = None) -> dict:
            """同步意图(如 team_surface)。"""
            return {"ok": True}

        @mcp.tool()
        async def boom_tool() -> dict:
            raise RuntimeError("上游炸了")

        # ── ② 包装不改签名 ────────────────────────────────────────────────
        sig = inspect.signature(mcp.tools["sample_tool"])
        check("包装后签名一字不变(FastMCP 的 schema 靠它生成)",
              list(sig.parameters) == ["task_id", "run_id", "board"], str(sig))
        check("默认值也保留", sig.parameters["run_id"].default == 3)
        check("类型注解保留",
              mcp.tools["sample_tool"].__annotations__.get("task_id") is str)
        check("名字与 docstring 保留",
              mcp.tools["sample_tool"].__name__ == "sample_tool"
              and "样本意图" in (mcp.tools["sample_tool"].__doc__ or ""))

        # ── ① 默认关 ──────────────────────────────────────────────────────
        out = asyncio.run(mcp.tools["sample_tool"]("t_1"))
        check("默认关:调用照常返回", out == {"ok": True, "task_id": "t_1"})
        check("默认关:零写入", TA.read() == [], TA.read())

        # ── 打开之后 ──────────────────────────────────────────────────────
        os.environ["OC_TOOL_AUDIT"] = "1"
        asyncio.run(mcp.tools["sample_tool"]("t_2", run_id=9, board="wi_x"))
        mcp.tools["sync_tool"](project="demo")
        rows = TA.read()
        check("记到了工具名(这正是既有审计答不了的那个问题)",
              [r["tool"] for r in rows] == ["sample_tool", "sync_tool"], rows)
        check("同步意图也被记(不是只覆盖 async)",
              any(r["tool"] == "sync_tool" for r in rows))
        check("记了成功与耗时", all(r["ok"] is True and isinstance(r["ms"], int) for r in rows))

        # ── ③ 不记参数 ────────────────────────────────────────────────────
        blob = json.dumps(rows, ensure_ascii=False)
        check("★ 不记参数:卡号/board/项目名一个都不许出现在审计行里",
              "t_2" not in blob and "wi_x" not in blob and "demo" not in blob, blob)
        check("字段闭集恒定(多一个字段就是多一片数据驻留面)",
              all(set(r) <= {"ts", "tool", "principal", "hand", "ok", "ms", "error"}
                  for r in rows), [sorted(r) for r in rows])

        # ── 失败也要记,而且原样抛 ─────────────────────────────────────────
        raised = False
        try:
            asyncio.run(mcp.tools["boom_tool"]())
        except RuntimeError:
            raised = True
        bad = [r for r in TA.read() if r["tool"] == "boom_tool"]
        check("失败原样抛给调用方", raised)
        check("失败也记一行,且只留异常**类型名**不留消息",
              bad and bad[0]["ok"] is False and bad[0].get("error") == "RuntimeError"
              and "上游炸了" not in json.dumps(bad, ensure_ascii=False), bad)

        # ── ④ 审计是旁路:落点不可写也不许带停调用 ──────────────────────────
        os.environ["OC_TOOL_AUDIT_LOG"] = os.path.join(tmp, "no-such-dir", "x", "a.jsonl")
        blocker = os.path.join(tmp, "no-such-dir")
        open(blocker, "w").close()          # 用一个**文件**占住目录名 → makedirs 必失败
        survived = asyncio.run(mcp.tools["sample_tool"]("t_3"))
        check("★ 落点写不了时,真实调用照常成功(审计永不带停调用)",
              survived == {"ok": True, "task_id": "t_3"}, survived)
    finally:
        os.environ.pop("OC_TOOL_AUDIT", None)
        os.environ.pop("OC_TOOL_AUDIT_LOG", None)
        shutil.rmtree(tmp, ignore_errors=True)

    bad_n = results.count(False)
    print(f"\nselftest_tool_audit: {results.count(True)} 过 · {bad_n} 败")
    return 1 if bad_n else 0


if __name__ == "__main__":
    sys.exit(main())
