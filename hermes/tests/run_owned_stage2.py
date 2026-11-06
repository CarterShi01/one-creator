"""Serial offline verification for Hermes source separation; no deployment."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]


def main():
    logs = Path(tempfile.mkdtemp(prefix="hermes-owned-stage2-"))
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    env["PYTHONPATH"] = str(ROOT / "vendor/contexture") + os.pathsep + str(ROOT)
    checks = [
        ("boundary", ["tools/verification/product_source_boundary.py"]),
        ("manifest-source", ["tools/verification/product_artifact_gate.py", "--source"]),
        ("mock-regression", ["hermes/tests/run_separation.py"]),
        ("public-mcp", ["-m", "unittest", "-v", "hermes.tests.integration.test_resident_public_mcp"]),
        ("reported-outbox", ["-m", "hermes.tests.integration.check_reported_outbox"]),
        ("reported-domain", ["-m", "hermes.tests.integration.check_reported_domain"]),
        ("standalone", ["-m", "unittest", "-v", "hermes.tests.test_standalone_source"]),
        ("fresh-patches", ["hermes/tests/check_native_patch.py"]),
        ("generator", ["hermes/tests/check_generated.py"]),
    ]
    rows = []
    print("HERMES_OWNED_EVIDENCE", logs, flush=True)
    print("HEAD", subprocess.check_output(
        ["git", "--no-pager", "rev-parse", "--short", "HEAD"], cwd=ROOT, text=True).strip(), flush=True)
    for name, args in checks:
        start = time.monotonic()
        path = logs / (name + ".log")
        with path.open("w") as stream:
            result = subprocess.run([sys.executable, "-B", *args], cwd=ROOT, env=env,
                                    stdout=stream, stderr=subprocess.STDOUT)
        row = dict(name=name, exit=result.returncode, seconds=round(time.monotonic()-start, 3), log=str(path))
        rows.append(row)
        (logs / "results.json").write_text(json.dumps(rows, indent=2))
        print(json.dumps(row), flush=True)
        print(path.read_text()[-16000:], flush=True)
    return int(any(row["exit"] for row in rows))


if __name__ == "__main__":
    raise SystemExit(main())
