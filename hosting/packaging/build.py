#!/usr/bin/env python3
"""Build the internal oc-hosting wheel input for the protected release.

    python3 hosting/packaging/build.py --out /tmp/stage --internal-wheels

The component is standard-library only, so this is one wheel. It is a
controlled-build input, not a customer artifact: the official release builder
extracts and native-compiles its modules, and the publication gate rejects
wheels and Python source. Before building, the Agent directory is copied from
``hands/adapters/directory.json`` into the package as ``catalog.json``.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

COMPONENT = Path(__file__).resolve().parents[1]
DIRECTORY = COMPONENT.parent / "hands" / "adapters" / "directory.json"
CATALOG = COMPONENT / "oc_hosting" / "catalog.json"


def run(command: list[str], **kwargs) -> None:
    print("+", " ".join(command), flush=True)
    subprocess.run(command, check=True, **kwargs)


def hosting_version() -> str:
    for line in (COMPONENT / "oc_hosting" / "__init__.py").read_text().splitlines():
        if line.startswith("__version__"):
            return line.split("=", 1)[1].strip().strip('"')
    raise SystemExit("oc_hosting.__version__ not found")


def sync_catalog() -> None:
    """The component ships the same Agent directory as the server."""

    if DIRECTORY.is_file() and DIRECTORY.read_bytes() != CATALOG.read_bytes():
        shutil.copyfile(DIRECTORY, CATALOG)


def build_wheels(out: Path, uv: str | None) -> list[Path]:
    """Build the one product wheel into an internal staging directory."""

    if out.exists() and any(out.iterdir()):
        raise SystemExit(f"internal wheel stage is not empty: {out}")
    out.mkdir(parents=True, exist_ok=True)
    sync_catalog()
    if uv:
        run([uv, "build", "-q", "--wheel", "--out-dir", str(out), str(COMPONENT)], env=dict(os.environ))
    else:
        run([sys.executable, "-m", "pip", "wheel", "-q", "--no-deps", "-w", str(out), str(COMPONENT)])
    wheels = sorted(out.glob("*.whl"))
    expected = "oc_hosting-" + hosting_version().replace("-", "_") + "-py3-none-any.whl"
    if [path.name for path in wheels] != [expected]:
        names = ", ".join(path.name for path in wheels) or "none"
        raise SystemExit(f"expected exactly {expected}; built {names}")
    return wheels


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=Path("dist/hosting"))
    parser.add_argument("--uv", default=shutil.which("uv"), help="uv binary (pip wheel is the fallback)")
    parser.add_argument("--internal-wheels", action="store_true",
                        help="build controlled native-release inputs; never customer bytes")
    args = parser.parse_args()
    if not args.internal_wheels:
        raise SystemExit("choose --internal-wheels; source-bearing customer archives are disabled")
    build_wheels(args.out.resolve(), args.uv)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
