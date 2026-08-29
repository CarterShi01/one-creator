#!/usr/bin/env python3
"""GJ02 — a real unattended Runner claims, executes, fences, and converges."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

from .lib import Harness, JourneyFailure, JourneySkip, REPO, redact

PROJECT = "one-creator"
RUNNER_ID = "e2e-runner"
HAND_REF = "hand://hermes-core"
ASSIGNEE = "cto"


def _machine(h: Harness, method: str, path: str, body: dict[str, Any] | None = None,
             *, expected: tuple[int, ...] = (200,)) -> Any:
    token = h.env.get("OC_GOLDEN_RUNNER_TOKEN") or ""
    if not token:
        raise JourneySkip("OC_RUNNER_TOKEN is unavailable")
    headers = {}
    if method != "GET" and path != "/v1/runner/heartbeat":
        identity = ":".join(str((body or {}).get(k) or "") for k in
                            ("runner_id", "run_id", "board", "card_id"))
        headers["Idempotency-Key"] = "golden:" + h.run_id + ":" + path.rsplit("/", 1)[-1] + ":" + identity
    return h.http(method, h.app_base + path, body, token=token, headers=headers,
                  expected=expected)[1]


def _labels() -> dict[str, Any]:
    return {"kind": "automation", "intent": "build", "source": "founder",
            "impact": "low", "urgency": "normal", "risk": "low",
            "horizon": "this-cycle", "tags": ["golden-e2e", "runner"]}


def _write_config(directory: Path, source_name: str, workspace_name: str) -> Path:
    path = directory / "runner.yaml"
    path.write_text(f"""version: 3
enabled: true
execution:
  backend: prefect
runner_id: {RUNNER_ID}
hand_ref: {HAND_REF}
projects:
  {PROJECT}:
    workdir: /workspace/{source_name}
engine: hermes
driver: hermes-acp
poll:
  idle_seconds: 2
presence:
  heartbeat_seconds: 5
  capacity: 1
workspace:
  isolation: worktree
  root: /home/hermes/.oc/workspaces/{workspace_name}
  allow_dirty_source: false
  allow_shared: false
runlog:
  dir: /home/hermes/.oc/workspaces/{workspace_name}/.runlogs
  keep_days: 1
  push: false
gateway:
  url: http://hermes-agent:8643
  workspace: ''
  observe_seconds: 1
  max_run_seconds: 900
drivers:
  hermes-acp:
    enabled: true
    transport: acp
    gateway:
      url: http://hermes-agent:8643
""", encoding="utf-8")
    path.chmod(0o600)
    return path


def _compose_command(config: Path) -> list[str]:
    return ["docker", "compose", "-f", "docker-compose.yml", "run", "--rm",
            "--no-deps", "-T", "-v", f"{config}:/tmp/oc-golden-runner.yaml:ro",
            "-e", "OC_RUNNER_CONFIG=/tmp/oc-golden-runner.yaml", "oc-runner-hermes",
            "/one-creator/runner/oc_runner.py", "once"]


def _shared_mounts() -> tuple[Path, Path]:
    inspected = subprocess.run(["docker", "inspect", "oc-hermes-agent"], cwd=REPO,
                               text=True, capture_output=True, timeout=30, check=False)
    if inspected.returncode != 0:
        raise JourneyFailure("deployed oc-hermes-agent is unavailable")
    document = json.loads(inspected.stdout)[0]
    mounts = {str(row.get("Destination")): Path(str(row.get("Source"))).resolve()
              for row in document.get("Mounts") or []}
    hands = mounts.get("/workspace")
    workspaces = mounts.get("/home/hermes/.oc/workspaces")
    if not hands or not workspaces or not hands.is_dir() or not workspaces.is_dir():
        raise JourneyFailure("deployed Hermes and Runner shared mounts are unavailable")
    return hands, workspaces


def _remove_generated(path: Path, parent: Path) -> None:
    target, root = path.resolve(), parent.resolve()
    if target == root or root not in target.parents:
        raise JourneyFailure(f"refusing cleanup outside generated root: {target}")
    if target.exists():
        shutil.rmtree(target)


def _concurrent_once(h: Harness, env: dict[str, str], config: Path) -> list[str]:
    processes: list[tuple[subprocess.Popen[str], Path]] = []
    for index in (1, 2):
        path = h.report_dir / f"gj02-runner-{index}.log"
        process = subprocess.Popen(_compose_command(config), cwd=REPO, env={**h.env, **env},
                                   text=True, stdout=subprocess.PIPE,
                                   stderr=subprocess.STDOUT)
        processes.append((process, path))
    outputs: list[str] = []
    for process, path in processes:
        try:
            stdout, _ = process.communicate(timeout=1500)
        except subprocess.TimeoutExpired:
            process.kill()
            stdout, _ = process.communicate()
            raise JourneyFailure("concurrent Runner timed out")
        safe = redact(stdout or "", {**h.env, **env})
        path.write_text(safe, encoding="utf-8")
        if h._journey is not None:
            h._journey["artifacts"].append(path.name)
        if process.returncode != 0:
            raise JourneyFailure(f"Runner container exited {process.returncode}: {safe[-1200:]}")
        outputs.append(safe)
    return outputs


def run(h: Harness) -> None:
    with h.journey("GJ02", "Runner: produce → concurrent claim → ACP execute → terminal"):
        h.check("Runner contract, fencing, and recovery unit gates", lambda: (
            h.command("gj02-runner-contract", [os.sys.executable,
                      "hands/runner/tests/selftest_release.py"], timeout=600).stdout[-500:],
            h.command("gj02-runner-stale", ["uv", "run", "python", "-m",
                      "oc_app.tests.check_runner_stale_flow"], timeout=300).stdout[-500:],
            h.command("gj02-runner-http", ["uv", "run", "python", "-m",
                      "oc_app.tests.check_runner_http"], timeout=300).stdout[-500:],
            h.command("gj02-runner-policy", [os.sys.executable,
                      "hands/runner/tests/selftest_tool_policy.py"], timeout=300).stdout[-500:],
        ))
        if not h.full:
            h.check("real Runner phase", lambda: (_ for _ in ()).throw(
                JourneySkip("contract mode intentionally stops before a real ACP run")
            ), required=False)
            return

        h.check("Docker and the deployed execution dependencies are available", lambda: h.require(
            shutil.which("docker") and h.env.get("OC_GOLDEN_RUNNER_TOKEN") and
            h.env.get("API_SERVER_KEY"), "docker, Runner credential, and Hermes gateway key found"))

        root = h.sandbox / "runner"
        root.mkdir(parents=True)
        hands_root, shared_workspaces = _shared_mounts()
        suffix = h.run_id.lower().replace(":", "-")
        source_name = "golden-one-creator-" + suffix
        workspace_name = "golden-" + suffix
        source = hands_root / source_name
        workspace_host = shared_workspaces / workspace_name
        source.mkdir(parents=True)
        (source / "README.md").write_text("# OC golden Runner sandbox\n", encoding="utf-8")
        h.command("gj02-source-init", ["git", "init", "-q"], cwd=source)
        h.command("gj02-source-email", ["git", "config", "user.email", "e2e@one-creator.local"], cwd=source)
        h.command("gj02-source-name", ["git", "config", "user.name", "OC Golden E2E"], cwd=source)
        h.command("gj02-source-add", ["git", "add", "."], cwd=source)
        h.command("gj02-source-commit", ["git", "commit", "-qm", "golden fixture"], cwd=source)
        config = _write_config(root, source_name, workspace_name)
        compose_env = {
            "OC_RUNNER_HOME": str(shared_workspaces.parent),
            "HANDS_WORKSPACE": str(hands_root),
            "COMPOSE_PROJECT_NAME": "one-creator",
        }

        heartbeat = {"node_id": RUNNER_ID, "kind": "runner", "driver": "hermes-acp",
                     "executor": "hermes", "hand_ref": HAND_REF, "projects": [PROJECT],
                     "capacity": 1, "active": 0, "health": "ok", "renew_errors": 0,
                     "last_error": ""}
        h.check("Runner machine credential publishes schedulable presence", lambda: _machine(
            h, "POST", "/v1/runner/heartbeat", heartbeat))

        def wrong_identity() -> str:
            bad = dict(heartbeat, node_id="impostor-runner")
            payload = _machine(h, "POST", "/v1/runner/heartbeat", bad, expected=(403,))
            return h.require("identity" in str(payload).lower(),
                             "credential-bound identity mismatch refused with HTTP 403")

        h.check("a competing machine cannot impersonate this Runner", wrong_identity)

        marker = f"RUNNER-GOLDEN-{h.run_id}"
        created: dict[str, Any] | None = None
        workitem_ref = ""
        board = ""
        card_id = ""
        try:
            h.check("deployed Hermes and the ephemeral Runner share isolated mount roots",
                    lambda: h.require(source.is_dir() and shared_workspaces.is_dir(),
                                      "deployed Hermes mount contract resolved"))
            created = h.check("producer creates a dedicated mode-a WorkItem", lambda: h.mcp(
                "workitem/create-workitem", {
                    "request_id": "golden-runner-" + h.run_id,
                    "project_ref": "project://" + PROJECT,
                    "title": "Golden Runner " + h.run_id,
                    "objective": "Execute one harmless file-writing card in an isolated checkout.",
                    "success_criteria": ["The exact marker exists in the retained Runner worktree."],
                    "labels": _labels(), "autonomy": "mode-a",
                    "execution_policy": {"allowed_hand_refs": [HAND_REF],
                                         "preferred_hand_refs": [HAND_REF]},
                }, write=True))
            workitem_ref = str(created.get("ref") or (created.get("workitem") or {}).get("ref") or "")
            h.require(workitem_ref.startswith("workitem://"), "create-workitem returned no ref")

            body = ("在当前工作区创建文件 golden-runner.txt，内容严格等于 " + marker +
                    "（末尾可换行）。必须使用 write_file 创建并使用 read_file 验证，不要使用 "
                    "terminal/bash。不要 commit、push、联网或修改其他文件。")
            plan = h.check("planner makes one Hermes-eligible ready Card", lambda: h.mcp(
                "work-execution/commit-plan", {"workitem_ref": workitem_ref,
                    "planner_ref": "agent://golden-e2e",
                    "subtasks": [{"title": "Write the golden Runner marker",
                                  "body": body, "assignee": ASSIGNEE,
                                  "skills": ["external-bridge"]}]}, write=True))
            board = str(plan.get("board") or "")
            ids = plan.get("ids") or plan.get("created") or []
            if isinstance(ids, list) and ids:
                card_id = str(ids[0].get("id") if isinstance(ids[0], dict) else ids[0])
            if not board:
                item = h.mcp("workitem/get-workitem", {"workitem_ref": workitem_ref})
                board = str((item.get("runtime") or {}).get("board_ref") or "").removeprefix("kanban://")
            h.require(board and card_id, f"commit-plan returned no board/card: {plan}")
            staged = list(plan.get("staged") or [])
            h.require(len(staged) == 1 and staged[0].get("status") == "ready"
                      and "external-bridge" in (staged[0].get("skills") or []),
                      "committed Card must be DAG-ready and explicitly bridge-runnable")

            def preview() -> str:
                result = h.mcp("work-execution/next-work", {"project": PROJECT,
                    "automated": True, "runner_id": RUNNER_ID, "executor": "hermes",
                    "hand_ref": HAND_REF, "claim": False, "limit": 32}, write=True)
                matches = [row for row in result.get("awaiting", [])
                           if str(row.get("id")) == card_id and row.get("board") == board]
                return h.require(len(matches) == 1,
                                 "exactly the dedicated Card is visible to this live Runner; "
                                 f"count={result.get('count')}, "
                                 f"policy={result.get('policy_filtered')}, "
                                 f"routing={result.get('routing_filtered')}")

            h.check("placement preview selects the exact card without claiming", preview)

            outputs = h.check("two simultaneous Runner processes race safely for one Card",
                              lambda: _concurrent_once(h, compose_env, config))
            had_work = sum("had_work: True" in output for output in outputs)
            h.check("lease fencing permits exactly one ACP execution", lambda: h.require(
                had_work == 1, f"exactly one runner executed; observed had_work={had_work}"))

            def terminal() -> str:
                observed = h.mcp("work-execution/card-observation",
                                 {"card_id": card_id, "board": board})
                card = observed.get("card") or observed
                return h.require(card.get("status") == "done" and card.get("run_id"),
                                 f"card {card_id} expected done with a fenced run_id; "
                                 f"observed status={card.get('status')}, run_id={card.get('run_id')}")

            h.check("Runner writes the authoritative done terminal", terminal)

            def artifact() -> str:
                matches = list(workspace_host.glob("*/golden-runner.txt"))
                exact = [path for path in matches
                         if path.read_text(encoding="utf-8", errors="replace").strip() == marker]
                if len(exact) == 1:
                    receipt = h.report_dir / "gj02-marker.txt"
                    shutil.copy2(exact[0], receipt)
                    h.add_artifact(receipt)
                return h.require(len(exact) == 1,
                                 f"one retained isolated worktree contains marker {marker}")

            h.check("the real Hermes ACP run produced the requested filesystem evidence", artifact)

            def idle_after_terminal() -> str:
                result = h.command("gj02-idle-restart", _compose_command(config), env=compose_env,
                                   timeout=600)
                return h.require("had_work: False" in result.stdout,
                                 "a fresh Runner process finds no replayable work after terminal")

            h.check("restart after terminal is idle and does not duplicate execution",
                    idle_after_terminal)
        finally:
            cleanup_error: BaseException | None = None
            try:
                if workitem_ref:
                    item = h.mcp("workitem/get-workitem", {"workitem_ref": workitem_ref})
                    if item.get("status") == "active":
                        h.mcp("workitem/cancel-workitem", {"workitem_ref": workitem_ref,
                              "expected_revision": item.get("revision")}, write=True)
                    if h._journey is not None:
                        h._journey.setdefault("cleanup", []).append({
                            "workitem_ref": workitem_ref, "status": "canceled"})
            except BaseException as exc:  # cleanup is evidence; do not hide its failure
                cleanup_error = exc
                if h._journey is not None:
                    h._journey.setdefault("cleanup", []).append({
                        "workitem_ref": workitem_ref, "status": "fail", "detail": str(exc)[:500]})
            for generated, parent in ((workspace_host, shared_workspaces),
                                      (source, hands_root)):
                try:
                    _remove_generated(generated, parent)
                    if h._journey is not None:
                        h._journey.setdefault("cleanup", []).append({
                            "temporary_path": str(generated), "status": "removed"})
                except BaseException as exc:
                    cleanup_error = cleanup_error or exc
            if cleanup_error is not None:
                raise cleanup_error
