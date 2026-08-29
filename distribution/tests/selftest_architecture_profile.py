#!/usr/bin/env python3
"""All Hand targets install and remove the isolated Architecture profile."""

from __future__ import annotations

import json
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
DIST = ROOT / "distribution"
for path in (DIST, DIST / "model", DIST / "resolve", DIST / "plan",
             DIST / "render", DIST / "targets", DIST / "package"):
    sys.path.insert(0, str(path))

from build_release import build  # noqa: E402
from distribution.bundle.service import ReleaseCatalog  # noqa: E402


def main() -> int:
    manifest = ROOT / ".gen/oc-app-capability-manifest.v2.json"
    with tempfile.TemporaryDirectory(prefix="oc-architecture-profile-") as directory:
        base = Path(directory)
        releases = base / "releases"
        for target in ("claude-code", "codex", "hermes"):
            release = build(target, releases, manifest, profile="architecture")
            archive = releases / release["tar"]
            unpacked = base / f"unpacked-{target}"
            unpacked.mkdir()
            with tarfile.open(archive) as bundle:
                bundle.extractall(unpacked, filter="data")
            package = json.loads((unpacked / "package.json").read_text())
            assert package["profiles"] == ["architecture"]
            assert package["mcp_servers"] == ["mcp-server://oc-architecture"]

            root = base / f"root-{target}"
            state = base / "state" / target / "user.json"
            root.mkdir(); state.parent.mkdir(parents=True)
            command = [
                sys.executable, str(unpacked / "apply.py"),
                "--root", str(root), "--state", str(state),
            ]
            if target == "hermes":
                command.extend(("--native-mode", "skip", "--adopt"))
            subprocess.run(command, check=True, capture_output=True, text=True)
            assert state.is_file()
            rendered = "\n".join(
                path.read_text(encoding="utf-8")
                for path in root.rglob("*") if path.is_file()
            )
            assert "oc-architecture" in rendered and '"oc-app"' not in rendered

            hand_home = base / f"home-{target}"
            runner_home = base / f"runner-{target}"
            project = base / f"project-{target}"
            hand_home.mkdir(); runner_home.mkdir(); project.mkdir()
            subprocess.run([
                sys.executable, str(unpacked / "uninstall.py"),
                "--state", str(state), "--target", target,
                "--install-root", str(root), "--hand-home", str(hand_home),
                "--runner-home", str(runner_home), "--project", str(project),
                "--yes", "--json",
            ], check=True, capture_output=True, text=True)
            remaining = [str(path.relative_to(root)) for path in root.rglob("*") if path.is_file()]
            if target == "hermes":
                assert remaining == ["config.yaml"]
                assert "oc-architecture" not in (root / "config.yaml").read_text()
            else:
                assert not remaining, (target, remaining)
        catalog = ReleaseCatalog(releases, base / "runner-releases")
        for target in ("claude-code", "codex", "hermes"):
            release = catalog.resolve(f"{target}-architecture")
            assert release.target == f"{target}-architecture"
            assert release.artifact_bytes()
    print("Distribution Architecture profile: three targets install isolated MCP and uninstall cleanly")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
