"""Redacted runtime status for one installed ContextOctopus instance."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from deployment.compose import command_prefix
from deployment.docker_environment import local_docker_environment
from deployment.instance import InstanceError, inspect_instance
from deployment.release import ReleaseError, load_installed_release

STATUS_SCHEMA = "contextoctopus.instance-status/1"
Runner = Callable[[Sequence[str], Path], subprocess.CompletedProcess[str]]
Probe = Callable[[dict[str, Any]], bool]


def _run(command: Sequence[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        list(command), cwd=cwd, check=False, capture_output=True, text=True,
        timeout=30, env=local_docker_environment(),
    )


def _probe(item: dict[str, Any]) -> bool:
    from deployment.executor import _probe as install_probe

    return install_probe(item)


def _rows(value: str) -> list[dict[str, Any]]:
    try:
        document = json.loads(value)
        rows = document if isinstance(document, list) else [document]
    except json.JSONDecodeError:
        try:
            rows = [json.loads(line) for line in value.splitlines() if line.strip()]
        except json.JSONDecodeError:
            return []
    return rows if all(isinstance(row, dict) for row in rows) else []


def instance_status(
    root: Path,
    *,
    docker: Path | None = None,
    runner: Runner = _run,
    probe: Probe = _probe,
) -> dict[str, Any]:
    """Inspect only owned state, Compose observations and declared local probes."""
    try:
        instance = inspect_instance(root)
    except InstanceError:
        return {
            "schema": STATUS_SCHEMA,
            "installed": False,
            "live": False,
            "ready": False,
            "reason": "instance-not-installed-or-invalid",
        }
    current = instance["current_release_id"]
    if current is None:
        return {
            "schema": STATUS_SCHEMA,
            "installed": False,
            "live": False,
            "ready": False,
            "instance_id": instance["instance_id"],
            "reason": "no-current-release",
        }
    try:
        release = load_installed_release(root / "releases" / current)
    except ReleaseError:
        return {
            "schema": STATUS_SCHEMA,
            "installed": True,
            "live": False,
            "ready": False,
            "instance_id": instance["instance_id"],
            "release_id": current,
            "reason": "current-release-invalid",
        }
    executable = docker
    if executable is None:
        located = shutil.which("docker")
        executable = Path(located) if located else None
    if (
        executable is None
        or not executable.is_absolute()
        or not executable.is_file()
        or not os.access(executable, os.X_OK)
    ):
        return {
            "schema": STATUS_SCHEMA,
            "installed": True,
            "live": False,
            "ready": False,
            "instance_id": instance["instance_id"],
            "release_id": current,
            "reason": "docker-unavailable",
        }
    prefix = command_prefix(executable, root, release)
    try:
        result = runner((*prefix, "ps", "--all", "--format", "json"), release.root)
    except (OSError, subprocess.SubprocessError):
        result = subprocess.CompletedProcess(prefix, 1, "", "")
    rows = _rows(result.stdout) if result.returncode == 0 else []
    containers = []
    for row in rows:
        state = str(row.get("State") or row.get("state") or "unknown").lower()
        health = str(row.get("Health") or row.get("health") or "").lower()
        containers.append({
            "service": str(row.get("Service") or row.get("service") or "unknown"),
            "state": state,
            "health": health or "not-declared",
        })
    live = bool(containers) and all(item["state"] == "running" for item in containers)
    probe_results = [
        {"id": item["id"], "ok": bool(probe(item))}
        for item in release.probes
    ] if live else []
    ready = live and all(
        item["health"] in {"healthy", "not-declared"} for item in containers
    ) and bool(probe_results) and all(item["ok"] for item in probe_results)
    return {
        "schema": STATUS_SCHEMA,
        "installed": True,
        "live": live,
        "ready": ready,
        "instance_id": instance["instance_id"],
        "target": instance["target"],
        "release_id": current,
        "previous_release_id": instance["previous_release_id"],
        "version": release.version,
        "data_format": release.data_format,
        "containers": containers,
        "probes": probe_results,
        "reason": "ready" if ready else "runtime-not-ready",
    }
