#!/usr/bin/env python3
"""GJ03 — one Resident answers Cockpit, schedules work, and receives events."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from .lib import Harness, JourneyFailure, JourneySkip, REPO, wait_until


def _ok(document: Any, operation: str) -> dict[str, Any]:
    if not isinstance(document, dict) or document.get("ok") is not True:
        raise JourneyFailure(f"{operation} did not return ok=true: {document}")
    return document


def _deployed_health() -> dict[str, str]:
    evidence: dict[str, str] = {}
    for name in ("oc-hermes-agent", "oc-cron-hermes"):
        inspected = subprocess.run(["docker", "inspect", name], text=True,
                                   capture_output=True, timeout=15, check=False)
        if inspected.returncode != 0:
            raise JourneyFailure(f"deployed container is missing: {name}")
        state = (json.loads(inspected.stdout)[0].get("State") or {})
        if state.get("Running") is not True:
            raise JourneyFailure(f"deployed container is not running: {name}")
        health = (state.get("Health") or {}).get("Status")
        if health is not None and health != "healthy":
            raise JourneyFailure(f"deployed container health is {health}: {name}")
        evidence[name] = health or "running"
    return evidence


def _assistant_turn(h: Harness, prompt: str) -> tuple[dict[str, Any], str]:
    _, started, _ = h.http(
        "POST", h.app_base + "/v1/assistant/turns", {"message": prompt},
        timeout=60, expected=(201,),
    )
    started = _ok(started, "assistant turn")
    run_id = str(started.get("run_id") or "")
    session_id = str(started.get("session_id") or "")
    if not run_id or not session_id:
        raise JourneyFailure("Resident assistant returned no native run/session id")
    approved: set[str] = set()

    def terminal() -> dict[str, Any] | None:
        _, run, _ = h.http("GET", h.app_base + f"/v1/assistant/runs/{run_id}")
        run = _ok(run, "assistant run status")
        status = str(run.get("status") or "")
        if status == "awaiting_approval":
            approval_id = str(run.get("pending_approval_id") or "")
            if not approval_id:
                raise JourneyFailure("Resident is awaiting approval without an approval id")
            if approval_id not in approved:
                h.http(
                    "POST", h.app_base + f"/v1/assistant/runs/{run_id}/approval",
                    {"approval_id": approval_id, "choice": "once"},
                )
                approved.add(approval_id)
            return None
        if status in {"awaiting_clarification", "awaiting_clarify"}:
            raise JourneyFailure("Resident unexpectedly requested clarification in golden turn")
        if status in {"failed", "cancelled"}:
            raise JourneyFailure(f"Resident run reached {status}")
        return run if status == "completed" else None

    wait_until(terminal, timeout=600, interval=1, description="Resident assistant terminal")
    _, events, _ = h.http(
        "GET", h.app_base + f"/v1/assistant/runs/{run_id}/events",
        headers={"Accept": "text/event-stream"}, timeout=60,
    )
    _, session, _ = h.http(
        "GET", h.app_base + f"/v1/assistant/sessions/{session_id}", timeout=60,
    )
    if not isinstance(session, dict) or session.get("ok") is not True:
        raise JourneyFailure("Resident native Session could not be read after completion")
    return started, str(events)


def _assistant_oc_mcp_evidence(h: Harness) -> str:
    marker = "assistant-golden-" + h.run_id
    job_id = ""
    try:
        _, capabilities, _ = h.http(
            "GET", h.app_base + "/v1/assistant/capabilities", timeout=30,
        )
        features = ((capabilities.get("capabilities") or {}).get("features") or {})
        required = {
            "run_submission", "run_events_sse", "run_stop",
            "run_approval_response", "run_clarification_response",
            "run_messages", "session_resources",
        }
        if not required.issubset({key for key, value in features.items() if value is True}):
            raise JourneyFailure("deployed Resident is missing Cockpit interaction capabilities")

        _started, events = _assistant_turn(h, (
            "请先调用 OC MCP 的 schedule/list-schedule 读取当前计划任务，再调用"
            " schedule/create-schedule 创建一个计划任务："
            f"name={marker}，schedule=0 0 1 1 *，prompt=只回复 {marker}。"
            "创建成功后只报告 job id，不要运行它。"
        ))
        listing = _ok(h.mcp("schedule/list-schedule"), "list-schedule")
        match = next((row for row in listing.get("jobs") or []
                      if str(row.get("name") or "") == marker), None)
        if not isinstance(match, dict):
            raise JourneyFailure("Resident answer completed but owner Schedule has no created job")
        job_id = str(match.get("id") or "")
        if not job_id:
            raise JourneyFailure("Resident-created Schedule has no provider job id")
        normalized_events = events.lower()
        if "list-schedule" not in normalized_events or "create-schedule" not in normalized_events:
            raise JourneyFailure("Resident SSE journal lacks OC MCP read/write tool evidence")
        return ("one ordinary native Session called OC MCP to read and create an owner-visible "
                f"Schedule {job_id}; event replay includes both tool calls")
    finally:
        if job_id:
            _ok(h.mcp("schedule/delete-schedule", {"job_id": job_id}, write=True),
                "delete-schedule")
            if h._journey is not None:
                h._journey.setdefault("cleanup", []).append({
                    "assistant_schedule": job_id, "status": "deleted",
                })


def _feishu_runtime_evidence(h: Harness) -> str:
    storage = Path(h.env.get("OC_STORAGE_ROOT") or REPO / "oc-storage")
    inspected = subprocess.run(["docker", "inspect", "oc-hermes-agent"], text=True,
                               capture_output=True, timeout=15, check=False)
    if inspected.returncode != 0:
        raise JourneyFailure("cannot inspect the deployed Hermes connector")
    document = json.loads(inspected.stdout)[0]
    environment = {}
    for row in (document.get("Config") or {}).get("Env") or []:
        key, separator, value = str(row).partition("=")
        if separator:
            environment[key] = value
    has_app_id = bool(environment.get("FEISHU_APP_ID") or environment.get("LARK_APP_ID"))
    has_app_secret = bool(environment.get("FEISHU_APP_SECRET") or
                          environment.get("LARK_APP_SECRET"))
    if not (has_app_id and has_app_secret):
        raise JourneyFailure("deployed Feishu adapter has no injected credentials")

    health = subprocess.run([
        "docker", "exec", "oc-hermes-agent", "/opt/hermes/.venv/bin/python", "-c",
        "import urllib.request; print(urllib.request.urlopen("
        "'http://127.0.0.1:8643/health/detailed', timeout=3).read().decode())",
    ], text=True, capture_output=True, timeout=15, check=False)
    if health.returncode != 0:
        raise JourneyFailure("Hermes connector detailed health endpoint is unavailable")
    state = json.loads(health.stdout.strip())
    feishu = ((state.get("platforms") or {}).get("feishu") or {})
    if state.get("gateway_state") != "running" or feishu.get("state") != "connected":
        raise JourneyFailure(
            "deployed Feishu adapter is not live: "
            f"gateway={state.get('gateway_state')!r}, feishu={feishu.get('state')!r}"
        )

    seen_path = storage / "providers" / "hermes" / "home" / "feishu_seen_message_ids.json"
    try:
        seen = json.loads(seen_path.read_text(encoding="utf-8"))
    except Exception:
        seen = []
    if not seen:
        raise JourneyFailure("Feishu adapter has no durable consumed-message evidence")
    return ("deployed Feishu adapter is connected with injected credentials; "
            f"durable seen-message set has {len(seen)} entries")


def run(h: Harness) -> None:
    with h.journey("GJ03", "Provider automations: schedule + external event"):
        h.check("Schedule provider contracts", lambda: (
            h.command("gj03-schedule-contract", [sys.executable, "-m",
                      "oc_app.tests.check_schedule_domain"], timeout=300).stdout[-500:],
            h.command("gj03-schedule-transport", [sys.executable, "-m",
                      "oc_app.tests.check_schedule_transport"], timeout=300).stdout[-500:],
        ))
        h.check("Information connector and enrichment policy contracts", lambda: (
            h.command("gj03-rss-ingress", [sys.executable,
                      "hermes/instances/information/connectors/rsshub/selftest_rsshub.py"],
                      timeout=300).stdout[-500:],
            h.command("gj03-information", [sys.executable, "-m",
                      "oc_app.tests.check_information"], timeout=300).stdout[-500:],
            h.command("gj03-information-enrichment", [sys.executable, "-m",
                      "oc_app.tests.check_information_enrichment"], timeout=300).stdout[-500:],
        ))
        h.check("Resident Assistant facade and native Session contracts", lambda: (
            h.command("gj03-assistant-domain", [sys.executable, "-m",
                      "oc_app.tests.check_assistant_domain"], timeout=300).stdout[-500:],
            h.command("gj03-assistant-http", [sys.executable, "-m",
                      "oc_app.tests.check_assistant_http"], timeout=300).stdout[-500:],
        ))

        if not h.full:
            h.check("real provider phase", lambda: (_ for _ in ()).throw(
                JourneySkip("contract mode stops before metered schedule execution")
            ), required=False)
            return

        h.check("deployed connector and Schedule containers are healthy",
                lambda: _deployed_health() if shutil.which("docker") else (_ for _ in ()).throw(
                    JourneyFailure("docker is unavailable")))

        h.check("Cockpit Resident uses OC MCP in one native Session",
                lambda: _assistant_oc_mcp_evidence(h))

        marker = "SCHEDULE-GOLDEN-" + h.run_id
        job_id = ""
        try:
            created = h.check("founder creates a disposable unattended schedule", lambda: _ok(
                h.mcp("schedule/create-schedule", {
                    "name": "golden-" + h.run_id,
                    "prompt": f"只回复精确字符串 {marker}，不要调用工具。",
                    "schedule": "0 0 1 1 *",
                }, write=True), "create-schedule"))
            job_id = str((created.get("job") or {}).get("id") or "")
            h.require(job_id, "schedule provider returned no job id")
            h.check("run-now wakes the Schedule Provider asynchronously", lambda: _ok(
                h.mcp("schedule/run-schedule-now", {"job_id": job_id}, write=True),
                "run-schedule-now"))

            def complete() -> Any:
                status = _ok(h.mcp("schedule/schedule-status", {"job_id": job_id}),
                             "schedule-status")
                return status if status.get("running_here") is False else None

            h.check("scheduled model run reaches terminal", lambda: wait_until(
                complete, timeout=600, interval=2, description="schedule terminal"))

            def output_contains_marker() -> str:
                runs = _ok(h.mcp("schedule/schedule-runs", {"job_id": job_id}),
                           "schedule-runs")
                rows = runs.get("runs") or []
                if not rows:
                    raise JourneyFailure("schedule produced no durable run output")
                filename = str(rows[0].get("filename") or "")
                output = _ok(h.mcp("schedule/schedule-run-output", {
                    "job_id": job_id, "filename": filename}), "schedule-run-output")
                if marker not in json.dumps(output, ensure_ascii=False):
                    raise JourneyFailure("scheduled model output does not contain the exact marker")
                return f"durable schedule output {filename} contains the expected marker"

            h.check("Schedule stores the real model response as durable evidence",
                    output_contains_marker)
        finally:
            if job_id:
                _ok(h.mcp("schedule/delete-schedule", {"job_id": job_id}, write=True),
                    "delete-schedule")
                if h._journey is not None:
                    h._journey.setdefault("cleanup", []).append({"schedule": job_id,
                                                                  "status": "deleted"})

        h.check("Feishu external event adapter is live with durable message evidence",
                lambda: _feishu_runtime_evidence(h))
