#!/usr/bin/env python3
"""Opt-in real Compose proof for the closed Personal writer maintenance window."""

from __future__ import annotations

import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from deployment.compose import command_prefix
from deployment.personal_maintenance import (
    PERSONAL_SERVICES,
    personal_writer_maintenance,
)
from deployment.release import Release

PROJECT = "contextoctopus"
BUSYBOX_IMAGE = os.environ.get("OC_MAINTENANCE_FIXTURE_IMAGE", "busybox:latest")


class LiveMaintenanceFailure(RuntimeError):
    """The isolated Compose maintenance proof failed."""


def _run(
    command: tuple[str, ...],
    cwd: Path,
    *,
    timeout: int = 240,
) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        command,
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
        env={
            name: os.environ[name]
            for name in ("PATH", "HOME", "XDG_CONFIG_HOME")
            if name in os.environ
        },
    )
    if result.returncode != 0:
        raise LiveMaintenanceFailure("fixture Compose command failed")
    return result


def _compose_fixture(root: Path) -> Release:
    release_root = root / "release"
    release_root.mkdir(mode=0o700)
    service = (
        f"    image: {BUSYBOX_IMAGE}\n"
        "    command: [sh, -c, \"trap 'exit 0' TERM INT; while :; do sleep 1; done\"]\n"
        "    healthcheck:\n"
        "      test: [CMD, \"true\"]\n"
        "      interval: 1s\n"
        "      timeout: 1s\n"
        "      retries: 10\n"
        "    restart: unless-stopped\n"
    )
    kanboard_data = root / "kanboard-data"
    kanboard_data.mkdir(mode=0o700)
    compose = "services:\n" + "".join(
        f"  {name}:\n{service}"
        + (
            "    volumes:\n"
            f"      - {kanboard_data}:/var/www/app/data\n"
            if name == "kanboard" else ""
        )
        for name in PERSONAL_SERVICES
    )
    compose_path = release_root / "compose.yaml"
    compose_path.write_text(compose, encoding="utf-8")
    schema_path = release_root / "config.schema.json"
    schema_path.write_text("{}\n", encoding="utf-8")
    return Release(
        root=release_root,
        version="0.0.0-maintenance-live",
        data_format=1,
        architectures=("amd64", "arm64"),
        compose_path=compose_path,
        config_schema_path=schema_path,
        images=tuple(
            {"name": name, "reference": BUSYBOX_IMAGE}
            for name in PERSONAL_SERVICES
        ),
        probes=(),
        recovery_owners=("oc-owned", "kanboard-owned", "openviking-content"),
        manifest_sha256="sha256:" + "a" * 64,
    )


def main() -> int:
    if os.environ.get("OC_PERSONAL_MAINTENANCE_LIVE") != "1":
        print("SKIP: set OC_PERSONAL_MAINTENANCE_LIVE=1 on an isolated Docker host")
        return 0
    docker_name = shutil.which("docker")
    if docker_name is None:
        raise LiveMaintenanceFailure("Docker CLI is unavailable")
    docker = Path(docker_name)
    existing = _run((
        str(docker), "ps", "--all", "--filter",
        f"label=com.docker.compose.project={PROJECT}", "--quiet",
    ), ROOT)
    if existing.stdout.strip():
        raise LiveMaintenanceFailure("the fixed Personal Compose project is already owned")
    _run((str(docker), "image", "inspect", BUSYBOX_IMAGE), ROOT)

    raw = Path(tempfile.mkdtemp(prefix="contextoctopus-maintenance-live-"))
    os.chmod(raw, 0o700)
    release = _compose_fixture(raw)
    instance_root = raw / "instance"
    config = instance_root / "config"
    config.mkdir(parents=True, mode=0o700)
    environment = config / "runtime.env"
    environment.write_text("# fixture has no interpolation inputs\n", encoding="utf-8")
    environment.chmod(stat.S_IRUSR | stat.S_IWUSR)
    prefix = command_prefix(docker, instance_root, release)
    instance = {
        "instance_id": "a" * 32,
        "current_release_id": release.release_id,
    }
    try:
        _run((*prefix, "up", "--detach", "--wait", "--wait-timeout", "60"), release.root)
        paused = personal_writer_maintenance(
            "enter",
            instance,
            release,
            "b" * 32,
            instance_root=instance_root,
            docker=docker,
        )
        resumed = personal_writer_maintenance(
            "exit",
            instance,
            release,
            "b" * 32,
            instance_root=instance_root,
            docker=docker,
        )
        print(json.dumps({
            "schema": "contextoctopus.personal-maintenance-live/1",
            "ok": True,
            "services": len(PERSONAL_SERVICES),
            "pause_state": paused["state"],
            "resume_state": resumed["state"],
            "clean_exit_required": True,
        }, sort_keys=True))
        return 0
    finally:
        subprocess.run(
            (*prefix, "down", "--volumes", "--remove-orphans", "--timeout", "20"),
            cwd=release.root,
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
            env={
                name: os.environ[name]
                for name in ("PATH", "HOME", "XDG_CONFIG_HOME")
                if name in os.environ
            },
        )
        shutil.rmtree(raw, ignore_errors=True)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (LiveMaintenanceFailure, OSError, subprocess.SubprocessError) as error:
        print(json.dumps({
            "schema": "contextoctopus.personal-maintenance-live/1",
            "ok": False,
            "reason": str(error),
        }, sort_keys=True), file=sys.stderr)
        raise SystemExit(1)
