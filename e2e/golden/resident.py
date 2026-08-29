#!/usr/bin/env python3
"""GJ03 — Resident Hermes wakes from schedule, Cockpit, and external events."""
from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import time
import urllib.request
from pathlib import Path
from typing import Any

from .lib import Harness, JourneyFailure, JourneySkip, REPO, wait_until


def _ok(document: Any, operation: str) -> dict[str, Any]:
    if not isinstance(document, dict) or document.get("ok") is not True:
        raise JourneyFailure(f"{operation} did not return ok=true: {document}")
    return document


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _read_sse(url: str, *, timeout: int = 900) -> str:
    request = urllib.request.Request(url, method="GET", headers={"Accept": "text/event-stream"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read().decode("utf-8", errors="replace")


def _deployed_health() -> dict[str, str]:
    evidence: dict[str, str] = {}
    for name in ("oc-hermes-agent", "oc-hermes-schedule", "oc-hermes-cockpit"):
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
    probe = subprocess.run([
        "docker", "exec", "oc-hermes-agent", "/opt/hermes/.venv/bin/python", "-c",
        "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8643/health', timeout=3).read()",
    ], text=True, capture_output=True, timeout=15, check=False)
    if probe.returncode != 0:
        raise JourneyFailure("Resident Hermes API health endpoint is unavailable")
    evidence["oc-hermes-agent"] = "api-health"
    return evidence


def _feishu_runtime_evidence(h: Harness) -> str:
    storage = Path(h.env.get("OC_STORAGE_ROOT") or REPO / "oc-storage")
    inspected = subprocess.run(["docker", "inspect", "oc-hermes-agent"], text=True,
                               capture_output=True, timeout=15, check=False)
    if inspected.returncode != 0:
        raise JourneyFailure("cannot inspect the deployed Resident Hermes container")
    try:
        document = json.loads(inspected.stdout)[0]
    except Exception as exc:
        raise JourneyFailure(f"cannot parse Resident container metadata: {type(exc).__name__}") from exc
    environment = {}
    for row in (document.get("Config") or {}).get("Env") or []:
        key, separator, value = str(row).partition("=")
        if separator:
            environment[key] = value
    has_app_id = bool(environment.get("FEISHU_APP_ID") or environment.get("LARK_APP_ID"))
    has_app_secret = bool(environment.get("FEISHU_APP_SECRET") or
                          environment.get("LARK_APP_SECRET"))
    if not (has_app_id and has_app_secret):
        raise JourneyFailure("deployed Resident Feishu adapter has no injected credentials")

    health = subprocess.run([
        "docker", "exec", "oc-hermes-agent", "/opt/hermes/.venv/bin/python", "-c",
        "import urllib.request; print(urllib.request.urlopen("
        "'http://127.0.0.1:8643/health/detailed', timeout=3).read().decode())",
    ], text=True, capture_output=True, timeout=15, check=False)
    if health.returncode != 0:
        raise JourneyFailure("Resident Hermes detailed health endpoint is unavailable")
    try:
        state = json.loads(health.stdout.strip())
    except Exception as exc:
        raise JourneyFailure(f"cannot parse Resident detailed health: {type(exc).__name__}") from exc
    feishu = ((state.get("platforms") or {}).get("feishu") or {})
    if state.get("gateway_state") != "running" or feishu.get("state") != "connected":
        raise JourneyFailure(
            "deployed Resident Feishu adapter is not live: "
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
    with h.journey("GJ03", "Resident Hermes: schedule + Cockpit Action Chat + external event"):
        h.check("Schedule and AgentRun domain contracts", lambda: (
            h.command("gj03-schedule-contract", [os.sys.executable, "-m",
                      "oc_app.tests.check_schedule_domain"], timeout=300).stdout[-500:],
            h.command("gj03-agent-run-contract", [os.sys.executable, "-m",
                      "oc_app.tests.check_hermes_run_integration"], timeout=300).stdout[-500:],
        ))
        h.check("Cockpit Action Chat approval/clarify/terminal browser contract", lambda: (
            h.command("gj03-action-chat-browser", ["./node_modules/.bin/playwright", "test",
                      "e2e/agent-chat.spec.ts"], cwd=REPO / "cockpit" / "web",
                      timeout=1200).stdout[-500:]
        ))
        h.check("external connector and ContentIngress policy contracts", lambda: (
            h.command("gj03-rss-ingress", [os.sys.executable,
                      "oc_app/modules/content_ingress/providers/rsshub/selftest_rsshub.py"], timeout=300).stdout[-500:],
            h.command("gj03-content-ingress", [os.sys.executable, "-m",
                      "oc_app.tests.check_content_ingress"], timeout=300).stdout[-500:],
        ))

        if not h.full:
            h.check("real Resident phase", lambda: (_ for _ in ()).throw(
                JourneySkip("contract mode intentionally stops before metered Resident runs")
            ), required=False)
            return

        h.check("deployed Resident, Schedule, and Cockpit gateway containers are healthy",
                lambda: _deployed_health() if shutil.which("docker") else (_ for _ in ()).throw(
                    JourneyFailure("docker is unavailable")))

        # ── Wake source 1: founder-owned schedule ──────────────────────────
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
            h.check("run-now wakes Resident Hermes asynchronously", lambda: _ok(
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
                return f"durable schedule output {filename} contains {marker}"

            h.check("Schedule stores the real model response as durable evidence", output_contains_marker)
        finally:
            if job_id:
                deleted = h.mcp("schedule/delete-schedule", {"job_id": job_id}, write=True)
                _ok(deleted, "delete-schedule")
                if h._journey is not None:
                    h._journey.setdefault("cleanup", []).append({"schedule": job_id,
                                                                  "status": "deleted"})

        # ── Wake source 2: real Panel relay (mobile/web Cockpit path) ──────
        h.check("Panel TypeScript build is current", lambda: h.command(
            "gj03-panel-build", ["npm", "--prefix", "cockpit/panel", "run", "build"],
            timeout=600).stdout[-500:])
        port = _free_port()
        panel_url = f"http://127.0.0.1:{port}"
        panel_log = h.report_dir / "gj03-live-panel.log"
        panel_env = {**h.env, "OC_PANEL_HOST": "127.0.0.1", "OC_PANEL_PORT": str(port),
                     "OC_APP_BASE_URL": h.app_base, "OC_LOGIN_BYPASS": "1",
                     "OC_LOGIN_BYPASS_PRINCIPAL_TOKEN": h.env["OC_APP_TOKEN"],
                     "OC_COOKIE_SECURE": "0"}
        stream = panel_log.open("w", encoding="utf-8")
        panel = subprocess.Popen(["node", "cockpit/panel/dist/panel/src/server.js"],
                                 cwd=REPO, env=panel_env, text=True,
                                 stdout=stream, stderr=subprocess.STDOUT)
        try:
            h.check("a real local Cockpit Panel starts with isolated login bypass", lambda: wait_until(
                lambda: _panel_health(h, panel_url, panel), timeout=30, interval=.25,
                description="Panel health"))
            chat_marker = "COCKPIT-GOLDEN-" + h.run_id
            started = h.check("Cockpit POST starts a background Hermes AgentRun", lambda: h.http(
                "POST", panel_url + "/api/agent/runs",
                {"message": f"只回复精确字符串 {chat_marker}，不要调用工具。",
                 "action_target_ref": "project://one-creator"},
                token="", expected=(201,), timeout=60)[1])
            run_id = str(started.get("run_id") or "")
            h.require(run_id, f"Panel returned no run_id: {started}")

            def observe() -> str:
                text = _read_sse(panel_url + "/api/agent/runs/" + run_id + "/events", timeout=900)
                (h.report_dir / "gj03-cockpit-events.sse").write_text(text, encoding="utf-8")
                if "run.completed" not in text and '"status":"completed"' not in text:
                    raise JourneyFailure("Cockpit event relay has no completed terminal")
                if chat_marker not in text:
                    raise JourneyFailure("Cockpit event relay has no exact model marker")
                return f"Panel relayed {run_id} to completed with the exact model response"

            h.check("browser-equivalent SSE observes the real Hermes response and terminal", observe)
        finally:
            panel.terminate()
            try:
                panel.wait(timeout=10)
            except subprocess.TimeoutExpired:
                panel.kill(); panel.wait(timeout=5)
            stream.close()
            if h._journey is not None:
                h._journey["artifacts"].extend([panel_log.name, "gj03-cockpit-events.sse"])

        # ── Wake source 3: deployed native external interaction adapter ────
        h.check("Feishu external event adapter is live and has consumed real messages",
                lambda: _feishu_runtime_evidence(h))


def _panel_health(h: Harness, base: str, process: subprocess.Popen[str]) -> Any:
    if process.poll() is not None:
        raise JourneyFailure(f"Panel exited early with {process.returncode}")
    try:
        _status, payload, _headers = h.http("GET", base + "/api/health", token="",
                                           timeout=2, expected=(200,))
        return payload if isinstance(payload, dict) and payload.get("ok") is True else None
    except Exception:
        return None
