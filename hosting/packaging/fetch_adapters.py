#!/usr/bin/env python3
"""Fetch the pinned ACP adapters into the folder a release build stages.

    python3 hosting/packaging/fetch_adapters.py --out /path/to/adapters [--npm npm]

Runs on the controlled build machine, never on a person's computer. For each
row of ``hosting/adapters.json`` it installs the exact package version with its
dependencies (no install scripts) into ``<out>/<name>``, removes the paths the
row lists under ``prune`` (for example a bundled copy of the Agent itself: the
adapter is pointed at the Agent the person installed), and writes
``adapter.json``. The result is what ``OC_HOSTING_ADAPTERS`` names.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
from pathlib import Path, PurePosixPath

PINS = Path(__file__).resolve().parents[1] / "adapters.json"
SCHEMA = "oc.hosting-adapter/1"


def _remove_path(path: Path) -> None:
    """Remove one declared prune target, including a symlink or regular file."""
    if path.is_symlink() or path.is_file():
        path.unlink()
    elif path.is_dir():
        shutil.rmtree(path)


def _remove_dangling_symlinks(folder: Path) -> None:
    """Do not let npm bin links outlive the dependency they expose."""
    for path in folder.rglob("*"):
        if path.is_symlink() and not path.exists():
            path.unlink()


def fetch(out: Path, npm: str = "npm") -> dict[str, str]:
    pins = json.loads(PINS.read_text(encoding="utf-8"))["adapters"]
    versions = {}
    for pin in pins:
        if not pin.get("version"):
            raise SystemExit(f"{pin['name']} has no pinned version")
        folder = out / pin["name"]
        shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir(parents=True)
        (folder / "package.json").write_text('{"private": true}\n', encoding="utf-8")
        install = [npm, "install", "--no-audit", "--no-fund", "--ignore-scripts"]
        if pin.get("omit_optional") is True:
            install.append("--omit=optional")
        install.extend(["--save-exact", f"{pin['package']}@{pin['version']}"])
        subprocess.run(install,
                       cwd=folder, check=True)
        for relative in pin.get("prune") or ():
            target = PurePosixPath(relative)
            if target.is_absolute() or ".." in target.parts:
                raise SystemExit(f"unsafe prune path {relative}")
            _remove_path(folder / target)
        _remove_dangling_symlinks(folder)
        entry = PurePosixPath(pin["entry"])
        if entry.is_absolute() or ".." in entry.parts or not (folder / entry).is_file():
            raise SystemExit(f"{pin['name']}: entry {entry} is missing after install")
        (folder / "adapter.json").write_text(json.dumps(
            {"schema": SCHEMA, "name": pin["name"], "version": pin["version"],
             "entry": str(entry)}, indent=2) + "\n", encoding="utf-8")
        versions[pin["name"]] = pin["version"]
    return versions


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--npm", default="npm")
    arguments = parser.parse_args()
    print(json.dumps(fetch(arguments.out, arguments.npm)))


if __name__ == "__main__":
    main()
