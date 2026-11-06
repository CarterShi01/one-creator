"""Build the same OC control facade for desktop and headless installation."""

from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import sys


def main() -> None:
    desktop = Path(__file__).resolve().parent
    root = desktop.parent
    local_python = desktop / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    python = str(local_python if local_python.is_file() else Path(sys.executable))
    bridge = desktop / "build" / "bridge" / "oc-product.pyz"
    subprocess.run([
        python, str(root / "distribution" / "package" / "build_product_bridge.py"),
        "--destination", str(bridge),
    ], cwd=root, check=True)
    command = [
        python, "-m", "PyInstaller", "--noconfirm", "--clean", "--onedir",
        "--name", "oc-runtime", "--distpath", str(desktop / "build" / "runtime"),
        "--workpath", str(desktop / "build" / "pyinstaller"),
        "--specpath", str(desktop / "build"),
        "--paths", str(root),
        "--collect-submodules", "distribution.client",
        "--collect-submodules", "hands.adapters",
    ]
    for source, target in [
        (bridge, "distribution/cli"),
        (root / "distribution" / "cli" / "oc", "distribution/cli"),
        (root / "distribution" / "cli" / "oc.ps1", "distribution/cli"),
        (root / "hands" / "adapters" / "agents.json", "hands/adapters"),
        (root / "deployment" / "schemas", "deployment/schemas"),
        (root / "deployment" / "personal", "deployment/personal"),
        (root / "deployment" / "personal-runtime.json", "deployment"),
    ]:
        command.extend(["--add-data", f"{source}{os.pathsep}{target}"])
    command.append(str(desktop / "runtime.py"))
    subprocess.run(command, cwd=root, check=True)
    release_inputs = desktop / "release-inputs"
    output = desktop / "build" / "runtime" / "oc-runtime"
    subprocess.run([
        python, str(desktop / "scripts" / "package-notices.py"),
        "--destination", str(output / "third-party-notices"),
    ], cwd=root, check=True)
    verifier = "cosign.exe" if os.name == "nt" else "cosign"
    for relative in [Path("personal-release.json"), Path("tools") / verifier, Path("tools") / "COSIGN-LICENSE"]:
        source = release_inputs / relative
        if source.is_symlink():
            raise ValueError(f"Release input must be an owned regular file: {relative}")
        if source.is_file():
            target = output / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
        elif os.environ.get("OC_DESKTOP_RELEASE") == "1":
            raise ValueError(f"Production build is missing approved release input: {relative}")


if __name__ == "__main__":
    main()
