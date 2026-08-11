#!/usr/bin/env python3
"""workflow-ops MCP: the workflow-builder's tool layer, mirroring team-ops.

Wraps the engine's existing subcommands (list/show/validate/instantiate) as
typed tools so workflow-builder manages workflows by calling functions instead
of reconstructing bash from prose. Tool descriptions are its routing surface.

Glue only: this wraps the engine and never reimplements workflow parsing,
validation, or execution. Authoring a new workflow means editing
`workflows/*.yaml` directly; these tools support that loop with list, show,
validate, and dry-run.

The symmetry:
  · team-builder + team-ops                 manage the team
  · workflow-builder + workflow-ops         manage workflows
  · info-interaction-officer + oc-workflows run workflows

Run (started over stdio by a profile): python3 workflows/mcp/ops_server.py
Register it in the workflow-builder profile's mcp_servers.
"""
from __future__ import annotations

import json
import os
import subprocess

from mcp.server.fastmcp import FastMCP

# Three levels up from this file is the repo root.
ROOT = os.environ.get("OC_ROOT") or os.path.dirname(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
WF_DIR = os.path.join(ROOT, "workflows")
WF_PY = os.path.join(WF_DIR, "scripts", "workflow.py")

mcp = FastMCP("workflow-ops")


def _run(args, timeout=120):
    """Run one workflow.py subcommand and return a structured result.

    Never raises — failures come back as {ok: false, ...}."""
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


def _resolve(name):
    """Resolve a workflow name or filename to a path under workflows/, else None."""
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
    """List every workflow with its validation state. Read this before answering
    what workflows exist — never answer from memory.

    Returns one row per workflow: name, version, step count, trigger, validation.
    Source: workflows/*.yaml, through the engine's list subcommand.
    """
    return _run(["list"])


@mcp.tool()
def wf_show(name: str) -> dict:
    """Preview the WorkItem and root graph a workflow would create. Writes nothing.

    name: the workflow's top-level name, or its filename. Use wf_list to find it.
    """
    path = _resolve(name)
    if not path:
        return {"ok": False, "error": f"找不到 workflow『{name}』。先 wf_list 看可用名。"}
    return _run(["show", path])


@mcp.tool()
def wf_validate(name: str = "") -> dict:
    """Validate a workflow's references into the roster. Any role or skill drift
    is an error, so editing the roster cannot silently break a workflow.

    name: empty validates all; a name validates that one.
    Run this after adding or changing any workflow — it is the hard gate.
    """
    if not name:
        return _run(["validate", "--all"])
    path = _resolve(name)
    if not path:
        return {"ok": False, "error": f"找不到 workflow『{name}』。先 wf_list 看可用名。"}
    return _run(["validate", path])


@mcp.tool()
def wf_run(name: str, inputs: dict | None = None, dry: bool = True) -> dict:
    """Trial-run a workflow to verify behaviour after editing it.

    name: workflow name or filename.
    inputs: parameter dict, passed as --set k=v.
    dry: True (default) previews the WorkItem and root graph; False creates the
         WorkItem and instantiates the Hermes Cards.
    """
    path = _resolve(name)
    if not path:
        return {"ok": False, "error": f"找不到 workflow『{name}』。先 wf_list 看可用名。"}
    sets = []
    for k, v in (inputs or {}).items():
        sets += ["--set", f"{k}={v}"]
    if dry:
        return _run(["show", path] + sets)
    return _run(["instantiate", path] + sets)


@mcp.tool()
def wf_catalog_json() -> dict:
    """Machine-readable catalog as JSON, for programmatic inventory and diffing.

    Same source as wf_list, which renders a table for people to read.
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
