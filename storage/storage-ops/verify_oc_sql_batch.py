#!/usr/bin/env python3
"""Run the P2a/P2b local-only regression batch with isolated configuration.

Run from the repository with .venv/bin/python (3.14), in WSL/Linux.
Does not start service/Panel/deployment stacks or inspect a configured live DB.
"""

from pathlib import Path
import os
import subprocess
import sys
import tempfile


REPO = Path(__file__).resolve().parents[2]
BUSINESS_CHECKS = (
    "check_information", "check_platform_boundaries", "check_task_join_persistence",
    "check_automation_control", "check_binding_migration", "check_workspace_runner_migration",
    "check_project_domain", "check_project_repository", "check_project_resources",
    "check_project_use_case", "check_project_workspace", "check_project_intent_domain",
    "check_project_intent_repository", "check_project_intent_use_cases",
    "check_project_knowledge_promotion", "check_project_adoption_contract",
    "check_project_adoption_saga", "check_message", "check_message_http",
    "check_message_command_http", "check_message_mcp",
    "check_message_migration",
    "check_message_notebook_retirement",
    "check_work_planning", "check_audit_domain", "check_account_domain", "check_account_recovery",
    "check_information_delivery", "check_runtime", "check_architecture_auth",
    "check_request_principal", "check_task_automation", "check_automation_messages",
    "check_message_producers",
    "check_dispatch_policy",
)


def main():
    if sys.version_info < (3, 14) or sys.platform != "linux":
        raise SystemExit("Use the repository .venv/bin/python 3.14 under WSL/Linux")
    cases = [(str(p.relative_to(REPO)), [str(p)])
             for p in sorted((REPO / "storage/storage-ops").glob("selftest_*.py"))]
    cases.extend((name, ["-m", "oc_app.tests." + name]) for name in BUSINESS_CHECKS)
    cases.append(("distribution.tests.selftest_project_binding",
                  ["-m", "distribution.tests.selftest_project_binding"]))
    failed = []
    with tempfile.TemporaryDirectory(prefix="oc-p2a-batch-", dir="/tmp") as temporary:
        # No ambient OC paths, ledger overrides, auth secrets or runtime tokens.
        environment = {key: value for key, value in os.environ.items() if not key.startswith("OC_")}
        environment.update(OC_STORAGE_ROOT=temporary,
                   OC_PLATFORM_ROOT=temporary + "/platform", TMPDIR="/tmp",
                   PYTHONPATH=str(REPO), PYTHONDONTWRITEBYTECODE="1")
        for name, arguments in cases:
            result = subprocess.run([sys.executable, "-B", *arguments], cwd=REPO,
                                    env=environment, text=True, stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT)
            print(("PASS " if result.returncode == 0 else "FAIL ") + name, flush=True)
            if result.returncode:
                failed.append(name)
                print(result.stdout, flush=True)
            elif name.endswith(("selftest_relational.py", "selftest_transactions.py")):
                print(result.stdout, flush=True)
    print(f"TOTAL {len(cases)} PASSED {len(cases) - len(failed)} FAILED {len(failed)}", flush=True)
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())
