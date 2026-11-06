"""Preserve upstream notices with the native Python distribution."""

from __future__ import annotations

import argparse
from importlib import metadata
from pathlib import Path
import re
import shutil
import sys
import sysconfig


def collect(destination: Path) -> None:
    destination.mkdir(parents=True, exist_ok=True)
    candidates = [
        Path(sys.base_prefix) / "LICENSE.txt",
        Path(sys.base_prefix) / "LICENSE",
        Path(sysconfig.get_path("stdlib")) / "LICENSE.txt",
    ]
    python_license = next((path for path in candidates if path.is_file()), None)
    if python_license is None:
        raise RuntimeError("The selected Python runtime's license file is required for distribution.")
    shutil.copy2(python_license, destination / "Python-LICENSE.txt")
    index = [f"Python {sys.version.split()[0]}: Python-LICENSE.txt"]
    required = {"pyinstaller", "pyyaml", "cryptography", "jsonschema"}
    found = set()
    for package in sorted(metadata.distributions(), key=lambda item: item.metadata["Name"].lower()):
        name = package.metadata["Name"]
        folder = destination / re.sub(r"[^A-Za-z0-9_.-]", "_", f"{name}-{package.version}")
        count = 0
        for item in package.files or []:
            if not item.name.lower().startswith(("license", "licence", "copying", "notice", "authors")):
                continue
            source = Path(package.locate_file(item))
            if source.is_file():
                folder.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, folder / f"{count:02d}-{item.name}")
                count += 1
        if name.lower() in required and count == 0:
            raise RuntimeError(f"Upstream license/notice files are missing for {name}.")
        found.add(name.lower())
        index.append(f"{name} {package.version}: {count} upstream notice file(s)")
    if not required.issubset(found):
        raise RuntimeError("The selected build environment is missing declared runtime/build dependencies.")
    (destination / "INDEX.txt").write_text("\n".join(index) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--destination", required=True, type=Path)
    collect(parser.parse_args().destination)
