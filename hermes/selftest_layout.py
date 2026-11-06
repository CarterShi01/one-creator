#!/usr/bin/env python3
"""Fail closed when the retired top-level infra bucket reappears."""

from __future__ import annotations

import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]

REQUIRED = (
    "docker-compose.yml",
    "hermes/README.md",
    "hermes/docs/deployment.md",
    "hermes/mock/.env.example",
    "hermes/profiles/info-interaction-officer.md",
    "hermes/profiles/notebook-editor.md",
    "hermes/architecture/owners.yaml",
    "hermes/operations/startup-catalog.yaml",
    "hermes/operations/deployed_units.yaml",
    "hermes/operations/information-topology.yaml",
    "hermes/client/agent-adapter.json",
    "hermes/build/agent/Dockerfile",
    "hermes/build/agent/source.lock.yaml",
    "hermes/build/webui/Dockerfile",
    "hermes/build/webui/source.lock.yaml",
    "hermes/patches/agent/0001-api-server-run-metadata.patch",
    "hermes/patches/agent/0002-api-server-structured-run-events.patch",
    "hermes/patches/agent/README.md",
    "hermes/build/webui/patches/0001-pure-chat-wire-callsites.patch",
    "hermes/instances/conversation/compose.yaml",
    "hermes/instances/conversation/runtime.yaml",
    "hermes/instances/conversation/client.py",
    "hermes/api/resource_agent_client.py",
    "hermes/resource_agents/service.py",
    "hermes/resource_agents/execution_budget.py",
    "hermes/instances/team/service.py",
    "hermes/instances/team/compose.yaml",
    "hermes/instances/team/runtime.yaml",
    "hermes/instances/information/service.py",
    "hermes/instances/information/client.py",
    "hermes/instances/information/compose.yaml",
    "hermes/instances/information/runtime.yaml",
    "hermes/instances/information/README.md",
    "hermes/instances/cron/service.py",
    "hermes/instances/cron/compose.yaml",
    "hermes/instances/cron/runtime.yaml",
    "hermes/instances/cron/system_jobs/jobs.json",
    "hermes/instances/cron/retire_conversation_jobs.py",
    "hermes/integrations/skills_hub/bridge.py",
    "hermes/LEGACY_ASSET_AUDIT.md",
    "distribution/package/oc_app/Dockerfile",
    "automation/runtime/Dockerfile",
    "ops/README.md",
    "ops/compose/stack.yml",
    "ops/deploy/up.sh",
    "ops/deploy/oc.py",
    "hermes/build/source_manager.py",
    "ops/observe/doctor.py",
)

RETIRED = (
    "infra/build/hermes-agent",
    "infra/build/hermes-webui",
    "infra/deploy/up.sh",
    "infra/governance/doctor.py",
    "distribution/lifecycle/hermes/install_project_intent_dream.sh",
    "distribution/lifecycle/hermes/resources/project_intent_dream.md",
    "hermes/team_ops/compose.yaml",
    "hermes/team_ops/runtime.yaml",
    "hermes/team_ops/config.example.yaml",
    "hermes/team_ops/check_service.py",
    "hermes/team_ops/hub_bridge.py",
    "hermes/team_ops",
    "hermes/runtime",
    "hermes/schedule_service.py",
    "hermes/scheduling",
    "hermes/api/assistant_client.py",
    "hermes/api/team_ops_client.py",
)


def tracked_files() -> set[str]:
    done = subprocess.run(
        ["git", "ls-files"], cwd=ROOT, check=True, capture_output=True, text=True
    )
    return set(done.stdout.splitlines())


def main() -> int:
    failures: list[str] = []
    tracked = tracked_files()

    for relative in REQUIRED:
        if not (ROOT / relative).is_file():
            failures.append(f"required owner file missing: {relative}")

    retired_tracked = sorted(path for path in tracked if path == "infra" or path.startswith("infra/"))
    if retired_tracked:
        failures.append("retired top-level infra/ still tracked: " + ", ".join(retired_tracked))

    for relative in RETIRED:
        if (ROOT / relative).exists() or (ROOT / relative).is_symlink():
            failures.append(f"retired compatibility path still exists: {relative}")

    root_compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    if "services:" in root_compose or "./ops/compose/stack.yml" not in root_compose:
        failures.append("root docker-compose.yml is not a thin Operations discovery entry")

    stack = (ROOT / "ops/compose/stack.yml").read_text(encoding="utf-8")
    for stale in ("infra/build/", "infra/deploy/", "infra/governance/"):
        if stale in stack:
            failures.append(f"Operations stack still references retired path: {stale}")

    ops_dockerfiles = sorted((ROOT / "ops").rglob("Dockerfile"))
    if ops_dockerfiles:
        failures.append(
            "Operations must not own module Dockerfiles: "
            + ", ".join(path.relative_to(ROOT).as_posix() for path in ops_dockerfiles)
        )

    deploy = (ROOT / "ops/deploy/up.sh").read_text(encoding="utf-8")
    managed_deploy = (ROOT / "ops/deploy/oc.py").read_text(encoding="utf-8")
    source_manager = (ROOT / "hermes/build/source_manager.py").read_text(encoding="utf-8")
    agent_lock = (ROOT / "hermes/build/agent/source.lock.yaml").read_text(encoding="utf-8")
    if "ops/deploy/oc.py apply --confirm-apply" not in deploy:
        failures.append("up.sh does not delegate to the managed deployment entry")
    if "source_manager.materialize" not in managed_deploy:
        failures.append("managed deployment does not materialize locked core sources")
    if "29112bef099274229cadff79cdff7bf7b99c4b77" not in agent_lock:
        failures.append("Hermes Agent source lock is not v0.21.0")
    if "hermes/patches/agent/0001-api-server-run-metadata.patch" not in agent_lock:
        failures.append("Hermes source lock is missing the OC run ownership receipt extension")
    if "hermes/patches/agent/0002-api-server-structured-run-events.patch" not in agent_lock:
        failures.append("Hermes source lock is missing ordered replayable Tool trace events")
    if '"apply", "--check"' not in source_manager or "check=True" not in source_manager:
        failures.append("Resident Hermes patch drift does not fail source preparation closed")

    personal = (ROOT / "oc_app/capabilities/team/profiles/personal-assistant.md").read_text(encoding="utf-8")
    if "Hermes" in personal or "外部 Agent" not in personal:
        failures.append("Core personal-assistant is not provider-neutral")
    notebook = (ROOT / "hermes/profiles/notebook-editor.md").read_text(encoding="utf-8")
    information = (ROOT / "hermes/profiles/info-interaction-officer.md").read_text(encoding="utf-8")
    if "notebook" not in notebook.lower() or "Information" not in information:
        failures.append("Hermes-owned Profile prompts are incomplete")

    if failures:
        for failure in failures:
            print(f"FAIL {failure}")
        return 1

    print("PASS runtime ownership: Hermes owns its dependency closure; Core is provider-neutral; infra/ is retired")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
