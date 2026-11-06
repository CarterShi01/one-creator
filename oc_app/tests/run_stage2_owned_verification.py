"""Offline OC/storage stage-two checks; no changes to deployment or user state."""
import ast
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]

def main():
    os.chdir(ROOT)
    evidence = Path(tempfile.mkdtemp(prefix="oc-stage2-owned-", dir="/tmp"))
    print("EVIDENCE", evidence, flush=True)
    edges = []
    for base in ("oc_app", "storage"):
        for path in (ROOT / base).rglob("*.py"):
            tree = ast.parse(path.read_bytes(), filename=str(path))
            for node in ast.walk(tree):
                names = ([node.module or ""] if isinstance(node, ast.ImportFrom)
                    else [a.name for a in node.names] if isinstance(node, ast.Import) else [])
                if any(n.split(".")[0] == "hermes" for n in names):
                    edges.append([str(path.relative_to(ROOT)), node.lineno, names])
    print("OC_STORAGE_HERMES_IMPORTS", json.dumps(edges), flush=True)
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONUNBUFFERED="1")
    env.pop("PYTHONPATH", None)
    source = subprocess.run([sys.executable, "ops/source_manager.py", "path", "--id", "contexture"],
        capture_output=True, text=True, env=env)
    source.check_returncode()
    env["PYTHONPATH"] = source.stdout.strip().splitlines()[-1] + os.pathsep + str(ROOT)
    cases = [["-m", "unittest", "-v", "oc_app.tests.test_resident_public_mcp"],
        ["-m", "unittest", "-v", "oc_app.tests.test_product_provider_separation"],
        ["-m", "oc_app.tests.check_resident_surface"],
        ["-m", "oc_app.tests.check_resident_reports"],
        ["-m", "oc_app.tests.check_schedule_domain"],
        ["storage/storage-ops/selftest_layout.py"],
        ["storage/storage-ops/selftest_account_schedule.py"],
        ["storage/storage-ops/selftest_team_usage.py"],
        ["storage/storage-ops/selftest_doctor.py"],
        ["storage/storage-ops/selftest_final_files_review.py"],
        ["storage/storage-ops/selftest_backup_snapshot.py"],
        ["-m", "oc_app.tests.check_application_root"],
        ["-m", "unittest", "-v", "hermes.tests.integration.test_resident_public_mcp"],
        ["-m", "hermes.tests.integration.check_reported_outbox"],
        ["-m", "hermes.tests.integration.check_reported_domain"],
        ["-m", "oc_app.tests.check_product_without_external_agent"]]
    results = []
    for index, args in enumerate(cases):
        log = evidence / (str(index) + ".log")
        start = time.monotonic()
        print("RUN", index, args, flush=True)
        with log.open("w") as stream:
            done = subprocess.run([sys.executable, "-B", *args], env=env,
                stdout=stream, stderr=subprocess.STDOUT)
        row = dict(index=index, args=args, exit=done.returncode,
               seconds=round(time.monotonic() - start, 3), log=str(log))
        results.append(row)
        print("RESULT", json.dumps(row), flush=True)
        print(log.read_text()[-6000:], flush=True)
        (evidence / "results.json").write_text(json.dumps(results, indent=2))
    summary = dict(passed=sum(row["exit"] == 0 for row in results),
                   failed=sum(row["exit"] != 0 for row in results),
                   hermes_imports=edges, evidence=str(evidence), complete=len(results) == 16)
    (evidence / "summary.json").write_text(json.dumps(summary, indent=2))
    print("STAGE2_OWNED_OUTCOME", json.dumps(summary), flush=True)
    return int(bool(edges) or summary["failed"] or not summary["complete"])

if __name__ == "__main__":
    raise SystemExit(main())