#!/usr/bin/env python3
"""P2c isolated file regressions, followed by the complete P2a/P2b batch."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

REPO = Path(__file__).resolve().parents[2]
CHECKS = (
    "check_desk_domain", "check_desk_use_cases", "check_context_role", "check_work_context",
    "check_memory_use_cases", "check_memory_append_domain", "check_notebook_adapter",
    "check_notebook_domain", "check_notebook_surface", "check_platform_boundaries",
)
CONTENT_CHECKS = (
    "storage.providers.openviking.test_openviking",
    "storage.providers.openviking.test_operations",
    "storage.providers.openviking.test_pack",
    "storage.providers.openviking.test_recovery",
    "oc_app.tests.check_openviking_content",
    "oc_app.tests.check_content_retirement",
    "oc_app.tests.check_managed_content",
    "oc_app.tests.check_content_search",
)


def main():
    if sys.platform != "linux" or sys.version_info < (3, 14):
        raise SystemExit("Use WSL/Linux repository Python 3.14")
    failed = []
    with tempfile.TemporaryDirectory(prefix="oc-p2c-batch-", dir="/tmp") as temporary:
        env = {key: value for key, value in os.environ.items() if not key.startswith("OC_")}
        env.update(OC_STORAGE_ROOT=temporary, OC_PLATFORM_ROOT=temporary + "/platform",
                   OC_NOTEBOOK_DIR=temporary + "/vault", HOME=temporary + "/home",
                   TMPDIR="/tmp", PYTHONPATH=str(REPO), PYTHONDONTWRITEBYTECODE="1")
        modules = tuple("oc_app.tests." + name for name in CHECKS) + CONTENT_CHECKS
        for name in modules:
            result = subprocess.run([sys.executable, "-B", "-m", name],
                                    cwd=REPO, env=env, text=True, stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT)
            print(("PASS " if result.returncode == 0 else "FAIL ") + name, flush=True)
            if result.returncode:
                failed.append(name)
                print(result.stdout, flush=True)
        # General FileStore and recovery coverage remains in the dynamic batch;
        # content authority contracts run above against OpenViking, not local Desk.
        result = subprocess.run([sys.executable, "-B", "storage/storage-ops/verify_oc_sql_batch.py"],
                                cwd=REPO, env=env)
        if result.returncode:
            failed.append("complete SQL/storage batch")
    print(f"FILE BUSINESS {len(CHECKS)}; CONTENT {len(CONTENT_CHECKS)}; FAILED {failed}", flush=True)
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())