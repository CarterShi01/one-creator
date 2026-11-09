"""Run the OC App checks against a protected bundle and against its source twin.

    python deployment/tests/check_protected_equivalence.py \
        --protected <bundle built by build_bundle.py> \
        --source    <the same revision built with --source-product>

Both bundles must target this machine.  Every ``oc_app/tests/check_*.py`` runs
with each bundle's own interpreter and dependency environment, once against
the product that ships Python sources and once against the protected product.
A check may fail in both (many need files that only a repository checkout
has); what must not happen is a check that passes on sources and fails on the
protected product.  That is how a module that cannot be compiled natively is
found: a library that insists on real Python function objects, code that reads
its own source, and so on.  The cure is to list the module under
``protection.interpreted`` in ``deployment/product-source-manifest.json``.

The checks named in ``EXPECTED`` differ by design.
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from deployment.native.bundle import site_paths  # noqa: E402

#: Checks whose premise is a source checkout or an unprotected build.
EXPECTED = {
    "check_authorization_architecture": "reads a product .py file to inspect its source",
    "check_plan_access": "switches enforcement off, which a protected build does not allow",
}


def _interpreter(bundle: Path) -> Path:
    return bundle / "python" / ("python.exe" if os.name == "nt" else "bin/python3")


def _verdicts(bundle: Path, checks: list[str], scratch: Path, jobs: int) -> dict[str, tuple[bool, str]]:
    """Run every check against a private copy of the bundle's product plus the tests."""
    product = scratch / "product"
    shutil.copytree(bundle / "product", product)
    shutil.copytree(ROOT / "oc_app" / "tests", product / "oc_app" / "tests",
                    ignore=shutil.ignore_patterns("__pycache__"))
    environment = {name: os.environ[name] for name in ("PATH", "SYSTEMROOT", "TEMP", "TMP", "TMPDIR")
                   if name in os.environ}
    environment.update(
        PYTHONPATH=os.pathsep.join(map(str, (product, *site_paths(bundle / "envs" / "core")))),
        PYTHONDONTWRITEBYTECODE="1", PYTHONNOUSERSITE="1", PYTHONUTF8="1")

    def one(check: str) -> tuple[str, tuple[bool, str]]:
        try:
            completed = subprocess.run(
                [str(_interpreter(bundle)), "-s", "-m", f"oc_app.tests.{check}"], cwd=product,
                env=environment, capture_output=True, text=True, timeout=600, check=False)
        except subprocess.TimeoutExpired:
            return check, (False, "timed out")
        lines = (completed.stdout + completed.stderr).strip().splitlines()
        return check, (completed.returncode == 0, lines[-1][:240] if lines else "")

    with ThreadPoolExecutor(max_workers=jobs) as pool:
        return dict(pool.map(one, checks))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--protected", type=Path, required=True)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) // 2))
    arguments = parser.parse_args()
    for bundle, protected in ((arguments.protected, True), (arguments.source, False)):
        if not _interpreter(bundle).is_file():
            print(f"{bundle} has no interpreter for this machine", file=sys.stderr)
            return 2
        if (bundle / "product" / "product-protection.json").is_file() != protected:
            print(f"{bundle} is not the {'protected' if protected else 'source'} bundle", file=sys.stderr)
            return 2
    checks = sorted(path.stem for path in (ROOT / "oc_app" / "tests").glob("check_*.py"))
    with tempfile.TemporaryDirectory(prefix="oc-equivalence-") as scratch:
        (Path(scratch) / "source").mkdir()
        (Path(scratch) / "protected").mkdir()
        source = _verdicts(arguments.source, checks, Path(scratch) / "source", arguments.jobs)
        protected = _verdicts(arguments.protected, checks, Path(scratch) / "protected", arguments.jobs)
    regressions = [check for check in checks
                   if source[check][0] and not protected[check][0] and check not in EXPECTED]
    stale = [check for check in EXPECTED if check in protected and protected[check][0]]
    print(f"checks: {len(checks)}; pass on sources: {sum(ok for ok, _ in source.values())}; "
          f"pass on the protected product: {sum(ok for ok, _ in protected.values())}; "
          f"expected differences: {len(EXPECTED) - len(stale)}")
    for check in regressions:
        print(f"REGRESSION {check}: {protected[check][1]}")
    for check in stale:
        print(f"note: {check} now passes on the protected product; drop it from EXPECTED")
    if regressions:
        return 1
    print("PROTECTED_PRODUCT_BEHAVES_LIKE_ITS_SOURCES")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
