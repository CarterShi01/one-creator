"""Explicit data-preserving service control for an already installed instance."""

from __future__ import annotations

import json
import os
import shutil
import stat
from pathlib import Path


class ServiceControlError(RuntimeError):
    """The existing instance could not be controlled safely."""


def _receipt_owns_current(root, instance, current):
    directory = root / "state" / "receipts"
    candidates = [directory / f"install-{current}.json"]
    candidates.extend(directory.glob("update-*.json"))
    candidates.extend(directory.glob("rollback-*.json"))
    if len(candidates) > 256:
        raise ServiceControlError("lifecycle-receipt-limit")
    for path in candidates:
        if not path.exists() and not path.is_symlink():
            continue
        info = path.lstat()
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                or info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o600
                or info.st_size > 64 * 1024):
            raise ServiceControlError("lifecycle-receipt-is-not-owner-private")
        try:
            receipt = json.loads(path.read_bytes())
        except (ValueError, UnicodeError):
            raise ServiceControlError("lifecycle-receipt-invalid") from None
        if not isinstance(receipt, dict):
            raise ServiceControlError("lifecycle-receipt-invalid")
        schema = receipt.get("schema")
        installed = schema == "contextoctopus.install-receipt/1" and receipt.get("release_id") == current
        transitioned = (
            schema in {"contextoctopus.update-receipt/1", "contextoctopus.rollback-receipt/1"}
            and isinstance(receipt.get("release_pointer"), dict)
            and receipt["release_pointer"].get("current") == current
        )
        if (receipt.get("instance_id") == instance["instance_id"] and receipt.get("ok") is True
                and (installed or transitioned)):
            return
    raise ServiceControlError("lifecycle-receipt-does-not-own-instance")


def _owned_project(rows, compose_path: Path) -> bool:
    """Compose's project name is global: verify its declared config file first."""
    from deployment.compose import COMPOSE_PROJECT

    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise ServiceControlError("compose-project-observation-invalid")
    matching = [r for r in rows if r.get("Name") == COMPOSE_PROJECT]
    if len(matching) > 1:
        raise ServiceControlError("compose-project-ownership-ambiguous")
    if matching:
        files = matching[0].get("ConfigFiles")
        if not isinstance(files, str) or files != str(compose_path):
            raise ServiceControlError("compose-project-not-owned-by-instance")
    return bool(matching)


def control_instance(root: Path, *, start: bool, apply: bool = False,
                     docker: Path | None = None, runner=None, probe=None) -> dict:
    """Never install, pull, remove volumes, force a Host, or target another brain."""
    from deployment.compose import command_prefix
    from deployment.instance import inspect_instance, maintenance_lock
    from deployment.release import load_installed_release
    from deployment.status import instance_status, _run, _probe

    if apply is not True or type(start) is not bool:
        raise ServiceControlError("service-control-requires-explicit-apply-and-action")
    docker = docker or (Path(found) if (found := shutil.which("docker")) else None)
    if docker is None or not docker.is_absolute() or not docker.is_file():
        raise ServiceControlError("docker-unavailable")
    runner, probe = runner or _run, probe or _probe
    with maintenance_lock(root):
        instance = inspect_instance(root)
        current = instance.get("current_release_id")
        if current is None:
            raise ServiceControlError("instance-has-no-installed-release")
        release = load_installed_release(root / "releases" / current)
        _receipt_owns_current(root, instance, current)
        prefix = command_prefix(docker, root, release)
        observed = runner((str(docker), "compose", "ls", "--all", "--format", "json"), release.root)
        if observed.returncode:
            raise ServiceControlError("compose-project-observation-failed")
        try:
            present = _owned_project(json.loads(observed.stdout), release.compose_path)
        except (ValueError, TypeError):
            raise ServiceControlError("compose-project-observation-invalid") from None
        if start and not present:
            raise ServiceControlError("installed-containers-missing-use-existing-recovery")
        if present:
            command = (*prefix, "start") if start else (*prefix, "stop", "--timeout", "30")
            result = runner(command, release.root)
            if result.returncode:
                raise ServiceControlError("compose-start-failed" if start else "compose-stop-failed")
        status = instance_status(root, docker=docker, runner=runner, probe=probe)
        if start and status.get("ready") is not True:
            raise ServiceControlError("started-instance-not-ready")
        if not start:
            containers = status.get("containers", [])
            if present and not containers:
                raise ServiceControlError("stopped-instance-observation-unavailable")
            if any(c.get("state") not in {"exited", "created"} for c in containers):
                raise ServiceControlError("stopped-instance-still-active-or-unknown")
        return status
