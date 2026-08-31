"""Allowlisted MCP adapter over SkillOpt-Sleep.

The adapter intentionally omits ``adopt`` and ``auto-adopt``. SkillOpt owns
optimization, gating, staging, and the physical cron entry; Team owns evidence
admission and the human decision that follows.
"""

from __future__ import annotations

import json
import os
import shlex
import subprocess
import sys
from pathlib import Path

import anyio
from mcp import types
from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server


_BASE_PROPERTIES = {
    "project": {"type": "string", "minLength": 1},
    "target_skill_path": {"type": "string", "minLength": 1},
    "tasks_file": {"type": ["string", "null"]},
    "backend": {"type": "string", "enum": [
        "mock", "claude", "codex", "copilot", "cursor", "pi",
        "opencode", "handoff", "azure_openai",
    ]},
    "model": {"type": "string"},
    "max_tasks": {"type": "integer", "minimum": 1, "maximum": 200},
    "edit_budget": {"type": "integer", "minimum": 1, "maximum": 32},
}


def _tool(name: str, description: str, required: list[str], extra: dict | None = None) -> types.Tool:
    properties = dict(_BASE_PROPERTIES)
    properties.update(extra or {})
    return types.Tool(
        name=name,
        description=description,
        inputSchema={
            "type": "object", "properties": properties,
            "required": required, "additionalProperties": False,
        },
    )


TOOLS = [
    _tool("evolve_skill", "Gate and stage one Team Skill; never adopt it.",
          ["project", "target_skill_path", "backend", "max_tasks", "edit_budget"],
          {"dry_run": {"type": "boolean"}}),
    _tool("skill_history", "Read staged SkillOpt runs from one provider workspace.",
          ["project"], {"limit": {"type": "integer", "minimum": 1, "maximum": 100}}),
    _tool("schedule_skill", "Install a daily SkillOpt-owned cron entry; never auto-adopt.",
          ["project", "target_skill_path", "backend", "max_tasks", "edit_budget", "hour", "minute"],
          {"hour": {"type": "integer", "minimum": 0, "maximum": 23},
           "minute": {"type": "integer", "minimum": 0, "maximum": 59}}),
    _tool("unschedule_skill", "Remove the SkillOpt-owned cron entry for one workspace.",
          ["project"]),
]


def _absolute(value: object, label: str, *, directory: bool = False) -> Path:
    text = str(value or "")
    if not text or any(ord(ch) < 32 or ord(ch) == 127 for ch in text):
        raise ValueError(f"invalid {label}")
    path = Path(text).expanduser()
    if not path.is_absolute():
        raise ValueError(f"{label} must be absolute")
    path = path.resolve()
    if directory and not path.is_dir():
        raise ValueError(f"{label} does not exist")
    return path


def _validated(args: dict) -> tuple[Path, Path | None, Path | None]:
    project = _absolute(args.get("project"), "project", directory=True)
    target = None
    if args.get("target_skill_path"):
        target = _absolute(args["target_skill_path"], "target_skill_path")
        try:
            target.relative_to(project)
        except ValueError as exc:
            raise ValueError("target_skill_path must be inside project") from exc
        if not target.is_file():
            raise ValueError("target_skill_path does not exist")
    tasks = None
    if args.get("tasks_file"):
        tasks = _absolute(args["tasks_file"], "tasks_file")
        if not tasks.is_file():
            raise ValueError("tasks_file does not exist")
        value = json.loads(tasks.read_text(encoding="utf-8"))
        if not isinstance(value, dict) or value.get("reviewed") is not True:
            raise ValueError("tasks_file must be an OC-reviewed SkillOpt taskset")
    return project, target, tasks


def _run_cli(args: dict) -> dict:
    project, target, tasks = _validated(args)
    action = "dry-run" if args.get("dry_run") is True else "run"
    command = [sys.executable, "-m", "skillopt_sleep", action,
               "--project", os.fspath(project), "--scope", "invoked",
               "--backend", str(args.get("backend") or "mock"),
               "--max-tasks", str(int(args.get("max_tasks") or 40)),
               "--edit-budget", str(int(args.get("edit_budget") or 4)), "--json"]
    if target:
        command += ["--target-skill-path", os.fspath(target)]
    if tasks:
        command += ["--tasks-file", os.fspath(tasks)]
    if args.get("model"):
        command += ["--model", str(args["model"])]
    proc = subprocess.run(command, cwd=project, capture_output=True, text=True, timeout=3600)
    try:
        payload = json.loads(proc.stdout or "{}")
    except json.JSONDecodeError:
        payload = {}
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "SkillOpt-Sleep failed").strip()
        raise RuntimeError(detail[-4000:])
    if not isinstance(payload, dict):
        raise RuntimeError("SkillOpt-Sleep returned no JSON object")
    return _public_cli_report(payload)


def _public_cli_report(payload: dict) -> dict:
    keys = (
        "night", "accepted", "gate_action", "no_edits_reason", "baseline",
        "candidate", "n_tasks", "n_sessions", "n_accepted_edits",
        "n_rejected_edits", "edits", "rejected_edits", "gate_no_regression",
        "gate_trials", "skill_groups", "notes", "staged_skills", "adopted",
        "tasks_reviewed",
    )
    out = {key: payload[key] for key in keys if key in payload}
    staging = str(payload.get("staging_dir") or "")
    out["stage_id"] = Path(staging).name if staging else ""
    out["status"] = "candidate" if out.get("accepted") else "no_change"
    return out


def _proposal(staging: Path, manifest: dict) -> str:
    candidates: list[str] = []
    for row in manifest.get("skills") or []:
        if isinstance(row, dict) and isinstance(row.get("proposed_file"), str):
            candidates.append(row["proposed_file"])
    legacy = manifest.get("legacy") or {}
    if isinstance(legacy, dict) and isinstance(legacy.get("skill"), dict):
        proposed = legacy["skill"].get("proposed_file")
        if isinstance(proposed, str):
            candidates.append(proposed)
    if manifest.get("has_managed_skill") is True:
        candidates.append("proposed_SKILL.md")
    for name in candidates:
        path = staging / Path(name).name
        if path.is_file() and not path.is_symlink() and path.stat().st_size <= 512_000:
            return path.read_text(encoding="utf-8")
    return ""


def _history(args: dict) -> dict:
    project, _target, _tasks = _validated(args)
    limit = max(1, min(100, int(args.get("limit") or 30)))
    root = project / ".skillopt-sleep" / "staging"
    rows = []
    if root.is_dir():
        for staging in sorted((p for p in root.iterdir() if p.is_dir()), reverse=True)[:limit]:
            try:
                report = json.loads((staging / "report.json").read_text(encoding="utf-8"))
                manifest = json.loads((staging / "manifest.json").read_text(encoding="utf-8"))
            except (OSError, UnicodeError, json.JSONDecodeError):
                continue
            if not isinstance(report, dict) or not isinstance(manifest, dict):
                continue
            accepted = report.get("accepted") is True
            rows.append({
                "stage_id": staging.name,
                "night": report.get("night"),
                "started_at": report.get("started_at"),
                "ended_at": report.get("ended_at"),
                "status": "candidate" if accepted else "no_change",
                "accepted": accepted,
                "gate_action": report.get("gate_action"),
                "baseline": report.get("baseline_score"),
                "candidate": report.get("candidate_score"),
                "n_tasks": report.get("n_tasks"),
                "n_sessions": report.get("n_sessions"),
                "edits": report.get("edits") or [],
                "notes": report.get("notes") or [],
                "proposal": _proposal(staging, manifest) if accepted else "",
            })
    return {"runs": rows, "count": len(rows)}


def _schedule(args: dict) -> dict:
    project, target, tasks = _validated(args)
    from skillopt_sleep.scheduler import schedule

    extra = ["--target-skill-path", os.fspath(target),
             "--max-tasks", str(int(args.get("max_tasks") or 40)),
             "--edit-budget", str(int(args.get("edit_budget") or 4)), "--json"]
    if tasks:
        extra += ["--tasks-file", os.fspath(tasks)]
    if args.get("model"):
        extra += ["--model", str(args["model"])]
    hour, minute = int(args["hour"]), int(args["minute"])
    installed, message = schedule(
        os.fspath(project), backend=str(args.get("backend") or "mock"),
        hour=hour, minute=minute, extra=shlex.join(extra), python=sys.executable,
    )
    return {"installed": installed, "schedule": f"daily {hour:02d}:{minute:02d}",
            "detail": "installed" if installed else message[-1000:]}


def _unschedule(args: dict) -> dict:
    project, _target, _tasks = _validated(args)
    from skillopt_sleep.scheduler import unschedule

    removed, message = unschedule(os.fspath(project))
    return {"removed": removed, "detail": "removed" if removed else message[-1000:]}


def _dispatch(name: str, args: object) -> dict:
    if not isinstance(args, dict):
        raise ValueError("arguments must be an object")
    if name == "evolve_skill":
        return _run_cli(args)
    if name == "skill_history":
        return _history(args)
    if name == "schedule_skill":
        return _schedule(args)
    if name == "unschedule_skill":
        return _unschedule(args)
    raise ValueError("unknown tool")


async def _list_tools(_context, _params) -> types.ListToolsResult:
    return types.ListToolsResult(tools=TOOLS)


async def _call_tool(_context, params: types.CallToolRequestParams) -> types.CallToolResult:
    try:
        payload = await anyio.to_thread.run_sync(
            lambda: _dispatch(params.name, params.arguments or {})
        )
        return types.CallToolResult(
            content=[types.TextContent(text=json.dumps(payload, ensure_ascii=False))],
            structuredContent=payload,
        )
    except Exception as exc:
        payload = {"error": type(exc).__name__, "detail": str(exc)}
        return types.CallToolResult(
            content=[types.TextContent(text=json.dumps(payload, ensure_ascii=False))],
            structuredContent=payload, isError=True,
        )


async def serve() -> None:
    server = Server(
        "oc-skillopt-sleep", version="1",
        instructions="Stage-only Team Skill evolution. Adoption is not exposed.",
        on_list_tools=_list_tools, on_call_tool=_call_tool,
    )
    async with stdio_server() as streams:
        await server.run(streams[0], streams[1], server.create_initialization_options())


def main() -> int:
    anyio.run(serve)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
