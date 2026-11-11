#!/usr/bin/env python3
"""Build internal OC Autopilot wheel inputs for the protected release.

    python3 autopilot/packaging/build.py --out /tmp/stage --internal-wheels
    python3 autopilot/packaging/build.py --lock            # refresh autopilot/omnigent/requirements.lock

Steps: take Omnigent at the commit pinned in autopilot/omnigent/upstream.json (a
clean local checkout or a fresh fetch), apply autopilot/omnigent/patches, build
wheels for the Omnigent packages without the web UI, and build the oc-autopilot
wheel. These wheels are controlled-build inputs, not customer artifacts. The
official release builder extracts and native-compiles their product modules;
the publication gate rejects wheels and Python source.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SPRITE = Path(__file__).resolve().parents[1]
OMNIGENT = SPRITE / "omnigent"


def run(command: list[str], **kwargs) -> None:
    print("+", " ".join(command), flush=True)
    subprocess.run(command, check=True, **kwargs)


def autopilot_version() -> str:
    for line in (SPRITE / "oc_autopilot" / "__init__.py").read_text().splitlines():
        if line.startswith("__version__"):
            return line.split("=", 1)[1].strip().strip('"')
    raise SystemExit("oc_autopilot.__version__ not found")


def upstream() -> dict:
    return json.loads((OMNIGENT / "upstream.json").read_text())


def checkout(target: Path, pinned: dict, source: Path | None) -> None:
    if source is not None:
        head = subprocess.run(["git", "-C", str(source), "rev-parse", "HEAD"], check=True,
                              capture_output=True, text=True).stdout.strip()
        if head != pinned["commit"]:
            raise SystemExit(f"{source} is at {head}, not the pinned {pinned['commit']}")
        dirty = subprocess.run(["git", "-C", str(source), "status", "--porcelain"], check=True,
                               capture_output=True, text=True).stdout.strip()
        if dirty:
            raise SystemExit(f"{source} has local changes; use a clean checkout of the pinned commit")
        run(["git", "clone", "-q", "--no-checkout", str(source), str(target)])
        run(["git", "-C", str(target), "checkout", "-q", pinned["commit"]])
        return
    target.mkdir(parents=True)
    run(["git", "-C", str(target), "init", "-q"])
    run(["git", "-C", str(target), "remote", "add", "origin", pinned["repository"]])
    run(["git", "-C", str(target), "fetch", "-q", "--depth", "1", "origin", pinned["commit"]])
    run(["git", "-C", str(target), "checkout", "-q", "FETCH_HEAD"])


def wheel(uv: str | None, package: Path, out: Path, environment: dict) -> None:
    if uv:
        run([uv, "build", "-q", "--wheel", "--out-dir", str(out), str(package)], env=environment)
    else:
        run([sys.executable, "-m", "pip", "wheel", "-q", "--no-deps", "-w", str(out), str(package)],
            env=environment)


def lock(uv: str) -> None:
    run([uv, "pip", "compile", "-q", "--universal", "--python-version", "3.12", "--generate-hashes",
         str(OMNIGENT / "requirements.in"), "-o", str(OMNIGENT / "requirements.lock")])
    path = OMNIGENT / "requirements.lock"
    lines = path.read_text().splitlines()
    lines[1] = ("#    uv pip compile --universal --python-version 3.12 --generate-hashes "
                "autopilot/omnigent/requirements.in -o autopilot/omnigent/requirements.lock")
    path.write_text("\n".join(lines) + "\n")


def build_wheels(out: Path, source: Path | None, uv: str | None) -> tuple[dict, list[Path]]:
    """Build the four pinned product wheels into an internal staging directory."""
    pinned = upstream()
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f"internal wheel stage is not empty: {out}")
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="oc-autopilot-wheels-") as directory:
        tree = Path(directory) / "omnigent"
        checkout(tree, pinned, source)
        for patch in pinned["patches"]:
            run(["git", "-C", str(tree), "apply", "--check", str(OMNIGENT / patch)])
            run(["git", "-C", str(tree), "apply", str(OMNIGENT / patch)])
        environment = {**os.environ, **pinned.get("build_environment", {})}
        for package in pinned["packages"]:
            wheel(uv, tree / package, out, environment)
        wheel(uv, SPRITE, out, dict(os.environ))
    wheels = sorted(out.glob("*.whl"))
    if len(wheels) != 4:
        raise SystemExit(f"expected four internal wheels, built {len(wheels)}")
    own = [path for path in wheels if path.name.startswith("oc_autopilot-")]
    expected = "oc_autopilot-" + autopilot_version().replace("-", "_") + "-py3-none-any.whl"
    if len(own) != 1 or own[0].name != expected:
        names = ", ".join(path.name for path in own) or "none"
        raise SystemExit(f"Autopilot wheel version differs from __version__: {names}; expected {expected}")
    return pinned, wheels


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=Path("dist/autopilot"))
    parser.add_argument("--upstream-dir", type=Path, help="a clean checkout of the pinned Omnigent commit")
    parser.add_argument("--uv", default=shutil.which("uv"), help="uv binary (pip wheel is the fallback)")
    parser.add_argument("--lock", action="store_true", help="regenerate requirements.lock and exit")
    parser.add_argument("--internal-wheels", action="store_true",
                        help="build controlled native-release inputs; never customer bytes")
    args = parser.parse_args()
    if args.lock:
        if not args.uv:
            raise SystemExit("--lock needs uv")
        lock(args.uv)
        return 0
    source = args.upstream_dir.resolve() if args.upstream_dir else None
    if args.internal_wheels:
        build_wheels(args.out.resolve(), source, args.uv)
    else:
        raise SystemExit("choose --internal-wheels; source-bearing customer archives are disabled")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
