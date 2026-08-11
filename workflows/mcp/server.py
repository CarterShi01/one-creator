#!/usr/bin/env python3
"""oc-workflows MCP: workflow as tool.

Each workflow is exposed as its own tool, named after the workflow with the
template's top-level description, so a model routes by reading descriptions
instead of having a `workflow.py instantiate` shell hard-coded in a prompt.
The routing surface is the description: a model picks a workflow from the tool
list in one step, with no list-then-choose round trip.

  · run_workflow(name, inputs)  dispatch primitive and escape hatch, for
                                workflows that are not projected individually
  · list_workflows()            introspection over the catalog

The engine is reused from workflows/scripts/workflow.py through subprocess; the
board and routing stay native. This server binds only to the
info-interaction-officer profile, so the per-workflow tools never leak elsewhere.

Deployed over stdio as an internal MCP started by a Hermes profile — not an HTTP
service and not behind agentgateway.

Run: python3 workflows/mcp/server.py
"""
from __future__ import annotations

import os
import subprocess
import sys

ROOT = os.environ.get("OC_ROOT") or os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
WF_DIR = os.path.join(ROOT, "workflows")
WF_PY = os.path.join(WF_DIR, "scripts", "workflow.py")

try:
    import yaml
except ImportError:
    yaml = None


# ── Pure logic: unit-testable without the mcp package ───────────────────────
def _catalog():
    """Walk workflows/*.yaml into a catalog of Task-DAG templates."""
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
            "trigger": (wf.get("trigger") or {}).get("type", "manual"),  # cron|event|manual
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
    """Workflow name to a valid Python identifier, for a function __name__.

    The MCP tool keeps the original workflow name, where hyphens are legal."""
    s = "".join(ch if ch.isalnum() else "_" for ch in name)
    return s if s[:1].isalpha() or s[:1] == "_" else f"wf_{s}"


def _tool_description(c):
    """A per-workflow tool's description: the workflow description plus inputs."""
    desc = c["description"] or f"运行 workflow {c['name']}"
    if c["inputs"]:
        desc += f" · 入参 inputs: {{{', '.join(c['inputs'])}}}"
    return desc


def _tool_specs():
    """One tool spec per model-callable workflow; selftests assert this projection.

    Only workflows triggered by event or manual are projected. Cron-triggered
    workflows fire themselves and would only clutter the routing surface, so they
    stay visible through list_workflows and callable through run_workflow.
    """
    return [{"name": c["name"], "py_name": _sanitize(c["name"]),
             "description": _tool_description(c), "inputs": c["inputs"], "shape": c["shape"]}
            for c in _catalog() if c.get("trigger") != "cron"]


def _run_workflow_core(name, inputs=None, board=None):
    """Create one WorkItem and start its Hermes root graph."""
    c = _find(name)
    if not c:
        return {"error": f"未知 workflow『{name}』。先调 list_workflows 看可用的。"}
    path = os.path.join(WF_DIR, c["file"])
    sets = []
    for k, v in (inputs or {}).items():
        sets += ["--set", f"{k}={v}"]
    cmd = [sys.executable, WF_PY, "instantiate", path] + sets
    if board:
        cmd += ["--board", board]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    return {"ok": r.returncode == 0, "shape": "task-dag", "started": r.returncode == 0,
            "stdout": r.stdout.strip()[-2000:], "stderr": r.stderr.strip()[-1000:] if r.returncode else ""}


# ── MCP assembly: needs the mcp package, runs inside the container ──────────
def _make_workflow_tool(spec):
    """Build one typed tool from a spec: (inputs: dict=None, board: str=None),
    with the description as __doc__, delegating to _run_workflow_core."""
    name = spec["name"]

    def _tool(inputs: dict | None = None, board: str | None = None) -> dict:
        return _run_workflow_core(name, inputs, board)

    # __name__ must be unique: FastMCP builds its schema model from it. The
    # tool name and description are passed to add_tool explicitly.
    _tool.__name__ = spec["py_name"]
    _tool.__doc__ = spec["description"]
    return _tool


def build_mcp():
    """Assemble FastMCP: list_workflows, run_workflow, and one tool per workflow."""
    from mcp.server.fastmcp import FastMCP

    mcp = FastMCP("oc-workflows")

    @mcp.tool()
    async def list_workflows() -> dict:
        """List every workflow with its name, description, tags, inputs, and
        shape. Each workflow is also its own tool, callable by description."""
        return {"workflows": _catalog()}

    @mcp.tool()
    async def run_workflow(name: str, inputs: dict | None = None, board: str | None = None) -> dict:
        """Create a WorkItem by name and start its Hermes root graph."""
        return _run_workflow_core(name, inputs, board)

    # One typed tool per workflow, described by the template's description
    for spec in _tool_specs():
        mcp.add_tool(_make_workflow_tool(spec), name=spec["name"], description=spec["description"])

    return mcp


if __name__ == "__main__":
    build_mcp().run()   # stdio, started by a Hermes profile
