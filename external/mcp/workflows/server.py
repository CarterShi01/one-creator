#!/usr/bin/env python3
"""oc-workflows MCP —— workflow as tool(让 workflow 进 LLM 路由面)。

解"信息交互官链接 workflow 生硬"的痛:不再 SOUL 里硬编码 `workflow.py instantiate ...` shell,
而是把每个 workflow 经 meta(name/description/tags)暴露成工具,LLM 据 description 自然路由。

工具:
  · list_workflows()            → 目录(name/description/tags/inputs/shape),给 LLM 看有哪些可调
  · run_workflow(name, inputs)  → 启动该 workflow。v1(tasks:)=instantiate 落卡(异步,返回 run-id);
                                  v2(nodes:)=run 同步执行(返回最终 state)。

底座复用 workflows/scripts/workflow.py(不复制引擎);经 subprocess 调,kanban/路由全归原生。
"""
import json
import os
import subprocess
import sys

from mcp.server.fastmcp import FastMCP

ROOT = os.environ.get("OC_ROOT", "/one-creator")
WF_DIR = os.path.join(ROOT, "workflows")
WF_PY = os.path.join(WF_DIR, "scripts", "workflow.py")
HOST = os.environ.get("OC_WORKFLOWS_HOST", "0.0.0.0")
PORT = int(os.environ.get("OC_WORKFLOWS_PORT", "8934"))

mcp = FastMCP("oc-workflows", host=HOST, port=PORT)

try:
    import yaml
except ImportError:
    yaml = None


def _catalog():
    out = []
    if not os.path.isdir(WF_DIR):
        return out
    for f in sorted(os.listdir(WF_DIR)):
        if not f.endswith((".yaml", ".yml")):
            continue
        try:
            with open(os.path.join(WF_DIR, f), encoding="utf-8") as fh:
                wf = yaml.safe_load(fh) or {}
        except Exception:
            continue
        is_v2 = "nodes" in wf and "tasks" not in wf
        meta = wf.get("meta") or {}
        out.append({
            "name": meta.get("name") or wf.get("name") or os.path.splitext(f)[0],
            "file": f,
            "shape": "v2" if is_v2 else "v1",
            "description": meta.get("description") or wf.get("description") or "",
            "tags": meta.get("tags") or wf.get("tags") or [],
            "inputs": list((wf.get("state_schema", {}).get("fields") if is_v2 else wf.get("inputs", {}))
                           and ([x["name"] for x in wf["state_schema"]["fields"]] if is_v2
                                else list((wf.get("inputs") or {}).keys())) or []),
        })
    return out


def _find(name):
    for c in _catalog():
        if c["name"] == name:
            return c
    return None


@mcp.tool()
async def list_workflows() -> dict:
    """列出所有可调 workflow(name/description/tags/inputs/shape)。LLM 据 description/tags 决定调哪个。"""
    return {"workflows": _catalog()}


@mcp.tool()
async def run_workflow(name: str, inputs: dict | None = None, board: str | None = None) -> dict:
    """启动一个 workflow。name=list_workflows 里的名字;inputs=参数字典。
    v1(异步,落卡)返回 {started, run_id, board};v2(同步)返回 {state}。报告/产出由 workflow 自身处置(如推飞书)。"""
    c = _find(name)
    if not c:
        return {"error": f"未知 workflow『{name}』。先调 list_workflows 看可用的。"}
    path = os.path.join(WF_DIR, c["file"])
    sets = []
    for k, v in (inputs or {}).items():
        sets += ["--set", f"{k}={v}"]
    if c["shape"] == "v2":
        cmd = [sys.executable, WF_PY, "run", path] + sets
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
        return {"ok": r.returncode == 0, "shape": "v2", "stdout": r.stdout.strip()[-4000:],
                "stderr": r.stderr.strip()[-1000:] if r.returncode else ""}
    cmd = [sys.executable, WF_PY, "instantiate", path] + sets
    if board:
        cmd += ["--board", board]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    return {"ok": r.returncode == 0, "shape": "v1", "started": r.returncode == 0,
            "stdout": r.stdout.strip()[-2000:], "stderr": r.stderr.strip()[-1000:] if r.returncode else ""}


if __name__ == "__main__":
    mcp.run(transport="streamable-http")
