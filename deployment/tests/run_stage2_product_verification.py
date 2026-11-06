"""Offline stage-2 owned checks; retains independent results even during migration."""
from __future__ import annotations

import json
import ast
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]


def main() -> int:
    logs = Path(tempfile.mkdtemp(prefix="oc-stage2-product-"))
    owned = ["deployment/product_sources.py", "deployment/tests/check_product_staging.py",
             "deployment/tests/run_stage2_product_verification.py",
             "tools/verification/product_artifact_gate.py",
             "tools/verification/test_product_artifact_gate.py",
             "tools/verification/product_source_boundary.py"]
    for name in owned:
        ast.parse((ROOT / name).read_bytes(), filename=name)
    print("OWNED_SYNTAX_PASS", len(owned), flush=True)
    environment = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    commands = [
        [sys.executable, "-B", "tools/verification/test_product_artifact_gate.py"],
        [sys.executable, "-B", "tools/verification/product_source_boundary.py"],
        [sys.executable, "-B", "tools/verification/product_artifact_gate.py", "--source"],
        [sys.executable, "-B", "-u", "deployment/tests/check_product_staging.py",
         "--contexture-source", "vendor/contexture", "--receipts-directory", str(logs / "trusted-receipts"),
         "--deployment-suite"],
        ["git", "--no-pager", "diff", "--check", "--", "deployment", ".dockerignore",
         ".github/workflows/release.yml", "tools/verification/product_artifact_gate.py",
         "tools/verification/test_product_artifact_gate.py", "tools/verification/product_source_boundary.py"],
    ]
    results = []
    for index, command in enumerate(commands):
        output = logs / f"{index}.log"
        print("RUN", command, "LOG", output, flush=True)
        with output.open("w") as stream:
            code = subprocess.call(command, cwd=ROOT, env=environment,
                                   stdout=stream, stderr=subprocess.STDOUT)
        results.append({"command": command, "exit": code, "log": str(output)})
        print("RESULT", code, output, flush=True)
    (logs / "results.json").write_text(json.dumps(results, indent=2) + "\n")
    print("STAGE2_PRODUCT_RESULTS", logs / "results.json", flush=True)
    return int(any(row["exit"] for row in results))


if __name__ == "__main__":
    raise SystemExit(main())