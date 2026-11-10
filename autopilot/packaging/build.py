#!/usr/bin/env python3
"""Build the OC Autopilot release: the Autopilot itself plus the slim Omnigent it drives.

    python3 autopilot/packaging/build.py --out dist/autopilot [--upstream-dir DIR] [--uv PATH]
    python3 autopilot/packaging/build.py --lock            # refresh autopilot/omnigent/requirements.lock

Steps: take Omnigent at the commit pinned in autopilot/omnigent/upstream.json (a
clean local checkout or a fresh fetch), apply autopilot/omnigent/patches, build
wheels for the Omnigent packages without the web UI, build the oc-autopilot wheel,
and pack them with install.sh and the hashed dependency lock into
``oc-autopilot-<version>.tar.gz`` plus ``SHA256SUMS``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tarfile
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


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def lock(uv: str) -> None:
    run([uv, "pip", "compile", "-q", "--universal", "--python-version", "3.12", "--generate-hashes",
         str(OMNIGENT / "requirements.in"), "-o", str(OMNIGENT / "requirements.lock")])
    path = OMNIGENT / "requirements.lock"
    lines = path.read_text().splitlines()
    lines[1] = ("#    uv pip compile --universal --python-version 3.12 --generate-hashes "
                "autopilot/omnigent/requirements.in -o autopilot/omnigent/requirements.lock")
    path.write_text("\n".join(lines) + "\n")


def build(out: Path, source: Path | None, uv: str | None) -> Path:
    pinned = upstream()
    version = autopilot_version()
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="oc-autopilot-build-") as directory:
        work = Path(directory)
        tree = work / "omnigent"
        checkout(tree, pinned, source)
        for patch in pinned["patches"]:
            run(["git", "-C", str(tree), "apply", "--check", str(OMNIGENT / patch)])
            run(["git", "-C", str(tree), "apply", str(OMNIGENT / patch)])
        stage = work / f"oc-autopilot-{version}"
        wheels = stage / "wheels"
        wheels.mkdir(parents=True)
        environment = {**os.environ, **pinned.get("build_environment", {})}
        for package in pinned["packages"]:
            wheel(uv, tree / package, wheels, environment)
        wheel(uv, SPRITE, wheels, dict(os.environ))
        shutil.copy2(SPRITE / "install.sh", stage / "install.sh")
        shutil.copy2(OMNIGENT / "requirements.lock", stage / "requirements.lock")
        shutil.copy2(OMNIGENT / "upstream.json", stage / "upstream.json")
        (stage / "VERSION").write_text(version + "\n")
        manifest = {
            "schema": "oc.autopilot-release/1", "version": version,
            "omnigent": {"commit": pinned["commit"], "version": pinned["version"],
                         "patches": pinned["patches"]},
            "wheels": {path.name: sha256(path) for path in sorted(wheels.iterdir())},
        }
        (stage / "release.json").write_text(json.dumps(manifest, indent=2) + "\n")
        archive = out / f"oc-autopilot-{version}.tar.gz"
        with tarfile.open(archive, "w:gz") as tar:
            tar.add(stage, arcname=stage.name)
    shutil.copy2(SPRITE / "install.sh", out / "install.sh")
    (out / "LATEST").write_text(version + "\n")
    sums = {path.name: sha256(path) for path in (archive, out / "install.sh")}
    (out / "SHA256SUMS").write_text("".join(f"{digest}  {name}\n" for name, digest in sums.items()))
    print(f"built {archive} ({archive.stat().st_size // 1024} KiB)")
    return archive


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=Path("dist/autopilot"))
    parser.add_argument("--upstream-dir", type=Path, help="a clean checkout of the pinned Omnigent commit")
    parser.add_argument("--uv", default=shutil.which("uv"), help="uv binary (pip wheel is the fallback)")
    parser.add_argument("--lock", action="store_true", help="regenerate requirements.lock and exit")
    args = parser.parse_args()
    if args.lock:
        if not args.uv:
            raise SystemExit("--lock needs uv")
        lock(args.uv)
        return 0
    build(args.out.resolve(), args.upstream_dir.resolve() if args.upstream_dir else None, args.uv)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
