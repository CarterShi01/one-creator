"""Local WP12 receipt runner; execute using native sibling Python environment.

PYTHONPATH must put the sibling Contexture checkout and this OC worktree first.
OC's existing site-packages may follow for service composition dependencies.
No package installation, production source-lock change or business write occurs.
"""

import hashlib
import json
from pathlib import Path
import subprocess
import sys


def main():
    root = Path(__file__).resolve().parents[2]
    out = root / "output"
    files = ["oc_app/bootstrap/graph_runtime.py", "oc_app/bootstrap/service.py",
             "oc_app/architecture/application.py", "oc_app/tests/test_graph_bootstrap.py",
             "oc_app/tests/measure_graph_bootstrap.py", "oc_app/tests/run_graph_bootstrap_verification.py"]
    def hashes():
        return {name: hashlib.sha256((root / name).read_bytes()).hexdigest() for name in files}
    before = hashes()
    rows = []
    for label, command in (
        ("focused", [sys.executable, "-B", "-m", "unittest", "oc_app.tests.test_graph_bootstrap", "-v"]),
        ("inventory", [sys.executable, "-B", "-m", "oc_app.tests.measure_graph_bootstrap"]),
        ("diffcheck", ["git", "--no-pager", "diff", "--check"]),
    ):
        with (out / ("wp12-receipt-" + label + ".log")).open("w") as stream:
            result = subprocess.run(command, cwd=root, stdout=stream, stderr=subprocess.STDOUT)
        rows.append({"gate": label, "exit": result.returncode})
    lock = "oc_app/runtime/contexture.source.lock.yaml"
    lock_before = subprocess.check_output(["git", "show", "HEAD:" + lock], cwd=root)
    lock_unchanged = lock_before == (root / lock).read_bytes()
    status = subprocess.check_output(["git", "--no-pager", "status", "--porcelain"], cwd=root, text=True)
    receipt = {"baseline": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip(),
               "python": sys.executable, "gates": rows, "hashes": hashes(),
               "sources_stable_during_verification": before == hashes(),
               "production_source_lock_unchanged": lock_unchanged, "status": status,
               "temporary_tasks_removed": not (root / ".vscode/tasks.json").exists()}
    (out / "wp12-verification-receipt.json").write_text(json.dumps(receipt, indent=2))
    print(json.dumps(receipt, indent=2))
    return int(any(row["exit"] for row in rows) or not lock_unchanged or before != hashes())


if __name__ == "__main__":
    raise SystemExit(main())