"""Offline stage-one verification; per-entry durable logs, no generation/deploy."""
from pathlib import Path
import ast
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]


def main():
    os.chdir(ROOT)
    evidence = Path(tempfile.mkdtemp(prefix="oc-stage1-final-", dir="/tmp"))
    print("EVIDENCE_DIRECTORY", evidence, flush=True)
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONUNBUFFERED="1")
    env.pop("PYTHONPATH", None)
    source = subprocess.run([sys.executable, "-B", "ops/source_manager.py", "path", "--id", "contexture"], env=env, text=True, capture_output=True)
    print("SOURCE_PATH", source.returncode, source.stdout, source.stderr, flush=True)
    source.check_returncode()
    materialized = Path(source.stdout.strip().splitlines()[-1])
    sys.path.insert(0, str(ROOT))
    from ops.source_manager import load_locks
    lock = next(item for item in load_locks("core") if item.id == "contexture")
    for name, path in (("vendor", lock.checkout), ("materialized", materialized), ("sibling", ROOT.parent / "contexture-mcp")):
        head = subprocess.check_output(["git", "--no-pager", "-C", str(path), "rev-parse", "HEAD"], text=True).strip()
        print("SOURCE_HEAD", name, head, flush=True)
        assert head == lock.commit, (name, head, lock.commit)
    env["PYTHONPATH"] = str(materialized) + os.pathsep + str(ROOT)
    commands = [["storage/storage-ops/selftest_layout.py"], ["-m", "unittest", "-v", "oc_app.tests.test_product_provider_separation"], ["-m", "unittest", "-v", "oc_app.tests.test_resident_public_mcp"], ["oc_app/tests/check_resident_domain.py"], ["oc_app/tests/check_resident_surface.py"], ["oc_app/tests/check_resident_reports.py"], ["ops/generate_runtime.py", "--check"]]
    commands += [["ops/tests/" + name + ".py"] for name in ("selftest_deploy_plan", "selftest_startup_catalog", "selftest_provision_information", "selftest_provision_notebook", "selftest_provision_external_tools", "selftest_source_manager", "selftest_host_cron", "selftest_agentgateway_optional_secrets", "selftest_openviking_recovery_dispatch", "selftest_kanboard_recovery", "selftest_recovery", "selftest_final_recovery_review")]
    commands += [["-m", "unittest", "-v", "ops.tests.test_hermes_separation"], ["ops/generate_runtime.py", "--check"]]
    results = []
    for index, args in enumerate(commands, 1):
        path = ROOT / args[0]
        if index == 1:
            ast.parse(path.read_bytes(), filename=str(path))
            print("LAYOUT_DISK_AST_PASS", hashlib.sha256(path.read_bytes()).hexdigest(), flush=True)
        logfile = evidence / ("%02d.log" % index)
        start = time.monotonic()
        print("RUN", index, [sys.executable, "-B", *args], flush=True)
        with logfile.open("w") as stream:
            done = subprocess.run([sys.executable, "-B", *args], env=env, stdout=stream, stderr=subprocess.STDOUT)
        print(logfile.read_text(), flush=True)
        results.append(dict(index=index, args=args, exit=done.returncode, seconds=round(time.monotonic() - start, 3), log=str(logfile)))
        (evidence / "results.json").write_text(json.dumps(results, indent=2))
        print("RESULT", json.dumps(results[-1]), flush=True)
    print("STAGE1_FINAL_OUTCOME", json.dumps(dict(passed=sum(row["exit"] == 0 for row in results), failed=sum(row["exit"] != 0 for row in results), evidence=str(evidence))), flush=True)
    return int(any(row["exit"] for row in results))


if __name__ == "__main__":
    raise SystemExit(main())
