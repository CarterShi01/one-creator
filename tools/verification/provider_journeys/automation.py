#!/usr/bin/env python3
"""GJ02 — build a real Task DAG and execute its ready child through Prefect/Omnigent."""
from __future__ import annotations

import json
import sqlite3
import sys
import time
import urllib.parse
from pathlib import Path
from typing import Any

from .lib import (
    Harness, JourneyFailure, JourneySkip, REPO, deployed_omnigent_token,
    golden_placement, select_ready_omnigent_agent, wait_until,
)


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


def _usage(session: dict[str, Any]) -> tuple[int, float | None]:
    buckets = session.get("usage_by_model") or {}
    tokens = sum(int(row.get("total_tokens") or 0)
                 for row in buckets.values() if isinstance(row, dict))
    raw_cost = session.get("total_cost_usd")
    return tokens, float(raw_cost) if raw_cost is not None else None


def run(h: Harness) -> None:
    with h.journey("GJ02", "Kanboard DAG → Prefect attempt → Omnigent Session"):
        for name in ("check_work", "check_task_sessions", "check_task_automation",
                     "check_work_context", "check_runtime_provider",
                     "check_omnigent_auth_file"):
            h.check(name, lambda name=name: h.command(
                "gj02-" + name,
                [sys.executable, "-m", "oc_app.tests." + name], timeout=300,
            ).stdout[-500:])

        if not h.full:
            h.check("real paid DAG phase", lambda: (_ for _ in ()).throw(
                JourneySkip("contract mode stops before paid Task execution")
            ), required=False)
            return

        project = h.env.get(
            "OC_GOLDEN_AUTOMATION_PROJECT", "oc-paid-e2e-20260830"
        ).strip()
        placement, placement_config = golden_placement(h.env)
        storage = Path(h.env.get(
            "OC_STORAGE_ROOT", str(Path.home() / ".local/share/one-creator/storage")
        ))
        database = storage / "state" / "oc.db"
        omnigent_token = deployed_omnigent_token(h.env)
        omni_base = h.env.get(
            "OC_GOLDEN_OMNIGENT_URL", "http://127.0.0.1:6767"
        ).rstrip("/")
        prefect_base = h.env.get("OC_GOLDEN_PREFECT_URL", "").strip().rstrip("/")

        def omni(method: str, path: str, body: dict[str, Any] | None = None,
                 expected: tuple[int, ...] = (200,)) -> Any:
            return h.http(method, omni_base + path, body, token=omnigent_token,
                          expected=expected, timeout=60)[1]

        def control(method: str, path: str, body: dict[str, Any] | None = None,
                    expected: tuple[int, ...] = (200,)) -> Any:
            return h.http(method, h.app_base + path, body, expected=expected,
                          timeout=60)[1]

        def prefect_flow_run(flow_ref: str) -> dict[str, Any]:
            if prefect_base:
                return h.http(
                    "GET", prefect_base + "/flow_runs/" + flow_ref,
                    token="", timeout=30,
                )[1]
            code = (
                "import sys,urllib.parse,urllib.request;"
                "url='http://oc-prefect:4200/api/flow_runs/' + "
                "urllib.parse.quote(sys.argv[1],safe='');"
                "print(urllib.request.urlopen(url,timeout=30).read().decode())"
            )
            result = h.command(
                "gj02-prefect-flow", [
                    "docker", "exec", "oc-work-automation", "python", "-c", code, flow_ref,
                ], timeout=60,
            )
            document = json.loads(result.stdout)
            if not isinstance(document, dict):
                raise JourneyFailure("Prefect Flow Run response is not an object")
            return document

        agents_doc = h.check("automation can resolve a registered Omnigent Agent",
                             lambda: omni("GET", "/v1/agents"))
        agents = agents_doc.get("data") or agents_doc.get("agents") or []
        hosts_doc = h.check("automation placement Host is online", lambda: omni(
            "GET", "/v1/hosts"
        ))
        agent, _host = select_ready_omnigent_agent(
            agents, hosts_doc.get("hosts") or [],
            host_ref=placement_config["provider_host_ref"],
            requested_name=h.env.get("OC_GOLDEN_OMNIGENT_AGENT", "").strip(),
        )
        agent_id = str(agent["id"])

        marker = "OC-AUTOMATION-DAG-" + h.run_id
        blocker_id = ""
        automatic_id = ""
        dependency_removed = False
        context_ref = ""
        context_etag = ""
        lane_ref = "golden-" + h.run_id.lower()
        lane_revision = 0
        policy_revision = 0
        policy_before: dict[str, Any] | None = None
        cleanup: list[dict[str, str]] = []
        control_cleanup: list[dict[str, str]] = []

        try:
            policy_before = h.check("read the dedicated Project automation policy", lambda:
                control("GET", "/v1/automation/project?" + urllib.parse.urlencode({
                    "project": project,
                })))
            prior_policy = (policy_before.get("policy")
                            if policy_before.get("configured") else None)
            lane_created = h.check("create a disposable Automation Lane", lambda:
                control("POST", "/v1/automation/lanes", {
                    "lane_ref": lane_ref,
                    "name": "Golden paid lane " + h.run_id,
                    "agent_ref": "agent://" + agent_id,
                    "placement_selector": placement,
                    "max_concurrency": 1,
                    "allowed_projects": [project],
                    "status": "enabled",
                }, expected=(201,)))
            lane_revision = int((lane_created.get("lane") or {}).get("revision") or 0)
            h.require(lane_revision > 0, "Automation Lane has no revision")

            probe = h.check("Automation Lane resolves its Agent and online Host", lambda:
                control("GET", "/v1/automation/lane/probe?" + urllib.parse.urlencode({
                    "lane_ref": lane_ref,
                })))
            h.require(probe.get("ready") is True,
                      "disposable Automation Lane is not ready")

            policy_body: dict[str, Any] = {
                "project": project,
                "enabled": True,
                "default_lane_ref": lane_ref,
                "allowed_lane_refs": [lane_ref],
                "max_concurrency": 1,
            }
            if isinstance(prior_policy, dict):
                policy_body["expected_revision"] = int(prior_policy["revision"])
            policy_enabled = h.check("enable the Project through its Automation Lane", lambda:
                control("POST", "/v1/automation/project", policy_body))
            policy_revision = int((policy_enabled.get("policy") or {}).get("revision") or 0)
            h.require(policy_revision > 0, "Project automation policy has no revision")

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
                        "Open the server-selected Task execution Role, list this Task's "
                        "context, read notes.md, and reply with the response_marker value "
                        "exactly and nothing else."
                    ),
                    "dependencies": [blocker_id],
                    "execution_mode": "automatic",
                    "lane_ref": lane_ref,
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
            h.require((task.get("execution") or {}).get("lane_ref") == lane_ref,
                      "automatic Task did not retain its Automation Lane")

            context_document = h.check("write the answer only into Task Context", lambda: h.mcp(
                "work/root-task-execution/append-notes", {
                    "subject_ref": task_ref,
                    "body": (
                        "# Golden automation context\n\n"
                        f"response_marker: {marker}\n"
                    ),
                }, write=True))
            context_etag = str(context_document.get("etag") or "")
            h.require(context_document.get("ref") == context_ref + "/notes.md" and context_etag,
                      "Task Context write returned an invalid ref or etag")
            context_listing = h.check("Task Context list discloses metadata without body", lambda:
                h.mcp("work/root-task-execution/list-context", {"subject_ref": task_ref}))
            entries = context_listing.get("entries") or []
            notes = next((entry for entry in entries if entry.get("name") == "notes.md"), None)
            h.require(notes is not None and "content" not in notes,
                      "Task Context list leaked content or lost notes.md")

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
            if attempt.get("lane_ref") != lane_ref or int(attempt.get("lane_revision") or 0) <= 0:
                raise JourneyFailure("attempt lacks its immutable Automation Lane snapshot")

            with sqlite3.connect(database) as connection:
                row = connection.execute(
                    "SELECT provider_session_ref,provider_agent_ref,doc FROM task_session_binding "
                    "WHERE binding_id=?", (binding_id,),
                ).fetchone()
            if row is None:
                raise JourneyFailure("Task Session binding is missing from the durable join")
            session_id, bound_agent = str(row[0]), str(row[1] or "")
            binding = json.loads(str(row[2]))
            if binding.get("origin") != "automation" or binding.get("lane_ref") != lane_ref:
                raise JourneyFailure("Task Session binding lost its automation Lane origin")

            quoted = urllib.parse.quote(session_id, safe="")
            session = h.check("Omnigent Session returns the exact paid result", lambda:
                omni("GET", f"/v1/sessions/{quoted}"
                     "?include_items=true&include_liveness=true&refresh_state=true"))
            tokens, cost = _usage(session)
            if session.get("status") != "idle" or _assistant_text(session) != marker:
                raise JourneyFailure("Omnigent Session lacks the exact terminal marker")
            if tokens <= 0:
                raise JourneyFailure("metered Session has no nonzero token evidence")
            if bound_agent != agent_id or str(session.get("agent_id") or "") != agent_id:
                raise JourneyFailure("Task binding drifted to a different Agent")

            selected_context = h.check("completed Task Context remains selectively readable", lambda:
                h.mcp("work/root-task-execution/read-context", {
                    "subject_ref": task_ref, "ref": context_ref + "/notes.md",
                }))
            if selected_context.get("etag") != context_etag or marker not in str(
                    selected_context.get("content") or ""):
                raise JourneyFailure("Task Context changed during automatic execution")

            prefect = h.check("Prefect Flow Run is completed", lambda:
                prefect_flow_run(flow_ref))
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
                        "lane_ref": lane_ref,
                        "lane_revision": attempt.get("lane_revision"),
                        "binding_origin": binding.get("origin"),
                        "context_ref": context_ref,
                        "context_etag": context_etag,
                        "total_tokens": tokens,
                        "total_cost_usd": cost,
                        "complete_pricing": cost is not None,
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
            if policy_revision and policy_before is not None:
                try:
                    prior = (policy_before.get("policy")
                             if policy_before.get("configured") else None)
                    restore: dict[str, Any] = {
                        "project": project,
                        "enabled": bool((prior or {}).get("enabled", False)),
                        "default_lane_ref": (prior or {}).get("default_lane_ref"),
                        "allowed_lane_refs": list((prior or {}).get("allowed_lane_refs") or []),
                        "max_concurrency": int((prior or {}).get("max_concurrency") or 1),
                        "expected_revision": policy_revision,
                    }
                    restored = control("POST", "/v1/automation/project", restore)
                    control_cleanup.append({
                        "project_policy": project,
                        "status": "restored" if prior else "disabled",
                        "revision": str((restored.get("policy") or {}).get("revision") or ""),
                    })
                except Exception:
                    control_cleanup.append({"project_policy": project, "status": "retained"})
            if lane_revision:
                try:
                    disabled = control("POST", "/v1/automation/lanes/update", {
                        "lane_ref": lane_ref,
                        "expected_revision": lane_revision,
                        "status": "disabled",
                    })
                    control_cleanup.append({
                        "automation_lane": lane_ref,
                        "status": str((disabled.get("lane") or {}).get("status") or "unknown"),
                    })
                except Exception:
                    control_cleanup.append({"automation_lane": lane_ref, "status": "retained"})
            if h._journey is not None:
                h._journey["cleanup"] = {
                    "dependency_removed": dependency_removed,
                    "tasks": cleanup,
                    "automation_control": control_cleanup,
                }
