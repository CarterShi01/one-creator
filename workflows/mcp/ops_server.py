#!/usr/bin/env python3
"""workflow-ops MCP —— workflow-builder 的工具层(stdio MCP),对称 team-ops。

把 workflow 引擎的 list/show/validate/dry 与 Brain 托管的真跑入口包成 **typed 工具**，让
workflow-builder(Hermes profile)像调函数一样管 workflow，而不是从 prose 重构 bash。
工具描述 = workflow-builder 看到的「描述路由面」。

glue-only:只 wrap 既有引擎,不重造 workflow 解析/校验/执行。authoring(写新 workflow)走直接编辑
`workflows/*.yaml`(同 team-builder 编辑 roster),本工具提供 list/show/validate/dry-run 支撑那个编辑闭环。

对称关系:
  · team-builder + team-ops      管 团队(roster/resources)
  · workflow-builder + workflow-ops  管 workflow(workflows/*.yaml)
  · info-interaction-officer + oc-workflows  *跑* workflow(per-workflow run 工具,消费侧)

运行(profile 经 stdio 拉起):  python3 workflows/mcp/ops_server.py
注册:workflow-builder profile config.yaml 的 mcp_servers 加一条 stdio command 指向本文件。
"""
from __future__ import annotations

import json
import os
import subprocess
import uuid

from mcp.server.fastmcp import FastMCP

# workflows/mcp/ops_server.py 往上三级 = repo 根。
ROOT = os.environ.get("OC_ROOT") or os.path.dirname(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
WF_DIR = os.path.join(ROOT, "workflows")
WF_PY = os.path.join(WF_DIR, "scripts", "workflow.py")
WF_TRIGGER = os.path.join(WF_DIR, "scripts", "workflow_trigger.py")

mcp = FastMCP("workflow-ops")


def _run(args, timeout=120):
    """跑 workflow.py 一个子命令,返回结构化结果。永不抛:失败也返回 {ok:false,...}。"""
    cmd = ["python3", WF_PY] + args
    try:
        p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "timeout", "args": args, "timeout_s": timeout}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": str(e), "args": args}
    res = {"ok": p.returncode == 0, "exit_code": p.returncode, "text": (p.stdout or "").strip()[-6000:]}
    if p.stderr and p.stderr.strip():
        res["stderr_tail"] = p.stderr.strip()[-800:]
    return res


def _run_trigger(name, inputs=None, run_id=None, timeout=120):
    """Non-dry execution crosses the Brain MCP boundary; Hermes never writes Storage."""
    stable_id = run_id or "%s:manual:%s" % (name, uuid.uuid4())
    args = [name, "--run-id", stable_id]
    for key, value in (inputs or {}).items():
        args += ["--set", "%s=%s" % (key, value)]
    cmd = ["python3", WF_TRIGGER] + args
    try:
        p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "timeout", "run_id": stable_id, "timeout_s": timeout}
    except Exception as error:  # noqa: BLE001
        return {"ok": False, "error": str(error), "run_id": stable_id}
    result = {"ok": p.returncode == 0, "exit_code": p.returncode,
              "run_id": stable_id, "text": (p.stdout or "").strip()[-6000:]}
    if p.stderr and p.stderr.strip():
        result["stderr_tail"] = p.stderr.strip()[-800:]
    return result


def _resolve(name):
    """workflow 名或文件名 → workflows/ 下的 yaml 路径。找不到返回 None。"""
    if not name:
        return None
    import glob
    try:
        import yaml
    except ImportError:
        yaml = None
    for f in sorted(glob.glob(os.path.join(WF_DIR, "*.y*ml"))):
        base = os.path.basename(f)
        if base in (name, f"{name}.yaml", f"{name}.yml"):
            return f
        if yaml:
            try:
                wf = yaml.safe_load(open(f, encoding="utf-8")) or {}
            except Exception:  # noqa: BLE001
                continue
            nm = wf.get("name")
            if nm == name:
                return f
    return None


@mcp.tool()
def wf_list() -> dict:
    """列出所有 workflow + 各自校验态(回答"有哪些流/现状"前必读真相源,绝不凭印象)。

    返回:每个 workflow 一行(名/版本/步骤数/触发/校验✅❌)。
    数据源:workflows/*.yaml(经引擎 list 子命令,顺带跑 validate 出✅❌)。
    """
    return _run(["list"])


@mcp.tool()
def wf_show(name: str) -> dict:
    """看一个 workflow 将创建的 WorkItem/root graph(dry,不写运行态)。

    name: workflow 顶层 name 或文件名。
    返回:结构文本。先 wf_list 拿名字。
    """
    path = _resolve(name)
    if not path:
        return {"ok": False, "error": f"找不到 workflow『{name}』。先 wf_list 看可用名。"}
    return _run(["show", path])


@mcp.tool()
def wf_validate(name: str = "") -> dict:
    """校验 workflow 对 roster 的引用(治理核心:role/skill 引用漂移即红 —— 改了 roster 别让流引用失效)。

    name: 留空=校验全部(--all);给名=只校验该流。
    返回:逐流 ✅/❌ + 警告。这是 workflow-builder 的"无飘"硬门:加/改流后必跑。
    """
    if not name:
        return _run(["validate", "--all"])
    path = _resolve(name)
    if not path:
        return {"ok": False, "error": f"找不到 workflow『{name}』。先 wf_list 看可用名。"}
    return _run(["validate", path])


@mcp.tool()
def wf_run(name: str, inputs: dict | None = None, dry: bool = True,
           run_id: str | None = None) -> dict:
    """试跑一个 workflow(默认 dry=只预览不落卡/不执行;改它后验证行为用)。

    name: workflow 名或文件名。
    inputs: 参数字典(--set k=v)。
    dry: True(默认)=只预览 WorkItem/root graph;False=创建 WorkItem 并实例化 Hermes Cards。
    """
    path = _resolve(name)
    if not path:
        return {"ok": False, "error": f"找不到 workflow『{name}』。先 wf_list 看可用名。"}
    sets = []
    for k, v in (inputs or {}).items():
        sets += ["--set", f"{k}={v}"]
    if dry:
        return _run(["show", path] + sets)
    return _run_trigger(name, inputs, run_id)


@mcp.tool()
def wf_catalog_json() -> dict:
    """机读目录(name/description/tags/inputs/shape 的 JSON),给 builder 程序化盘点/对比用。

    与 wf_list(人读表格)同源,这条返回结构化 JSON。
    """
    import glob
    try:
        import yaml
    except ImportError:
        return {"ok": False, "error": "无 yaml 包"}
    out = []
    for f in sorted(glob.glob(os.path.join(WF_DIR, "*.y*ml"))):
        try:
            wf = yaml.safe_load(open(f, encoding="utf-8")) or {}
        except Exception:  # noqa: BLE001
            continue
        out.append({
            "name": wf.get("name") or os.path.splitext(os.path.basename(f))[0],
            "file": os.path.basename(f), "shape": "task-dag",
            "description": wf.get("description") or "",
            "tags": wf.get("tags") or [],
        })
    return {"ok": True, "workflows": out, "count": len(out)}


if __name__ == "__main__":
    mcp.run()
