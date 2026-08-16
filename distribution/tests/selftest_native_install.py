#!/usr/bin/env python3
"""Apply repo-less packages and exercise each target's native discovery path."""
from __future__ import annotations

import json
import os
import shutil
import stat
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
    state = home / ".oc" / "installations" / "claude-code" / "user.json"
    assert apply(package, root, state) == "applied"
    assert apply(package, root, state) == "noop"
    env = {**os.environ, "HOME": str(home), "CLAUDE_CONFIG_DIR": str(home / ".claude")}
    run(["claude", "plugin", "validate", "--strict", str(root)], env=env)
    assert (root / ".claude-plugin" / "plugin.json").is_file()
    hooks = list((root / "hooks").glob("*.sh"))
    assert hooks and all(stat.S_IMODE(path.stat().st_mode) == 0o755 for path in hooks)
    project = temp / "anchor-only-project"
    (project / ".oc").mkdir(parents=True)
    (project / ".oc" / "project").write_text("algorithm_practice\n", encoding="utf-8")
    context = run(
        [str(root / "hooks" / "session-start.sh")],
        env={**env, "OC_SESSION": "1"}, cwd=project,
    ).stdout
    assert "【项目】algorithm_practice(`algorithm_practice`)" in context
    print("✓ Claude Code: package apply/noop + strict validation + anchor-only project identity")


def codex(temp: Path) -> None:
    if not shutil.which("codex"):
        raise RuntimeError("Codex CLI is required for the native install gate")
    package = unpack("codex", temp)
    home = temp / "codex-home"
    root = home / ".oc" / "marketplaces" / "one-creator"
    state = home / ".oc" / "installations" / "codex" / "user.json"
    assert apply(package, root, state) == "applied"
    assert apply(package, root, state) == "noop"
    (home / ".codex").mkdir(parents=True)
    env = {**os.environ, "HOME": str(home), "CODEX_HOME": str(home / ".codex")}
    run(["codex", "plugin", "marketplace", "add", str(root), "--json"], env=env)
    run(["codex", "plugin", "add", "one-creator@one-creator-local", "--json"], env=env)
    listed = json.loads(run(["codex", "plugin", "list", "--json"], env=env).stdout)
    assert "one-creator" in json.dumps(listed)
    project = temp / "codex-anchor-only-project"
    (project / ".oc").mkdir(parents=True)
    (project / ".oc" / "project").write_text("algorithm_practice\n", encoding="utf-8")
    hook = root / "plugins" / "one-creator" / "hooks" / "session-start.sh"
    context = run([str(hook)], env=env, cwd=project).stdout
    assert "【项目】algorithm_practice(`algorithm_practice`)" in context
    run(["codex", "plugin", "remove", "one-creator@one-creator-local", "--json"], env=env)
    run(["codex", "plugin", "marketplace", "remove", "one-creator-local", "--json"], env=env)
    print("✓ Codex: package apply/noop + local marketplace + project identity hook")


def hermes(temp: Path) -> None:
    if not shutil.which("docker"):
        raise RuntimeError("Docker is required for the Hermes native install gate")
    package = unpack("hermes", temp)
    home = temp / "hermes-home"
    state_dir = temp / "hermes-state"
    home.mkdir(); state_dir.mkdir()
    # The image runs as its own unprivileged user; only this isolated canary tree is shared.
    home.chmod(0o777); state_dir.chmod(0o777)
    image = os.environ.get("OC_HERMES_TEST_IMAGE", "one-creator/hermes-agent:cc")
    command = [
        "docker", "run", "--rm",
        "-v", f"{package}:/package:ro", "-v", f"{home}:/canary-home:rw",
        "-v", f"{state_dir}:/canary-state:rw",
        "-e", "HERMES_HOME=/canary-home",
        "-e", "OC_HERMES_BIN=/opt/hermes/.venv/bin/hermes",
        "--entrypoint", "/opt/hermes/.venv/bin/python",
        image, "/package/apply.py",
        "--root", "/canary-home", "--state", "/canary-state/user.json",
        "--adopt", "--native-mode", "auto",
    ]
    try:
        assert run(command).stdout.strip() == "applied"
        assert run(command).stdout.strip() == "noop"
        profiles = json.loads((package / "package.json").read_text())["profiles"]
        assert profiles and all((home / "profiles" / ref.rsplit("/", 1)[-1] / "SOUL.md").is_file()
                                for ref in profiles)
        assert len(list((home / "oc" / "entrypoints").glob("oc-command-*/SKILL.md"))) == 10
        sample = home / "profiles" / profiles[0].rsplit("/", 1)[-1] / "config.yaml"
        assert "../../oc/entrypoints" in sample.read_text(encoding="utf-8")
        print("✓ Hermes: package apply/noop + native profile install/info")
    finally:
        # Native Hermes writes as its container UID. Return only the isolated
        # canary tree to the invoking user so TemporaryDirectory can remove it.
        run(["docker", "run", "--rm", "--user", "0",
             "-v", f"{home}:/canary-home:rw", "-v", f"{state_dir}:/canary-state:rw",
             "--entrypoint", "/bin/chown", image, "-R", f"{os.getuid()}:{os.getgid()}",
             "/canary-home", "/canary-state"])


def main() -> int:
    for target in ("claude-code", "codex", "hermes"):
        if not (RELEASES / f"{target}.tar.gz").is_file():
            raise RuntimeError(f"missing package: {target}")
    with tempfile.TemporaryDirectory(prefix="oc-native-install-") as directory:
        temp = Path(directory)
        claude_code(temp)
        codex(temp)
        hermes(temp)
    print("Native target installation gate: all green")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
