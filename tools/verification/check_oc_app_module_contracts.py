#!/usr/bin/env python3
"""Run the stable behavioral contracts for every OC App owner module.

The migration-era gate used a frozen list of eleven citizens and eventually
started referring to deleted tests.  This terminal gate keeps only current
module contracts; migration inventories and retired import paths are enforced
by the architecture and dependency gates instead.
"""
from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path


REPO = Path(__file__).resolve().parents[2]
TEST_MODULES = (
    "check_account_domain",
    "check_account_recovery",
    "check_architecture_domain",
    "check_application_access_composition",
    "check_audit_domain",
    "check_authorization_application",
    "check_authorization_account_import",
    "check_authorization_architecture",
    "check_authorization_domain",
    "check_authorization_repository",
    "check_authorization_project_import",
    "check_information",
    "check_information_delivery",
    "check_information_enrichment",
    "check_live_access_context",
    "check_infra_domain",
    "check_message",
    "check_message_http",
    "check_message_command_http",
    "check_automation",
    "check_automation_mcp",
    "check_change_notices",
    "check_message_migration",
    "check_message_notebook_retirement",
    "check_mobile_push",
    "check_operations_domain",
    "check_plan_access",
    "check_system_roles",
    "check_tenant_access_administration",
    "check_project_domain",
    "check_project_resources",
    "check_project_tree_cutover",
    "check_project_access_matrix",
    "check_project_intent_domain",
    "check_reconciliation_contract",
    "check_reconciliation_saga",
    "check_work",
    "check_work_context",
    "check_work_leases",
    "check_work_lease_composition",
)


def main() -> int:
    failures: list[str] = []
    total = len(TEST_MODULES)
    for index, module in enumerate(TEST_MODULES, start=1):
        started = time.monotonic()
        print(f"[{index}/{total}] {module}", flush=True)
        result = subprocess.run(
            [sys.executable, "-m", f"oc_app.tests.{module}"],
            cwd=REPO,
            capture_output=True,
            text=True,
        )
        if result.returncode:
            details = (result.stdout + result.stderr).strip().replace("\n", " | ")
            failures.append(f"{module}: {details}")
            print(f"  FAIL ({time.monotonic() - started:.1f}s)", flush=True)
        else:
            print(f"  pass ({time.monotonic() - started:.1f}s)", flush=True)
    if failures:
        print("OC App module contracts: FAILED")
        print("\n".join(f"- {failure}" for failure in failures))
        return 1
    print(f"OC App module contracts: {len(TEST_MODULES)} owner-module checks pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
