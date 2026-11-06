#!/usr/bin/env python3
"""Apply repo-less packages and exercise each target's native discovery path."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
RELEASES = REPO / "distribution" / ".gen" / "releases"


def run(command: list[str], *, env: dict[str, str] | None = None,
        cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(command, env=env, cwd=cwd, text=True, capture_output=True)
    if result.returncode:
        detail = (result.stderr or result.stdout)[-1200:]
        raise RuntimeError(f"command failed ({command[0]}): {detail}")
    return result


def unpack(target: str, root: Path) -> Path:
    package = root / target
    package.mkdir()
    with tarfile.open(RELEASES / f"{target}.tar.gz") as archive:
        archive.extractall(package, filter="data")
    manifest = json.loads((package / "package.json").read_text(encoding="utf-8"))
    assert manifest["target"] == target and manifest["schema"] == "oc.distribution-package/2"
    return package


def apply(package: Path, root: Path, state: Path, *extra: str) -> str:
    result = run([sys.executable, str(package / "apply.py"), "--root", str(root),
                  "--state", str(state), *extra])
    return result.stdout.strip()


def claude_code(temp: Path) -> None:
    if not shutil.which("claude"):
        raise RuntimeError("Claude Code CLI is required for the native install gate")
    package = unpack("claude-code", temp)
    home = temp / "cc-home"
    root = home / ".claude" / "skills" / "one-creator"
    state = home / ".oc" / "client" / "installations" / "claude-code" / "user.json"
    assert apply(package, root, state) == "applied"
    assert apply(package, root, state) == "noop"
    env = {**os.environ, "HOME": str(home), "CLAUDE_CONFIG_DIR": str(home / ".claude")}
    run(["claude", "plugin", "validate", "--strict", str(root)], env=env)
    assert (root / ".claude-plugin" / "plugin.json").is_file()
    assert not (root / "hooks").exists()
    print("✓ Claude Code: package apply/noop + strict validation")


def codex(temp: Path) -> None:
    if not shutil.which("codex"):
        raise RuntimeError("Codex CLI is required for the native install gate")
    package = unpack("codex", temp)
    home = temp / "codex-home"
    root = home / ".oc" / "marketplaces" / "one-creator"
    state = home / ".oc" / "client" / "installations" / "codex" / "user.json"
    assert apply(package, root, state) == "applied"
    assert apply(package, root, state) == "noop"
    (home / ".codex").mkdir(parents=True)
    env = {**os.environ, "HOME": str(home), "CODEX_HOME": str(home / ".codex")}
    registration = json.loads((root / "mcp-registration.json").read_text())
    server = registration["servers"]["oc-app"]
    run(["codex", "mcp", "add", "oc-app", "--", server["command"], *server["args"]], env=env)
    configured = json.loads(run(["codex", "mcp", "get", "oc-app", "--json"], env=env).stdout)
    assert configured["enabled"] is True
    assert configured["transport"] == {
        "type": "stdio", "command": "oc", "args": ["mcp", "proxy", "--hand", "codex"],
        "env": None, "env_vars": [], "cwd": None,
    }
    assert not (root / ".agents" / "plugins" / "marketplace.json").exists()
    assert not (root / "plugins").exists()
    run(["codex", "mcp", "remove", "oc-app"], env=env)
    print("✓ Codex: package apply/noop + native MCP registry")


def main() -> int:
    for target in ("claude-code", "codex"):
        if not (RELEASES / f"{target}.tar.gz").is_file():
            raise RuntimeError(f"missing package: {target}")
    with tempfile.TemporaryDirectory(prefix="oc-native-install-") as directory:
        temp = Path(directory)
        claude_code(temp)
        codex(temp)
    print("Native target installation gate: all green")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
