#!/usr/bin/env python3
"""GJ02 — build a real Task DAG and execute its ready child through Prefect/Omnigent."""
from __future__ import annotations

import json
import os
import sqlite3
import time
import urllib.parse
from pathlib import Path
from typing import Any

from .lib import Harness, JourneyFailure, JourneySkip, REPO, wait_until


def _token(path: Path, server_url: str) -> str:
    raw = path.read_text(encoding="utf-8").strip()
    try:
        data = json.loads(raw)
    except (json.JSONDecodeError, AttributeError):
        return raw
    if not isinstance(data, dict):
        return ""
    if data.get("access_token"):
        return str(data["access_token"])
    entry = data.get(server_url.rstrip("/"))
    if not isinstance(entry, dict) and len(data) == 1:
        entry = next(iter(data.values()))
    return str(entry.get("token") or "") if isinstance(entry, dict) else ""


def _assistant_text(session: dict[str, Any]) -> str:
    answers: list[str] = []
    for item in session.get("items") or []:
        data = item.get("data") if isinstance(item, dict) else None
        if not isinstance(data, dict) or data.get("role") != "assistant":
            continue
        text = "".join(
            str(part.get("text") or "") for part in data.get("content") or []
            if isinstance(part, dict) and part.get("type") in {"text", "output_text"}
        ).strip()
        if text:
            answers.append(text)
    return answers[-1] if answers else ""


def _usage(session: dict[str, Any]) -> tuple[int, float]:
    buckets = session.get("usage_by_model") or {}
    tokens = sum(int(row.get("total_tokens") or 0)
                 for row in buckets.values() if isinstance(row, dict))
    return tokens, float(session.get("total_cost_usd") or 0)


def run(h: Harness) -> None:
    with h.journey("GJ02", "Kanboard DAG → Prefect attempt → Omnigent Session"):
        for name in ("check_work", "check_task_sessions", "check_task_automation",
                     "check_work_context", "check_runtime_provider",
                     "check_omnigent_auth_file"):
            h.check(name, lambda name=name: h.command(
                "gj02-" + name,
                [str(REPO / ".venv/bin/python"), "-m", "oc_app.tests." + name], timeout=300,
            ).stdout[-500:])

        if not h.full:
            h.check("real paid DAG phase", lambda: (_ for _ in ()).throw(
                JourneySkip("contract mode stops before paid Task execution")
            ), required=False)
            return

        project = os.environ.get(
            "OC_GOLDEN_AUTOMATION_PROJECT", "oc-paid-e2e-20260830"
        ).strip()
        placement = os.environ.get("OC_GOLDEN_AUTOMATION_PLACEMENT", "local-paid").strip()
        storage = Path(h.env.get(
            "OC_STORAGE_ROOT", str(Path.home() / ".local/share/one-creator/storage")
        ))
        database = storage / "state" / "oc.db"
        token_file = storage / "providers" / "omnigent" / "auth" / "auth_tokens.json"
        auth_server_url = "http://omnigent-server:8000"
        omnigent_token = _token(token_file, auth_server_url)
        if not omnigent_token:
            raise JourneyFailure("Omnigent API token is missing")
        omni_base = os.environ.get(
            "OC_GOLDEN_OMNIGENT_URL", "http://127.0.0.1:6767"
        ).rstrip("/")
        prefect_base = os.environ.get(
            "OC_GOLDEN_PREFECT_URL", "http://127.0.0.1:4200/api"
        ).rstrip("/")

        def omni(method: str, path: str, body: dict[str, Any] | None = None,
                 expected: tuple[int, ...] = (200,)) -> Any:
            return h.http(method, omni_base + path, body, token=omnigent_token,
                          expected=expected, timeout=60)[1]

        agents_doc = h.check("automation can resolve a registered Omnigent Agent",
                             lambda: omni("GET", "/v1/agents"))
        agents = agents_doc.get("data") or agents_doc.get("agents") or []
        wanted = os.environ.get("OC_GOLDEN_OMNIGENT_AGENT", "codex-native-ui")
        agent = next((row for row in agents if row.get("name") == wanted), None)
        if not isinstance(agent, dict) or not agent.get("id"):
            raise JourneyFailure(f"registered Agent is unavailable: {wanted}")
        agent_id = str(agent["id"])

        marker = "OC-AUTOMATION-DAG-" + h.run_id
        blocker_id = ""
        automatic_id = ""
        dependency_removed = False
        context_ref = ""
        context_etag = ""
        cleanup: list[dict[str, str]] = []

        try:
            blocker = h.check("create the manual dependency Task", lambda: h.mcp(
                "work/create-task", {
                    "project": project,
                    "title": "Golden dependency " + h.run_id,
                    "description": "Dependency gate for the paid automation regression.",
                    "execution_mode": "manual",
                    "idempotency_key": "golden-dependency-" + h.run_id,
                }, write=True))
            blocker_id = str((blocker.get("task") or {}).get("id") or "")
            h.require(blocker_id, "dependency Task has no id")

            automatic = h.check("create an automatic Task behind the dependency", lambda: h.mcp(
                "work/create-task", {
                    "project": project,
                    "title": "Golden automatic " + h.run_id,
                    "description": (
                        "Open the work/context Role, list this Task's context, read brief.md, "
                        "and reply with the response_marker value exactly and nothing else."
                    ),
                    "dependencies": [blocker_id],
                    "execution_mode": "automatic",
                    "hand_ref": "omnigent-agent://" + agent_id,
                    "host_selector": placement,
                    "idempotency_key": "golden-automatic-" + h.run_id,
                }, write=True))
            task = automatic.get("task") or {}
            automatic_id = str(task.get("id") or "")
            h.require(automatic_id, "automatic Task has no id")
            task_ref = str(task.get("ref") or "")
            context_ref = str(task.get("context_ref") or "")
            h.require(context_ref == task_ref + "/context",
                      "automatic Task does not expose its derived Context ref")
            h.require(task.get("status") == "todo",
                      f"dependent automatic Task should be todo, got {task.get('status')}")

            context_document = h.check("write the answer only into Task Context", lambda: h.mcp(
                "work/context/write", {
                    "subject_ref": task_ref,
                    "ref": "brief.md",
                    "body": (
                        "# Golden automation context\n\n"
                        f"response_marker: {marker}\n"
                    ),
                }, write=True))
            context_etag = str(context_document.get("etag") or "")
            h.require(context_document.get("ref") == context_ref + "/brief.md" and context_etag,
                      "Task Context write returned an invalid ref or etag")
            context_listing = h.check("Task Context list discloses metadata without body", lambda:
                h.mcp("work/context/list", {"subject_ref": task_ref}))
            entries = context_listing.get("entries") or []
            h.require(len(entries) == 1 and entries[0].get("name") == "brief.md"
                      and "content" not in entries[0],
                      "Task Context list leaked content or lost brief.md")

            def prove_not_dispatched() -> dict[str, Any]:
                time.sleep(20)
                current = h.mcp("work/get-task", {
                    "project": project, "task_id": automatic_id,
                })
                attempts = h.mcp("work/task-attempts", {
                    "project": project, "task_id": automatic_id,
                })
                if current.get("status") != "todo" or int(attempts.get("count") or 0) != 0:
                    raise JourneyFailure("blocked dependency was dispatched")
                return {"task_id": automatic_id, "status": "todo", "attempts": 0}

            h.check("Prefect does not dispatch while the dependency is incomplete",
                    prove_not_dispatched)

            h.check("complete the dependency and derive child ready", lambda: h.mcp(
                "work/move-task", {
                    "project": project, "task_id": blocker_id, "status": "done",
                }, write=True))

            def terminal_task() -> dict[str, Any] | None:
                current = h.mcp("work/get-task", {
                    "project": project, "task_id": automatic_id,
                })
                if current.get("status") == "blocked":
                    raise JourneyFailure("automatic Task entered blocked state")
                return current if current.get("status") == "done" else None

            completed = h.check("ready Task reaches Kanboard done through Prefect", lambda:
                wait_until(terminal_task, timeout=1200, interval=3,
                           description="automatic Task done"))

            attempts = h.check("Task exposes its Prefect/Session attempt join", lambda: h.mcp(
                "work/task-attempts", {
                    "project": project, "task_id": automatic_id,
                }))
            rows = attempts.get("attempts") or []
            if len(rows) != 1:
                raise JourneyFailure(f"expected one attempt, got {len(rows)}")
            attempt = rows[0]
            flow_ref = str(attempt.get("prefect_flow_run_ref") or "")
            binding_id = str(attempt.get("task_session_binding_id") or "")
            if not flow_ref or not binding_id:
                raise JourneyFailure("attempt is missing Prefect or Task Session reference")

            with sqlite3.connect(database) as connection:
                row = connection.execute(
                    "SELECT provider_session_ref,provider_agent_ref FROM task_session_binding "
                    "WHERE binding_id=?", (binding_id,),
                ).fetchone()
            if row is None:
                raise JourneyFailure("Task Session binding is missing from the durable join")
            session_id, bound_agent = str(row[0]), str(row[1] or "")

            quoted = urllib.parse.quote(session_id, safe="")
            session = h.check("Omnigent Session returns the exact paid result", lambda:
                omni("GET", f"/v1/sessions/{quoted}"
                     "?include_items=true&include_liveness=true&refresh_state=true"))
            tokens, cost = _usage(session)
            if session.get("status") != "idle" or _assistant_text(session) != marker:
                raise JourneyFailure("Omnigent Session lacks the exact terminal marker")
            if tokens <= 0 or cost <= 0:
                raise JourneyFailure("paid Session has no nonzero token/cost evidence")
            if bound_agent != agent_id or str(session.get("agent_id") or "") != agent_id:
                raise JourneyFailure("Task binding drifted to a different Agent")

            selected_context = h.check("completed Task Context remains selectively readable", lambda:
                h.mcp("work/context/read", {
                    "subject_ref": task_ref, "ref": context_ref + "/brief.md",
                }))
            if selected_context.get("etag") != context_etag or marker not in str(
                    selected_context.get("content") or ""):
                raise JourneyFailure("Task Context changed during automatic execution")

            prefect = h.check("Prefect Flow Run is completed", lambda:
                h.http("GET", prefect_base + "/flow_runs/" + flow_ref, token="",
                       timeout=30)[1])
            state_type = str(((prefect.get("state") or {}).get("type") or "")).upper()
            if state_type != "COMPLETED":
                raise JourneyFailure(f"Prefect state is {state_type or 'missing'}")

            h.check("DAG, Task, Flow and Session evidence closes without shadow state",
                    lambda: {
                        "project": project,
                        "dependency_task_id": blocker_id,
                        "automatic_task_id": automatic_id,
                        "task_status": completed.get("status"),
                        "prefect_flow_run_ref": flow_ref,
                        "prefect_state": state_type,
                        "session_ref": session_id,
                        "agent_ref": agent_id,
                        "context_ref": context_ref,
                        "context_etag": context_etag,
                        "total_tokens": tokens,
                        "total_cost_usd": cost,
                        "output_verified": True,
                    })
        finally:
            if automatic_id and blocker_id:
                try:
                    h.mcp("work/remove-dependency", {
                        "project": project, "task_id": automatic_id,
                        "depends_on": blocker_id,
                    }, write=True)
                    dependency_removed = True
                except Exception:
                    pass
            for task_id in (automatic_id, blocker_id):
                if not task_id:
                    continue
                try:
                    h.mcp("work/archive-task", {
                        "project": project, "task_id": task_id,
                    }, write=True)
                    cleanup.append({"task_id": task_id, "status": "archived"})
                except Exception:
                    cleanup.append({"task_id": task_id, "status": "retained"})
            if h._journey is not None:
                h._journey["cleanup"] = {
                    "dependency_removed": dependency_removed,
                    "tasks": cleanup,
                }
