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


def materialized_python_sources() -> list[str]:
    """Resolve locked runtime sources from the same authority as deploy."""
    result = subprocess.run(
        [sys.executable, "ops/source_manager.py", "path", "--environment", "core", "--id", "contexture"],
        cwd=REPO,
        text=True,
        capture_output=True,
    )
    if result.returncode:
        raise RuntimeError(
            "could not resolve the locked Contexture source for verification: "
            f"{result.stderr.strip()}"
        )
    source = Path(result.stdout.strip()).resolve()
    # A patched lock resolves to a managed materialization; a patch-free lock
    # resolves to the exact clean Git checkout already validated by
    # source_manager.  Both are authoritative deployment inputs.
    if not (source / ".oc-source.json").is_file() and not (source / ".git").exists():
        raise RuntimeError(f"Contexture source is not managed by its source lock: {source}")
    return [str(source)]


def commands(mode: str, report: Path) -> list[tuple[str, list[str], int]]:
    py = sys.executable
    offline = [
        # The real-browser journey suite is deliberately serial and includes
        # long-running Resident, Prefect, and Project Resource workflows. A
        # clean full run now exceeds 30 minutes, so the stage budget must cover
        # the suite instead of terminating the final journey mid-cleanup.
        ("golden-contracts", ["bash", "e2e/run.sh", "check", "--all"], 5400),
        ("domain-layout", [py, "tools/verification/check_domain_layout.py"], 60),
        ("oc-app-architecture", [py, "tools/architecture/check_oc_app_architecture.py"], 60),
        ("oc-app-contracts", [py, "tools/architecture/check_oc_app_contracts.py"], 180),
        ("vertical-ownership", [py, "tools/architecture/check_vertical_ownership.py"], 60),
        ("external-agent-core-exit", [py, "tools/verification/check_external_agent_core_exit.py"], 60),
        # This stage starts one isolated interpreter per owner-module contract.
        # A clean local run is currently ~200 seconds; retain isolation and
        # budget for slower CI hosts instead of misclassifying timeout as a
        # behavioral failure.
        ("oc-app-module-contracts", [py, "tools/verification/check_oc_app_module_contracts.py"], 600),
        ("contexture-application", ["uv", "run", "contexture", "check"], 180),
        ("architecture-disclosure", [py, "-m", "oc_app.tests.check_architecture_disclosure"], 180),
        ("architecture-service", [py, "-m", "oc_app.tests.check_architecture_service"], 180),
        ("architecture-auth", [py, "-m", "oc_app.tests.check_architecture_auth"], 180),
        ("mcp-role-map", [py, "tools/architecture/generate_mcp_role_map.py", "--check"], 180),
        ("node-catalog-introspection", [py, "-m", "oc_app.tests.check_node_catalog_introspection"], 180),
        ("oc-app-root", [py, "-m", "oc_app.tests.check_application_root"], 180),
        ("oc-routing-surface", [py, "-m", "oc_app.tests.check_routing_surface"], 180),
        ("oc-routing-evaluator", [py, "tools/verification/evaluate_oc_routing.py", "--selftest"], 60),
        ("oc-app-runtime-http", [py, "-m", "oc_app.tests.check_runtime_http"], 180),
        ("oc-app-runtime-provider", [py, "-m", "oc_app.tests.check_runtime_provider"], 180),
        ("oc-app-hands-control-cards", [py, "-m", "oc_app.tests.check_hands_control_cards"], 180),
        ("oc-app-runtime-center", [py, "-m", "oc_app.tests.check_runtime_center"], 180),
        ("oc-app-task-execution", [py, "-m", "oc_app.tests.check_task_execution"], 180),
        ("oc-app-prefect-control", [py, "-m", "oc_app.tests.check_prefect_control"], 180),
        ("oc-app-runtime-host-http", [py, "-m", "oc_app.tests.check_runtime_host_http"], 180),
        ("oc-app-work", [py, "-m", "oc_app.tests.check_work"], 180),
        ("oc-app-work-planning", [py, "-m", "oc_app.tests.check_work_planning"], 180),
        ("oc-app-work-context", [py, "-m", "oc_app.tests.check_work_context"], 180),
        ("oc-app-work-leases", [py, "-m", "oc_app.tests.check_work_leases"], 180),
        ("oc-app-work-lease-composition",
         [py, "-m", "oc_app.tests.check_work_lease_composition"], 180),
        ("oc-app-task-sessions", [py, "-m", "oc_app.tests.check_task_sessions"], 180),
        ("oc-app-task-automation", [py, "-m", "oc_app.tests.check_task_automation"], 180),
        ("oc-app-human-wait-cycles", [py, "-m", "oc_app.tests.check_human_wait_cycles"], 180),
        ("oc-app-work-architecture", [py, "-m", "oc_app.tests.check_work_architecture"], 180),
        ("oc-app-team", [py, "-m", "oc_app.tests.check_team_domain"], 180),
        ("oc-app-schedule", [py, "-m", "oc_app.tests.check_schedule_domain"], 180),
        ("source-reconciliation-contract", [py, "-m", "oc_app.tests.check_reconciliation_contract"], 180),
        ("source-reconciliation-saga", [py, "-m", "oc_app.tests.check_reconciliation_saga"], 180),
        ("single-facade-host", [py, "-m", "oc_app.tests.check_single_facade_host"], 180),
        ("public-gateway-surface", [py, "-m", "oc_app.tests.check_public_surface"], 60),
        ("account-credentials", [py, "-m", "oc_app.tests.check_account_credentials"], 180),
        ("account-mcp-oauth", [py, "-m", "oc_app.tests.check_account_oauth"], 180),
        ("mcp-oauth-http", [py, "-m", "oc_app.tests.check_mcp_oauth_http"], 180),
        ("distribution-facade", [py, "-m", "oc_app.tests.check_distribution_facade"], 180),
        ("distribution-entrypoints", [py, "-m", "unittest", "oc_app.tests.test_distribution_entrypoints"], 60),
        ("product-topology", [py, "-m", "oc_app.tests.check_product_topology"], 180),
        ("human-single-facade", [py, "-m", "oc_app.tests.check_human_single_facade"], 300),
        ("capability-manifest", [py, "tools/distribution/compile_capability_manifest.py", "--check"], 300),
        ("client-release-freshness", [py, "distribution/package/build_client.py", "--check"], 300),
        ("runtime-release-freshness", [py, "distribution/package/build_release.py", "--profile", "runtime", "--check"], 600),
        ("architecture-release-freshness", [py, "distribution/package/build_release.py", "--profile", "architecture", "--check"], 600),
        ("distribution-contract", [py, "distribution/tests/selftest_v2.py"], 600),
        ("architecture-profile", [py, "distribution/tests/selftest_architecture_profile.py"], 600),
        ("client-mcp-bridge", [py, "distribution/tests/selftest_client_mcp_bridge.py"], 180),
        ("client-mcp-registration", [py, "distribution/tests/selftest_mcp_registration.py"], 180),
        ("client-agent-adapters", [py, "distribution/tests/selftest_agent_adapters.py"], 180),
        ("agent-adapter-admission", [py, "-m", "oc_app.tests.check_agent_adapter_admission"], 180),
        ("client-credential-lifecycle", [py, "distribution/tests/selftest_credential_lifecycle.py"], 180),
        ("codex-mcp-lifecycle", [py, "distribution/tests/selftest_codex_mcp_lifecycle.py"], 180),
        ("windows-claude-wsl-bootstrap", [py, "distribution/tests/check_windows_claude_wsl_bootstrap.py"], 60),
        ("client-state-migration", [py, "distribution/tests/selftest_client_state_migration.py"], 180),
        ("project-binding", [py, "distribution/tests/selftest_project_binding.py"], 180),
        ("project-binding-writers", [py, "distribution/tests/check_project_binding_writers.py"], 60),
        ("project-adoption-probe", [py, "distribution/tests/selftest_project_adoption_probe.py"], 180),
        # The public Adoption surface is retired, but its zero-data recovery
        # assets remain until the compatibility tables are physically removed.
        ("project-adoption-contract", [py, "oc_app/tests/check_project_adoption_contract.py"], 180),
        ("project-adoption-saga", [py, "oc_app/tests/check_project_adoption_saga.py"], 180),
        ("single-facade-bootstrap", [py, "distribution/tests/selftest_single_facade_bootstrap.py"], 300),
        ("module-dependencies", [py, "tools/verification/check_agent_interface_dependencies.py"], 180),
        ("vertical-ownership", [py, "tools/architecture/check_vertical_ownership.py"], 180),
        ("source-locks", [py, "ops/source_manager.py", "validate-locks"], 180),
        ("omnigent-agent-materialization", [py, "hands/providers/omnigent/tests/selftest_agent_materialization.py"], 180),
        ("omnigent-agent-bundles", [py, "hands/providers/omnigent/materialize_agents.py", "--check"], 60),
        ("source-manager-selftest", [py, "ops/tests/selftest_source_manager.py"], 180),
        ("deployment-plan-selftest", [py, "ops/tests/selftest_deploy_plan.py"], 180),
        ("external-tool-provisioning", [py, "ops/tests/selftest_provision_external_tools.py"], 60),
        ("agentgateway-optional-secrets", [py, "ops/tests/selftest_agentgateway_optional_secrets.py"], 60),
        ("startup-catalog-selftest", [py, "ops/tests/selftest_startup_catalog.py"], 180),
        ("generated-runtime", [py, "ops/generate_runtime.py", "--check"], 180),
        ("final-architecture", [py, "tools/verification/check_final_architecture_readiness.py"], 180),
        ("repository-hygiene", [py, "tools/verification/check_repository_hygiene.py"], 60),
    ]
    install = [("native-target-install", [py, "distribution/tests/selftest_native_install.py"], 1800)]
    live = [("live-agent-interface", [py, "tools/verification/check_live_agent_interface.py",
                                       "--app-base", os.environ.get("OC_APP_BASE_URL", "http://127.0.0.1:8932"),
                                       "--out", str(report / "live-interface.json")], 600)]
    release = [
        ("persona-journeys-full", ["bash", "e2e/run.sh", "release", "--all"], 5400),
    ]
    selected = list(offline)
    if mode in {"install", "live", "hand", "release"}:
        selected += install
    if mode in {"live", "hand", "release"}:
        selected += live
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
    # A caller-provided relative receipt directory must not become a relative
    # OC_STORAGE_ROOT in the Contexture check below.  Resolve once at the CLI
    # boundary so every child command receives stable absolute evidence paths.
    report = Path(
        args.report_dir or REPO / ".oc" / "verification" / f"{stamp}-{args.mode}"
    ).resolve()
    report.mkdir(parents=True, exist_ok=True)
    receipt = {"schema": "oc.agent-interface-gate/1", "mode": args.mode,
               "started_at": dt.datetime.now(dt.timezone.utc).isoformat(), "steps": []}
    receipt_path = report / "receipt.json"
    atomic_json(receipt_path, receipt)
    child_env = os.environ.copy()
    inherited_pythonpath = child_env.get("PYTHONPATH")
    python_paths = [str(REPO), *materialized_python_sources()]
    if inherited_pythonpath:
        python_paths.append(inherited_pythonpath)
    child_env["PYTHONPATH"] = os.pathsep.join(python_paths)
    for label, command, timeout in commands(args.mode, report):
        print(f"\n== {label} ==", flush=True)
        started = dt.datetime.now(dt.timezone.utc)
        log_path = report / f"{len(receipt['steps']) + 1:02d}-{label}.log"
        command_env = child_env.copy()
        if label == "contexture-application":
            command_env["OC_STORAGE_ROOT"] = str(report / "contexture-storage")
        with log_path.open("w", encoding="utf-8") as log:
            process = subprocess.Popen(["timeout", str(timeout), *command], cwd=REPO, env=command_env,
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
