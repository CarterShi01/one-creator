#!/usr/bin/env python3
"""Layered verification orchestrator for the Agent interface compiler."""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]


def commands(mode: str, report: Path) -> list[tuple[str, list[str], int]]:
    py = sys.executable
    offline = [
        ("e2e-catalog-audit", ["bash", "e2e/run.sh", "audit"], 300),
        ("domain-layout", [py, "tools/verification/check_domain_layout.py"], 60),
        ("oc-app-architecture", [py, "tools/architecture/check_oc_app_architecture.py"], 60),
        ("oc-app-contracts", [py, "tools/architecture/check_oc_app_contracts.py"], 180),
        ("vertical-ownership", [py, "tools/architecture/check_vertical_ownership.py"], 60),
        ("oc-app-module-contracts", [py, "tools/verification/check_oc_app_module_contracts.py"], 180),
        ("contexture-application", ["uv", "run", "contexture", "check"], 180),
        ("architecture-disclosure", [py, "-m", "oc_app.tests.check_architecture_disclosure"], 180),
        ("architecture-service", [py, "-m", "oc_app.tests.check_architecture_service"], 180),
        ("architecture-auth", [py, "-m", "oc_app.tests.check_architecture_auth"], 180),
        ("mcp-role-map", [py, "tools/architecture/generate_mcp_role_map.py", "--check"], 180),
        ("oc-app-root", [py, "-m", "oc_app.tests.check_application_root"], 180),
        ("oc-app-runtime-http", [py, "-m", "oc_app.tests.check_runtime_http"], 180),
        ("oc-app-runtime-provider", [py, "-m", "oc_app.tests.check_runtime_provider"], 180),
        ("oc-app-runtime-bindings", [py, "-m", "oc_app.tests.check_runtime_bindings"], 180),
        ("oc-app-work-execution-orchestration", [py, "-m", "oc_app.tests.check_runtime_orchestration"], 180),
        ("oc-app-runtime-activity", [py, "-m", "oc_app.tests.check_runtime_activity_projection"], 180),
        ("oc-app-runtime-agent-spec", [py, "-m", "oc_app.tests.check_runtime_agent_spec"], 180),
        ("oc-app-runtime-host-http", [py, "-m", "oc_app.tests.check_runtime_host_http"], 180),
        ("oc-app-runtime-policy-migration", [py, "-m", "oc_app.tests.check_runtime_policy_migration"], 180),
        ("oc-app-team", [py, "-m", "oc_app.tests.check_team_domain"], 180),
        ("oc-app-work-execution", [py, "-m", "oc_app.tests.check_work_execution_controller"], 180),
        ("oc-app-schedule", [py, "-m", "oc_app.tests.check_schedule_domain"], 180),
        ("oc-app-conversation", [py, "-m", "oc_app.tests.check_conversation_domain"], 180),
        ("single-facade-host", [py, "-m", "oc_app.tests.check_single_facade_host"], 180),
        ("account-credentials", [py, "-m", "oc_app.tests.check_account_credentials"], 180),
        ("distribution-facade", [py, "-m", "oc_app.tests.check_distribution_facade"], 180),
        ("runner-rest", [py, "-m", "oc_app.tests.check_runner_http"], 180),
        ("runner-stale-flow", [py, "-m", "oc_app.tests.check_runner_stale_flow"], 180),
        ("hermes-agent-runs", [py, "-m", "oc_app.tests.check_hermes_run_integration"], 180),
        ("resident-hermes-topology", [py, "-m", "oc_app.tests.check_resident_hermes_topology"], 180),
        ("panel-single-facade", [py, "-m", "oc_app.tests.check_panel_single_facade"], 300),
        ("capability-manifest", [py, "tools/distribution/compile_capability_manifest.py", "--check"], 300),
        ("client-release-freshness", [py, "distribution/package/build_client.py", "--check"], 300),
        ("omnigent-completion-matrix", [py, "tools/verification/check_omnigent_completion_matrix.py"], 60),
        ("distribution-contract", [py, "distribution/tests/selftest_v2.py"], 600),
        ("architecture-profile", [py, "distribution/tests/selftest_architecture_profile.py"], 600),
        ("client-mcp-bridge", [py, "distribution/tests/selftest_client_mcp_bridge.py"], 180),
        ("client-state-migration", [py, "distribution/tests/selftest_client_state_migration.py"], 180),
        ("project-binding", [py, "distribution/tests/selftest_project_binding.py"], 180),
        ("project-binding-writers", [py, "distribution/tests/check_project_binding_writers.py"], 60),
        ("project-adoption-probe", [py, "distribution/tests/selftest_project_adoption_probe.py"], 180),
        ("project-adoption-contract", [py, "oc_app/tests/check_project_adoption_contract.py"], 180),
        ("project-adoption-saga", [py, "oc_app/tests/check_project_adoption_saga.py"], 180),
        ("single-facade-bootstrap", [py, "distribution/tests/selftest_single_facade_bootstrap.py"], 300),
        ("runner-contract", [py, "hands/runner/tests/selftest_release.py"], 300),
        ("runner-release-freshness", [py, "hands/runner/package/build_release.py", "--check"], 300),
        ("runner-agent-control", [py, "distribution/tests/selftest_runner_agent_control.py"], 180),
        ("runner-rest-client", [py, "hands/runner/tests/selftest_oc_app_client.py"], 180),
        ("runner-presence", [py, "-m", "hands.runner.tests.selftest_presence"], 180),
        ("runner-routing", [py, "-m", "hands.runner.tests.selftest_routing"], 180),
        ("runner-acp-driver", [py, "-m", "hands.runner.tests.selftest_acp_driver"], 180),
        ("runner-omnigent-driver", [py, "-m", "hands.runner.tests.selftest_omnigent_driver"], 180),
        ("runner-omnigent-session-bundle", [py, "-m", "hands.runner.tests.selftest_omnigent_session_bundle"], 180),
        ("runner-omnigent-orchestration", [py, "-m", "hands.runner.tests.selftest_omnigent_orchestration"], 180),
        ("runner-project-rollout", [py, "-m", "hands.runner.tests.selftest_project_rollout"], 180),
        ("runner-tool-policy", [py, "-m", "hands.runner.tests.selftest_tool_policy"], 180),
        ("omnigent-agent-spec-materializer", [py, "hands/providers/omnigent/tests/selftest_omnigent_agent_spec.py"], 180),
        ("module-dependencies", [py, "tools/verification/check_agent_interface_dependencies.py"], 180),
        ("vertical-ownership", [py, "tools/architecture/check_vertical_ownership.py"], 180),
        ("generated-runtime", [py, "ops/generate_runtime.py", "--check"], 180),
        ("final-architecture", [py, "tools/verification/check_final_architecture_readiness.py"], 180),
        ("repository-hygiene", [py, "tools/verification/check_repository_hygiene.py"], 60),
    ]
    install = [("native-target-install", [py, "distribution/tests/selftest_native_install.py"], 1800)]
    live = [("live-agent-interface", [py, "tools/verification/check_live_agent_interface.py",
                                       "--app-base", os.environ.get("OC_APP_BASE_URL", "http://127.0.0.1:8932"),
                                       "--out", str(report / "live-interface.json")], 600)]
    hand = [("hand-smoke", ["bash", "e2e/run.sh", "live", "--only", "CC01,CC07,TM01"], 1200)]
    release = [
        ("e2e-dry", ["bash", "e2e/run.sh", "dry"], 3600),
        ("runner-zone0", ["bash", "e2e/run.sh", "runner", "zone0"], 1800),
        ("golden-journeys-full", ["bash", "e2e/run.sh", "golden", "--mode", "full"], 5400),
    ]
    selected = list(offline)
    if mode in {"install", "live", "hand", "release"}:
        selected += install
    if mode in {"live", "hand", "release"}:
        selected += live
    if mode in {"hand", "release"}:
        selected += hand
    if mode == "release":
        selected += release
    return selected


def atomic_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    os.replace(temporary, path)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("offline", "install", "live", "hand", "release"))
    parser.add_argument("--report-dir")
    args = parser.parse_args()
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    report = Path(args.report_dir or REPO / ".oc" / "verification" / f"{stamp}-{args.mode}")
    report.mkdir(parents=True, exist_ok=True)
    receipt = {"schema": "oc.agent-interface-gate/1", "mode": args.mode,
               "started_at": dt.datetime.now(dt.timezone.utc).isoformat(), "steps": []}
    receipt_path = report / "receipt.json"
    atomic_json(receipt_path, receipt)
    child_env = os.environ.copy()
    inherited_pythonpath = child_env.get("PYTHONPATH")
    child_env["PYTHONPATH"] = (
        str(REPO) + (os.pathsep + inherited_pythonpath if inherited_pythonpath else "")
    )
    for label, command, timeout in commands(args.mode, report):
        print(f"\n== {label} ==", flush=True)
        started = dt.datetime.now(dt.timezone.utc)
        log_path = report / f"{len(receipt['steps']) + 1:02d}-{label}.log"
        with log_path.open("w", encoding="utf-8") as log:
            process = subprocess.Popen(["timeout", str(timeout), *command], cwd=REPO, env=child_env,
                                       text=True,
                                       stdout=subprocess.PIPE,
                                       stderr=subprocess.STDOUT, bufsize=1)
            assert process.stdout is not None
            for line in process.stdout:
                print(line, end="", flush=True)
                log.write(line)
            returncode = process.wait()
        finished = dt.datetime.now(dt.timezone.utc)
        step = {"name": label, "command": command, "status": "pass" if returncode == 0 else "fail",
                "returncode": returncode, "started_at": started.isoformat(),
                "finished_at": finished.isoformat(), "duration_seconds": (finished - started).total_seconds(),
                "log": log_path.name}
        receipt["steps"].append(step)
        atomic_json(receipt_path, receipt)
        if returncode:
            receipt["status"] = "fail"; receipt["finished_at"] = finished.isoformat()
            atomic_json(receipt_path, receipt)
            print(f"\n✗ gate failed at {label}; receipt={receipt_path}")
            return returncode
    receipt["status"] = "pass"
    receipt["finished_at"] = dt.datetime.now(dt.timezone.utc).isoformat()
    atomic_json(receipt_path, receipt)
    print(f"\n✓ agent interface {args.mode} gate passed; receipt={receipt_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
