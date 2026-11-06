"""Bounded local entrypoint verification; never invokes the real release."""
import ast
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
FILES = [
    "tools/release-cockpit.sh", "tools/verification/agent_interface_gate.py",
    "tools/verification/test_release_product_entrypoint.py",
    "tools/verification/check_product_entrypoints.py", "oc_app/http_api/distribution.py",
    "oc_app/modules/distribution/adapters/releases.py",
    "oc_app/modules/distribution/api/facade.py",
    "oc_app/modules/distribution/application/ports.py",
    "oc_app/modules/distribution/application/service.py",
    "oc_app/tests/test_distribution_entrypoints.py",
    "oc_app/tests/check_distribution_facade.py", "oc_app/tests/check_product_topology.py",
]


def main():
    for name in FILES:
        if name.endswith(".py"):
            ast.parse((ROOT / name).read_bytes(), filename=name)
    py = sys.executable
    commands = [
        ["bash", "-n", "tools/release-cockpit.sh"],
        [py, "-m", "unittest", "-v", "oc_app.tests.test_distribution_entrypoints",
         "tools.verification.test_release_product_entrypoint"],
        [py, "-m", "oc_app.tests.check_product_topology"],
        [py, "tools/verification/product_artifact_gate.py", "--source"],
        [py, "-m", "oc_app.tests.check_public_surface"],
        [py, "-m", "oc_app.tests.check_distribution_facade"],
        # Accept Windows CRLF without suppressing actual trailing spaces/tabs.
        ["git", "--no-pager", "-c", "core.autocrlf=false", "-c",
         "core.whitespace=blank-at-eol,blank-at-eof,space-before-tab,cr-at-eol",
         "diff", "--check", "--", *FILES],
    ]
    results = []
    for command in commands:
        print("ENTRYPOINT_CHECK", command, flush=True)
        results.append((command, subprocess.call(command, cwd=ROOT)))
    print("ENTRYPOINT_RESULTS", results, flush=True)
    return int(any(code for _, code in results))


if __name__ == "__main__":
    raise SystemExit(main())