"""Pause and resume every writer in the closed Personal Compose runtime."""

from __future__ import annotations

import json
import os
import re
import subprocess
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from deployment.backup import WRITER_MAINTENANCE_SCHEMA
from deployment.compose import command_prefix
from deployment.docker_environment import local_docker_environment
from deployment.release import Release

PERSONAL_SERVICES = (
    "edge", "oc-app", "kanboard", "omnigent-postgres",
    "omnigent-server", "prefect-postgres", "prefect-server", "work-automation",
)
PERSONAL_IMAGE_NAMES = frozenset({
    "edge", "oc-app", "kanboard", "omnigent", "postgres",
    "work-automation",
})
# Releases before the Panel moved into OC App ran a separate stateless
# ``panel`` presentation process.  An installed release of that shape must
# still be snapshotted and stopped so it can be updated to the current one.
LEGACY_PANEL_SERVICE = "panel"
_SERVICE_SETS = (
    frozenset(PERSONAL_SERVICES),
    frozenset((*PERSONAL_SERVICES, LEGACY_PANEL_SERVICE)),
)
_IMAGE_SETS = (PERSONAL_IMAGE_NAMES, PERSONAL_IMAGE_NAMES | {LEGACY_PANEL_SERVICE})
_OPERATION_ID = re.compile(r"[0-9a-f]{32}")
_MAX_OUTPUT_BYTES = 64 * 1024

Runner = Callable[[Sequence[str], Path], subprocess.CompletedProcess[str]]


class PersonalMaintenanceError(RuntimeError):
    """The runtime cannot prove a closed, clean writer maintenance window."""


def _run(command: Sequence[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        list(command),
        cwd=cwd,
        check=False,
        capture_output=True,
        text=True,
        timeout=300,
        env=local_docker_environment(),
    )


def _invoke(
    runner: Runner,
    command: Sequence[str],
    cwd: Path,
    failure: str,
) -> subprocess.CompletedProcess[str]:
    try:
        result = runner(command, cwd)
    except (OSError, subprocess.SubprocessError) as error:
        raise PersonalMaintenanceError(failure) from error
    if (
        result.returncode != 0
        or len(result.stdout.encode(errors="replace")) > _MAX_OUTPUT_BYTES
        or len(result.stderr.encode(errors="replace")) > _MAX_OUTPUT_BYTES
    ):
        raise PersonalMaintenanceError(failure)
    return result


def _rows(value: str) -> list[dict[str, Any]]:
    try:
        document = json.loads(value)
        rows = document if isinstance(document, list) else [document]
    except json.JSONDecodeError:
        try:
            rows = [json.loads(line) for line in value.splitlines() if line.strip()]
        except json.JSONDecodeError as error:
            raise PersonalMaintenanceError("compose-status-invalid") from error
    if not rows or not all(isinstance(row, dict) for row in rows):
        raise PersonalMaintenanceError("compose-status-invalid")
    return rows


def _service(row: dict[str, Any]) -> str:
    return str(row.get("Service") or row.get("service") or "")


def _validate_services(
    prefix: tuple[str, ...],
    release: Release,
    runner: Runner,
) -> tuple[str, ...]:
    result = _invoke(
        runner,
        (*prefix, "config", "--services"),
        release.root,
        "compose-service-contract-unavailable",
    )
    services = tuple(line.strip() for line in result.stdout.splitlines() if line.strip())
    if len(services) != len(set(services)) or frozenset(services) not in _SERVICE_SETS:
        raise PersonalMaintenanceError("compose-service-contract-mismatch")
    return tuple(name for name in (*PERSONAL_SERVICES, LEGACY_PANEL_SERVICE) if name in services)


def _stopped_cleanly(rows: list[dict[str, Any]], expected: tuple[str, ...]) -> bool:
    services = [_service(row) for row in rows]
    if len(services) != len(expected) or set(services) != set(expected):
        return False
    for row in rows:
        service = _service(row)
        state = str(row.get("State") or row.get("state") or "").lower()
        exit_code = row.get("ExitCode", row.get("exit_code"))
        # The pre-graceful-shutdown Panel shipped in early Personal release
        # candidates could hold an idle HTTP connection past Docker's stop
        # timeout and be force-killed.  Panel is a stateless presentation
        # process, so accepting its legacy SIGKILL/SIGTERM result is safe and
        # lets that installed release take the snapshot required to update.
        # Every persistent writer remains fail-closed on anything but exit 0.
        allowed_exit_codes = {0, 137, 143} if service == LEGACY_PANEL_SERVICE else {0}
        if (
            state != "exited"
            or type(exit_code) is not int
            or exit_code not in allowed_exit_codes
        ):
            return False
    return True


def _running_ready(rows: list[dict[str, Any]], expected: tuple[str, ...]) -> bool:
    services = [_service(row) for row in rows]
    if len(services) != len(expected) or set(services) != set(expected):
        return False
    for row in rows:
        state = str(row.get("State") or row.get("state") or "").lower()
        health = str(row.get("Health") or row.get("health") or "").lower()
        if state != "running" or health not in {"", "healthy"}:
            return False
    return True


def personal_writer_maintenance(
    action: str,
    instance: dict[str, Any],
    release: Release,
    operation_id: str,
    *,
    instance_root: Path,
    docker: Path,
    runner: Runner = _run,
) -> dict[str, Any]:
    """Stop every Personal process cleanly, or resume the exact closed stack."""
    if action not in {"enter", "exit"}:
        raise PersonalMaintenanceError("writer-maintenance-action-invalid")
    if not _OPERATION_ID.fullmatch(operation_id):
        raise PersonalMaintenanceError("writer-maintenance-operation-invalid")
    if not (
        instance_root.is_absolute()
        and docker.is_absolute()
        and docker.is_file()
        and os.access(docker, os.X_OK)
        and {image.get("name") for image in release.images} in _IMAGE_SETS
        and instance.get("current_release_id") == release.release_id
        and isinstance(instance.get("instance_id"), str)
    ):
        raise PersonalMaintenanceError("writer-maintenance-boundary-invalid")

    prefix = command_prefix(docker, instance_root, release)
    services = _validate_services(prefix, release, runner)
    if action == "enter":
        _invoke(
            runner,
            (*prefix, "stop", "--timeout", "60", *services),
            release.root,
            "writers-stop-failed",
        )
        status = _invoke(
            runner,
            (*prefix, "ps", "--all", "--format", "json"),
            release.root,
            "writers-stop-observation-failed",
        )
        if not _stopped_cleanly(_rows(status.stdout), services):
            raise PersonalMaintenanceError("writers-not-paused-and-drained")
        # The reviewed upstream Kanboard entrypoint recursively owns its data as
        # nginx. Hand the stopped tree back to the non-root Instance owner so the
        # fixed owner backup can inspect SQLite and attachments without sudo.
        _invoke(
            runner,
            (
                *prefix,
                "run",
                "--rm",
                "--no-deps",
                "--user",
                "0:0",
                "--entrypoint",
                "/bin/chown",
                "kanboard",
                "-R",
                "-h",
                f"{os.geteuid()}:{os.getegid()}",
                "/var/www/app/data",
            ),
            release.root,
            "kanboard-data-handoff-failed",
        )
        state = "paused-and-drained"
    else:
        _invoke(
            runner,
            (*prefix, "up", "--detach", "--wait", "--wait-timeout", "180"),
            release.root,
            "writers-resume-failed",
        )
        status = _invoke(
            runner,
            (*prefix, "ps", "--all", "--format", "json"),
            release.root,
            "writers-resume-observation-failed",
        )
        if not _running_ready(_rows(status.stdout), services):
            raise PersonalMaintenanceError("writers-not-resumed")
        state = "resumed"

    return {
        "schema": WRITER_MAINTENANCE_SCHEMA,
        "instance_id": instance["instance_id"],
        "release_id": release.release_id,
        "operation_id": operation_id,
        "state": state,
        "owners": list(release.recovery_owners),
    }
