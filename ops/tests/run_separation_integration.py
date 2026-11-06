"""Run offline Operations integration gates in an isolated task terminal."""
from pathlib import Path
import os
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]


def main():
    os.chdir(ROOT)
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    tests = [
        ["ops/generate_runtime.py"],
        ["ops/tests/selftest_deploy_plan.py"],
        ["ops/tests/selftest_startup_catalog.py"],
        ["ops/tests/selftest_provision_information.py"],
        ["ops/tests/selftest_provision_notebook.py"],
        ["ops/tests/selftest_provision_external_tools.py"],
        ["ops/tests/selftest_source_manager.py"],
        ["ops/tests/selftest_host_cron.py"],
        ["ops/tests/selftest_agentgateway_optional_secrets.py"],
        ["ops/tests/selftest_openviking_recovery_dispatch.py"],
        ["ops/tests/selftest_kanboard_recovery.py"],
        ["ops/tests/selftest_recovery.py"],
        ["ops/tests/selftest_final_recovery_review.py"],
        ["-m", "unittest", "ops.tests.test_external_agent_separation"],
        ["ops/generate_runtime.py", "--check"],
    ]
    results = []
    for args in tests:
        print("RUN", " ".join(args), flush=True)
        code = subprocess.call([sys.executable, *args], env=env)
        results.append((args, code))
        print("EXIT", code, flush=True)
    print("OPS_INTEGRATION_RESULTS", results, flush=True)
    audit_paths = ["ops", "hands/providers/omnigent/compose.yaml", "hands/remote_access",
                   "substrate", "oc_app/modules/notebook/providers/silverbullet/compose.yaml"]
    diff_code = subprocess.call(["git", "--no-pager", "-c", "core.autocrlf=false",
                                 "diff", "--check", "--", *audit_paths])
    print("SCOPED_DIFF_CHECK_EXIT", diff_code, flush=True)
    subprocess.call(["git", "--no-pager", "status", "--short", "--", *audit_paths])
    print("DOCKER_AVAILABLE", __import__("shutil").which("docker") is not None, flush=True)
    return int(bool(diff_code) or any(code for _, code in results))


if __name__ == "__main__":
    raise SystemExit(main())