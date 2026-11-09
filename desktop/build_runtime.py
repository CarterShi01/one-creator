"""Build the same OC control facade for desktop and headless installation."""

from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import sys


def build_root(argv: list[str], default: Path) -> Path:
    """``--build-root <dir>``: where the frozen runtime is written (the Electron host's build/)."""
    if not argv:
        return default
    if len(argv) != 2 or argv[0] != "--build-root" or not Path(argv[1]).is_absolute():
        raise SystemExit("usage: build_runtime.py [--build-root <absolute directory>]")
    return Path(argv[1])


def main() -> None:
    desktop = Path(__file__).resolve().parent
    root = desktop.parent
    build = build_root(sys.argv[1:], desktop / "build")
    # The Electron host (packaging scripts, approved release inputs) lives at
    # frontend/client/host; this facade is frozen into its build/.
    host = root / "frontend" / "client" / "host"
    local_python = desktop / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    python = str(local_python if local_python.is_file() else Path(sys.executable))
    bridge = build / "bridge" / "oc-product.pyz"
    subprocess.run([
        python, str(root / "distribution" / "package" / "build_product_bridge.py"),
        "--destination", str(bridge),
    ], cwd=root, check=True)
    command = [
        python, "-m", "PyInstaller", "--noconfirm", "--clean", "--onedir",
        "--name", "oc-runtime", "--distpath", str(build / "runtime"),
        "--workpath", str(build / "pyinstaller"),
        "--specpath", str(build),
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
    release_inputs = host / "release-inputs"
    output = build / "runtime" / "oc-runtime"
    subprocess.run([
        python, str(host / "scripts" / "package-notices.py"),
        "--destination", str(output / "third-party-notices"),
    ], cwd=root, check=True)
    for relative in [Path("personal-release.json")]:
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
