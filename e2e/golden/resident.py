#!/usr/bin/env python3
"""GJ03 — provider-owned schedules and external events remain healthy."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

from .lib import Harness, JourneyFailure, JourneySkip, REPO, wait_until


def _ok(document: Any, operation: str) -> dict[str, Any]:
    if not isinstance(document, dict) or document.get("ok") is not True:
        raise JourneyFailure(f"{operation} did not return ok=true: {document}")
    return document


def _deployed_health() -> dict[str, str]:
    evidence: dict[str, str] = {}
    for name in ("oc-hermes-agent", "oc-hermes-schedule"):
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
            h.command("gj03-schedule-contract", [str(REPO / ".venv/bin/python"), "-m",
                      "oc_app.tests.check_schedule_domain"], timeout=300).stdout[-500:],
            h.command("gj03-schedule-transport", [str(REPO / ".venv/bin/python"), "-m",
                      "oc_app.tests.check_schedule_transport"], timeout=300).stdout[-500:],
        ))
        h.check("external connector and ContentIngress policy contracts", lambda: (
            h.command("gj03-rss-ingress", [str(REPO / ".venv/bin/python"),
                      "oc_app/modules/content_ingress/providers/rsshub/selftest_rsshub.py"],
                      timeout=300).stdout[-500:],
            h.command("gj03-content-ingress", [str(REPO / ".venv/bin/python"), "-m",
                      "oc_app.tests.check_content_ingress"], timeout=300).stdout[-500:],
        ))

        if not h.full:
            h.check("real provider phase", lambda: (_ for _ in ()).throw(
                JourneySkip("contract mode stops before metered schedule execution")
            ), required=False)
            return

        h.check("deployed connector and Schedule containers are healthy",
                lambda: _deployed_health() if shutil.which("docker") else (_ for _ in ()).throw(
                    JourneyFailure("docker is unavailable")))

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
