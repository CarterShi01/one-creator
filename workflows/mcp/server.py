#!/usr/bin/env python3
"""oc-workflows MCP —— workflow as tool(让 workflow 进 LLM 路由面)。

解"信息交互官链接 workflow 生硬"的痛:不再 SOUL 里硬编码 `workflow.py instantiate ...` shell,
而是把每个 workflow 经顶层 name/description/tags 暴露成工具,LLM 据 description 自然路由。

★工具暴露(照 team-ops MCP 的 typed-工具 范式):★
    · 每个 workflow → 一个独立 typed 工具(工具名=workflow 名,description=顶层 description)。
    这就是「路由面 = description」:LLM 直接在工具列表里按描述一步选中,不必先 list 再选。
  · run_workflow(name, inputs)  → dispatch 原语 / 逃生口(给未单独投影的、或泛调用场景;cron 走 --script 不经此)。
  · list_workflows()            → 自省目录(name/description/tags/inputs/shape)。

目录/校验复用 workflows/scripts/workflow.py(不复制引擎)；真跑经 Brain MCP，Storage 写入不落 Hermes。
作用域:本 mcp 只 bind 给 info-interaction-officer profile(roster),故这些 per-workflow 工具只在该
profile 生效,不漏给别的 profile。

部署:**stdio**(内部 MCP,由 Hermes profile 拉起,同 team-ops;非 http 服务、不进 agentgateway)。
运行:python3 workflows/mcp/server.py
"""
from __future__ import annotations

import os
import subprocess
import sys
import uuid

ROOT = os.environ.get("OC_ROOT") or os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
WF_DIR = os.path.join(ROOT, "workflows")
WF_PY = os.path.join(WF_DIR, "scripts", "workflow.py")
WF_TRIGGER = os.path.join(WF_DIR, "scripts", "workflow_trigger.py")

try:
    import yaml
except ImportError:
    yaml = None


# ─────────────────────────────── 纯逻辑(可不依赖 mcp 单测)───────────────────────────────
def _catalog():
    """遍历 workflows/*.yaml,读取单一 Task-DAG template 目录。"""
    out = []
    if not os.path.isdir(WF_DIR) or yaml is None:
        return out
    for f in sorted(os.listdir(WF_DIR)):
        if not f.endswith((".yaml", ".yml")):
            continue
        try:
            with open(os.path.join(WF_DIR, f), encoding="utf-8") as fh:
                wf = yaml.safe_load(fh) or {}
        except Exception:  # noqa: BLE001
            continue
        inputs = list((wf.get("inputs") or {}).keys())
        out.append({
            "name": wf.get("name") or os.path.splitext(f)[0],
            "file": f,
            "shape": "task-dag",
            "trigger": (wf.get("trigger") or {}).get("type", "manual"),  # cron|event|manual(已有字段)
            "description": wf.get("description") or "",
            "tags": wf.get("tags") or [],
            "inputs": inputs,
        })
    return out


def _find(name):
    for c in _catalog():
        if c["name"] == name:
            return c
    return None


def _sanitize(name):
    """workflow 名 → 合法 python 标识符(给函数 __name__ 用;MCP 工具名仍用原 workflow 名,连字符合法)。"""
    s = "".join(ch if ch.isalnum() else "_" for ch in name)
    return s if s[:1].isalpha() or s[:1] == "_" else f"wf_{s}"


def _tool_description(c):
    """per-workflow 工具的描述 = workflow description + 入参清单。"""
    desc = c["description"] or f"运行 workflow {c['name']}"
    if c["inputs"]:
        desc += f" · 入参 inputs: {{{', '.join(c['inputs'])}}}"
    return desc


def _tool_specs():
    """每个 *LLM 可调* workflow 一条工具规格(name/description/inputs/shape)。selftest 据此断言投影。

    ★选择性投影(用已有 trigger 字段,非新概念)★:只投 trigger ∈ {event, manual} 的流 —— 它们是
    被消息/手动触发、该出现在 LLM 路由面的。trigger == cron 的定时流(weekly 等)不投成 per-workflow
    工具(避免污染信息交互官的工具面);它们仍在 list_workflows 可见、run_workflow 可泛调、cron 自触发。
    """
    return [{"name": c["name"], "py_name": _sanitize(c["name"]),
             "description": _tool_description(c), "inputs": c["inputs"], "shape": c["shape"]}
            for c in _catalog() if c.get("trigger") != "cron"]


def _run_workflow_core(name, inputs=None, board=None, run_id=None):
    """Ask Brain to create one WorkItem and start its root graph."""
    c = _find(name)
    if not c:
        return {"error": f"未知 workflow『{name}』。先调 list_workflows 看可用的。"}
    if board:
        return {"ok": False, "error": "board 已退役：WorkItem unit board 由 Brain 创建，调用方不得指定"}
    sets = []
    for k, v in (inputs or {}).items():
        sets += ["--set", f"{k}={v}"]
    stable_id = run_id or "%s:manual:%s" % (name, uuid.uuid4())
    cmd = [sys.executable, WF_TRIGGER, name, "--run-id", stable_id] + sets
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    return {"ok": r.returncode == 0, "shape": "task-dag", "started": r.returncode == 0,
            "stdout": r.stdout.strip()[-2000:], "stderr": r.stderr.strip()[-1000:] if r.returncode else ""}


# ─────────────────────────────── MCP 装配(需 mcp 包;容器内跑)───────────────────────────────
def _make_workflow_tool(spec):
    """据一条 spec 生成一个 typed 工具函数:签名 (inputs: dict=None, board: str=None),__doc__=描述。
    每个 workflow 一个 → LLM 工具列表里直接按 description 选中(路由面=description),委托 _run_workflow_core。"""
    name = spec["name"]

    def _tool(inputs: dict | None = None, board: str | None = None,
              run_id: str | None = None) -> dict:
        return _run_workflow_core(name, inputs, board, run_id)

    # 唯一化 __name__(避免 FastMCP 内部以函数名建 schema model 时撞名);工具名/描述显式传 add_tool。
    _tool.__name__ = spec["py_name"]
    _tool.__doc__ = spec["description"]
    return _tool


def build_mcp():
    """装配 FastMCP:list_workflows + run_workflow(原语)+ 每 workflow 一个 typed 工具。"""
    from mcp.server.fastmcp import FastMCP

    mcp = FastMCP("oc-workflows")

    @mcp.tool()
    async def list_workflows() -> dict:
        """自省:列出所有 workflow(name/description/tags/inputs/shape)。每个 workflow 也各自是一个独立工具(按描述直调)。"""
        return {"workflows": _catalog()}

    @mcp.tool()
    async def run_workflow(name: str, inputs: dict | None = None, board: str | None = None,
                           run_id: str | None = None) -> dict:
        """按名请求 Brain 幂等创建 WorkItem/root graph；可传稳定 run_id。"""
        return _run_workflow_core(name, inputs, board, run_id)

    # ★per-workflow typed 工具:每个 workflow 一个,description=模板顶层 description
    for spec in _tool_specs():
        mcp.add_tool(_make_workflow_tool(spec), name=spec["name"], description=spec["description"])

    return mcp


if __name__ == "__main__":
    build_mcp().run()   # stdio(默认),由 Hermes profile 拉起
