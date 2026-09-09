#!/usr/bin/env python3
"""GJ01 — one manual Task uses two Sessions owned by one registered Agent."""
from __future__ import annotations

import shutil
import urllib.parse
from pathlib import Path
import sys
from typing import Any

from .lib import (
    Harness, JourneyFailure, JourneySkip, REPO, deployed_omnigent_token,
    golden_placement, select_ready_omnigent_agent, wait_until,
)


def _assistant_texts(session: dict[str, Any]) -> list[str]:
    result: list[str] = []
    for item in session.get("items") or []:
        data = item.get("data") if isinstance(item, dict) else None
        if not isinstance(data, dict) or data.get("role") != "assistant":
            continue
        text = "".join(
            str(part.get("text") or "")
            for part in data.get("content") or []
            if isinstance(part, dict) and part.get("type") in {"text", "output_text"}
        ).strip()
        if text:
            result.append(text)
    return result


def _usage(session: dict[str, Any]) -> tuple[int, float | None]:
    buckets = session.get("usage_by_model") or {}
    tokens = sum(
        int(bucket.get("total_tokens") or 0)
        for bucket in buckets.values()
        if isinstance(bucket, dict)
    )
    raw_cost = session.get("total_cost_usd")
    return tokens, float(raw_cost) if raw_cost is not None else None


def run(h: Harness) -> None:
    with h.journey("GJ01", "Omnigent Workbench: Agent × multiple human Sessions"):
        h.check("Omnigent provider and Session contracts", lambda: (
            h.command("gj01-runtime-provider", [sys.executable, "-m",
                      "oc_app.tests.check_runtime_provider"], timeout=300).stdout[-500:],
            h.command("gj01-task-session-contract", [sys.executable, "-m",
                      "oc_app.tests.check_task_sessions"], timeout=300).stdout[-500:],
            h.command("gj01-task-context-contract", [sys.executable, "-m",
                      "oc_app.tests.check_work_context"], timeout=300).stdout[-500:],
        ))
        project_playwright = (
            REPO / "cockpit" / "web" / "node_modules" / ".bin" / "playwright"
        )
        # The system-wide `playwright` package is only the browser utility CLI
        # on some developer hosts and has no `test` command.  Prefer this
        # workspace's @playwright/test binary whenever dependencies are present.
        playwright = (
            str(project_playwright)
            if project_playwright.is_file()
            else (shutil.which("playwright") or str(project_playwright))
        )
        h.check("Cockpit embeds the direct Omnigent Workbench and deep-links Sessions", lambda: (
            h.command("gj01-workbench-browser", [playwright, "test", "--config",
                      "playwright.ui-contract.config.ts", "ui-contract/runtime-workbench.spec.ts"], cwd=REPO / "cockpit/web",
                      timeout=1200).stdout[-500:]
        ))

        if not h.full:
            h.check("real paid multi-Session phase", lambda: (_ for _ in ()).throw(
                JourneySkip("contract mode stops before metered Omnigent turns")
            ), required=False)
            return

        omnigent_token = deployed_omnigent_token(h.env)
        base = h.env.get("OC_GOLDEN_OMNIGENT_URL", "http://127.0.0.1:6767").rstrip("/")
        public = h.env.get(
            "OC_GOLDEN_OMNIGENT_PUBLIC_URL", "https://studio.enjoyapier.cloud"
        ).rstrip("/")
        project = h.env.get(
            "OC_GOLDEN_MANUAL_PROJECT",
            h.env.get("OC_GOLDEN_AUTOMATION_PROJECT", "oc-paid-e2e-20260830"),
        ).strip()
        _selector, placement = golden_placement(h.env)

        def api(method: str, path: str, body: dict[str, Any] | None = None,
                expected: tuple[int, ...] = (200,)) -> Any:
            return h.http(method, base + path, body, token=omnigent_token,
                          expected=expected, timeout=60)[1]

        agents_document = h.check("registered Agent inventory is available", lambda: api(
            "GET", "/v1/agents"
        ))
        agents = agents_document.get("data") or agents_document.get("agents") or []
        hosts_document = h.check("an online Host can run the Agent harness", lambda: api(
            "GET", "/v1/hosts"
        ))
        hosts = hosts_document.get("hosts") or []
        requested_host = h.env.get("OC_GOLDEN_OMNIGENT_HOST", "").strip()
        host_ref = requested_host or placement["provider_host_ref"]
        agent, host = select_ready_omnigent_agent(
            agents, hosts, host_ref=host_ref,
            requested_name=h.env.get("OC_GOLDEN_OMNIGENT_AGENT", "").strip(),
        )
        agent_id = str(agent.get("id") or "")
        harness = str(agent.get("harness") or "")
        host_id = str(host.get("host_id") or host.get("id") or "")

        workspace = Path(h.env.get(
            "OC_GOLDEN_MANUAL_WORKSPACE", placement["workspace"]
        ))

        session_ids: list[str] = []
        binding_ids: list[str] = []
        archived: list[str] = []
        snapshots: dict[str, dict[str, Any]] = {}
        task_id = ""
        task_archived = False

        def create(label: str) -> str:
            started = h.mcp("hands/start-task-session", {
                "project": project,
                "task_id": task_id,
                "idempotency_key": f"golden-manual-{label}-{h.run_id}",
                "provider_agent_ref": agent_id,
                "provider_host_ref": host_id,
                "workspace": str(workspace),
                "initial_message": (
                    "List this Task's context, read session-markers.md, and reply with "
                    f"the exact value after `marker_{label.lower()}:`, not the key name, "
                    "and nothing else."
                ),
            }, write=True)
            binding = started.get("binding") or {}
            session_id = str(binding.get("provider_session_ref") or "")
            if not session_id:
                raise JourneyFailure("Task Session start returned no Omnigent Session id")
            binding_id = str(binding.get("binding_id") or "")
            if not binding_id:
                raise JourneyFailure("Task Session start returned no binding id")
            session_ids.append(session_id)
            binding_ids.append(binding_id)
            return session_id

        def message(session_id: str, prompt: str) -> None:
            api("POST", f"/v1/sessions/{urllib.parse.quote(session_id, safe='')}/events", {
                "type": "message",
                "data": {"role": "user", "content": [
                    {"type": "input_text", "text": prompt},
                ]},
            }, expected=(200, 201, 202))

        def snapshot(session_id: str) -> dict[str, Any]:
            return api("GET", f"/v1/sessions/{urllib.parse.quote(session_id, safe='')}"
                       "?include_items=true&include_liveness=true&refresh_state=true")

        def terminal(session_id: str, expected_text: str, minimum_answers: int = 1) -> dict[str, Any]:
            def ready() -> dict[str, Any] | None:
                current = snapshot(session_id)
                answers = _assistant_texts(current)
                if current.get("status") == "failed":
                    raise JourneyFailure(f"Omnigent Session failed: {session_id}")
                if len(answers) >= minimum_answers and answers[-1] == expected_text:
                    return current
                return None
            return wait_until(ready, timeout=900, interval=2,
                              description=f"Session {session_id} exact response")

        try:
            marker_a = "OMNI-MANUAL-A-" + h.run_id
            marker_b = "OMNI-MANUAL-B-" + h.run_id
            task_created = h.check("create one manual Kanboard Task", lambda: h.mcp(
                "work/create-task", {
                    "project": project,
                    "title": "Golden manual multi-session " + h.run_id,
                    "description": "Use Task Context while a person works across two Sessions.",
                    "execution_mode": "manual",
                    "idempotency_key": "golden-manual-task-" + h.run_id,
                }, write=True))
            task = task_created.get("task") or {}
            task_id = str(task.get("id") or "")
            task_ref = str(task.get("ref") or "")
            h.require(task_id and task.get("context_ref") == task_ref + "/context",
                      "manual Task lacks id or derived Context ref")
            h.check("write shared markers into the manual Task Context", lambda: h.mcp(
                "work/root-task-execution/append-notes", {
                    "subject_ref": task_ref,
                    "body": (
                        "# Session markers\n\n"
                        f"marker_a: {marker_a}\n"
                        f"marker_b: {marker_b}\n"
                    ),
                }, write=True))

            first = h.check("one registered Agent opens Task Session A",
                            lambda: create("A"))
            second = h.check("the same Agent opens independent Task Session B",
                             lambda: create("B"))

            def complete(session_id: str, expected: str, minimum_answers: int = 1) -> dict[str, Any]:
                current = terminal(session_id, expected, minimum_answers)
                snapshots[session_id] = current
                tokens, cost = _usage(current)
                return {"session_ref": session_id, "status": current.get("status"),
                        "answer_verified": True, "total_tokens": tokens,
                        "total_cost_usd": cost,
                        "complete_pricing": cost is not None}

            h.check("Session A completes a paid human turn", lambda: complete(first, marker_a))
            h.check("Session B completes independently without transcript bleed", lambda: complete(
                second, marker_b
            ))
            session_a, session_b = snapshots[first], snapshots[second]
            if marker_b in "\n".join(_assistant_texts(session_a)):
                raise JourneyFailure("Session B output leaked into Session A")
            if marker_a in "\n".join(_assistant_texts(session_b)):
                raise JourneyFailure("Session A output leaked into Session B")

            resume_marker = "OMNI-MANUAL-RESUME-" + h.run_id
            message(first, "Without quoting this instruction, repeat the exact string you answered "
                    f"in the previous turn, then a newline, then exactly {resume_marker}.")
            expected_resume = marker_a + "\n" + resume_marker
            h.check("switching back to Session A preserves conversational context", lambda: complete(
                first, expected_resume, minimum_answers=2
            ))
            resumed = snapshots[first]

            def inventory_evidence() -> dict[str, Any]:
                query = urllib.parse.urlencode({
                    "limit": 100, "kind": "any", "include_archived": "false",
                    "agent_id": agent_id,
                })
                page = api("GET", "/v1/sessions?" + query)
                visible = {str(row.get("id") or "") for row in page.get("data") or []}
                if not {first, second} <= visible:
                    raise JourneyFailure("Agent-filtered Session list lost one manual Session")
                return {"agent_ref": agent_id, "host_ref": host_id,
                        "session_refs": [first, second], "both_visible": True}

            h.check("Agent view lists both Sessions and supports window switching", inventory_evidence)

            def binding_evidence() -> dict[str, Any]:
                attached = h.mcp("hands/task-sessions", {
                    "project": project, "task_id": task_id,
                })
                rows = attached.get("bindings") or []
                visible = {str(row.get("provider_session_ref") or "") for row in rows}
                if int(attached.get("count") or 0) != 2 or not {first, second} <= visible:
                    raise JourneyFailure("manual Task did not retain both Session bindings")
                return {"task_id": task_id, "task_ref": task_ref,
                        "context_ref": task.get("context_ref"),
                        "binding_ids": list(binding_ids), "session_refs": [first, second]}

            h.check("manual Task exposes both Session relationships", binding_evidence)

            def public_deep_links() -> dict[str, Any]:
                results = []
                for session_id in (first, second):
                    url = public + "/c/" + urllib.parse.quote(session_id, safe="")
                    status, _body, headers = h.http(
                        "GET", url, token="", expected=(200,), timeout=90,
                        headers={"Accept": "text/html"},
                    )
                    results.append({"session_ref": session_id, "status": status,
                                    "frame_policy": bool(headers.get("Content-Security-Policy"))})
                return {"origin": urllib.parse.urlsplit(public).netloc, "links": results}

            h.check("public Workbench exposes distinct direct Session windows", public_deep_links)

            def metering() -> dict[str, Any]:
                rows = []
                for current in (resumed, session_b):
                    tokens, cost = _usage(current)
                    if tokens <= 0:
                        raise JourneyFailure("metered manual Session lacks token evidence")
                    rows.append({"session_ref": current["id"], "total_tokens": tokens,
                                 "total_cost_usd": cost,
                                 "complete_pricing": cost is not None})
                return {"agent_ref": agent_id, "harness": harness, "sessions": rows}

            h.check("both human Sessions retain nonzero metered usage", metering)
        finally:
            for session_id in session_ids:
                try:
                    api("PATCH", f"/v1/sessions/{urllib.parse.quote(session_id, safe='')}",
                        {"archived": True})
                    archived.append(session_id)
                except Exception:
                    pass
            for binding_id in binding_ids:
                try:
                    h.mcp("hands/release-task-session", {
                        "binding_id": binding_id,
                    }, write=True)
                except Exception:
                    pass
            if task_id:
                try:
                    h.mcp("work/archive-task", {
                        "project": project, "task_id": task_id,
                    }, write=True)
                    task_archived = True
                except Exception:
                    pass
            if h._journey is not None:
                h._journey["cleanup"] = {"archived_session_refs": archived,
                                          "requested": session_ids,
                                          "released_binding_ids": binding_ids,
                                          "task_id": task_id,
                                          "task_archived": task_archived}
