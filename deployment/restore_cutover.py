"""Explicit Personal restore cutover with automatic original-data rollback."""

from __future__ import annotations

import json
import os
import re
import stat
import subprocess
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from deployment.compose import command_prefix
from deployment.config import (
    is_full_personal_release,
    load_config,
    release_owned_environment,
    runtime_owned_environment,
    write_environment,
)
from deployment.docker_environment import local_docker_environment
from deployment.instance import (
    inspect_instance,
    maintenance_lock,
    require_receipt_absent,
    write_receipt,
)
from deployment.openviking_bootstrap import OPENVIKING_CLIENT_FILE
from deployment.pairing import ensure_instance_identity
from deployment.personal_first_run import load_personal_runtime_environment
from deployment.personal_maintenance import personal_writer_maintenance
from deployment.personal_restore import validate_probe_receipt
from deployment.release import Release, load_release
from deployment.timestamps import validate_utc_timestamp

CUTOVER_RECEIPT_SCHEMA = "contextoctopus.restore-cutover-receipt/1"
CUTOVER_PLAN_SCHEMA = "contextoctopus.restore-cutover-plan/1"
_OPERATION_ID = re.compile(r"[0-9a-f]{32}")
_MAX_RECEIPT_BYTES = 1024 * 1024

Runner = Callable[[Sequence[str], Path], subprocess.CompletedProcess[str]]
Maintenance = Callable[..., dict[str, Any]]
Activation = Callable[..., dict[str, Any]]


class RestoreCutoverError(RuntimeError):
    """The verified restore was not switched, or rollback needs intervention."""

    def __init__(self, message: str, receipt: dict[str, Any] | None = None):
        super().__init__(message)
        self.receipt = receipt


def _run(command: Sequence[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        list(command), cwd=cwd, check=False, capture_output=True, text=True,
        timeout=600, env=local_docker_environment(),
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
        raise RestoreCutoverError(failure) from error
    if (
        result.returncode != 0
        or len(result.stdout.encode(errors="replace")) > _MAX_RECEIPT_BYTES
        or len(result.stderr.encode(errors="replace")) > _MAX_RECEIPT_BYTES
    ):
        raise RestoreCutoverError(failure)
    return result


def _private_directory(path: Path) -> None:
    try:
        info = path.lstat()
    except OSError as error:
        raise RestoreCutoverError("cutover-directory-unavailable") from error
    if not (
        stat.S_ISDIR(info.st_mode)
        and info.st_uid == os.geteuid()
        and stat.S_IMODE(info.st_mode) == 0o700
    ):
        raise RestoreCutoverError("cutover-directory-unsafe")


def _load_restore_receipt(instance_root: Path, operation_id: str) -> dict[str, Any]:
    path = instance_root / "state/receipts" / f"restore-{operation_id}.json"
    try:
        info = path.lstat()
        if not (
            stat.S_ISREG(info.st_mode)
            and info.st_uid == os.geteuid()
            and info.st_nlink == 1
            and stat.S_IMODE(info.st_mode) == 0o600
            and info.st_size <= _MAX_RECEIPT_BYTES
        ):
            raise RestoreCutoverError("restore-receipt-unsafe")
        document = json.loads(path.read_bytes())
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise RestoreCutoverError("restore-receipt-unavailable") from error
    owners = document.get("owners") if isinstance(document, dict) else None
    if not (
        isinstance(document, dict)
        and document.get("schema") == "contextoctopus.restore-receipt/1"
        and document.get("ok") is True
        and document.get("operation_id") == operation_id
        and document.get("isolated") is True
        and document.get("overwrites_live_root") is False
        and document.get("business_probes") == "passed"
        and document.get("cutover_allowed") is True
        and isinstance(owners, list)
        and {row.get("owner") for row in owners if isinstance(row, dict)}
        == {"oc-owned", "kanboard-owned", "openviking-content"}
    ):
        raise RestoreCutoverError("restore-receipt-not-cutover-ready")
    return document


def plan_restore_cutover(instance_root: Path, operation_id: str) -> dict[str, Any]:
    if not _OPERATION_ID.fullmatch(operation_id):
        raise RestoreCutoverError("invalid-restore-operation-id")
    instance = inspect_instance(instance_root)
    receipt = _load_restore_receipt(instance_root, operation_id)
    current_id = instance.get("current_release_id")
    if not isinstance(current_id, str):
        raise RestoreCutoverError("current-release-unavailable")
    release = load_release(instance_root / "releases" / current_id)
    blockers = []
    if not is_full_personal_release(release):
        blockers.append("full-personal-release-required")
    if receipt.get("instance_id") != instance["instance_id"]:
        blockers.append("restore-instance-changed")
    if receipt.get("release_id") != release.release_id:
        blockers.append("restore-release-changed")
    operation_root = instance_root / "backups/restores" / operation_id
    try:
        _private_directory(operation_root)
        for relative in (
            "oc-owned", "kanboard-owned", "openviking-content",
            "candidate/openviking-data",
        ):
            _private_directory(operation_root / relative)
    except RestoreCutoverError as error:
        blockers.append(str(error))
    return {
        "schema": CUTOVER_PLAN_SCHEMA,
        "action": "switch-to-verified-restore",
        "operation_id": operation_id,
        "instance_id": instance["instance_id"],
        "release_id": release.release_id,
        "allowed": not blockers,
        "blockers": list(dict.fromkeys(blockers)),
        "confirmation": operation_id,
        "steps": [
            "stop-and-drain-live-instance",
            "retain-original-data",
            "move-verified-data-into-place",
            "bind-restored-content-to-live-endpoint",
            "start-and-probe-complete-instance",
            "automatically-restore-original-on-any-failure",
        ],
        "original_data_deleted": False,
    }


def _sync(path: Path) -> None:
    descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _move(source: Path, target: Path) -> None:
    if target.exists() or target.is_symlink():
        raise RestoreCutoverError("cutover-target-must-be-absent")
    try:
        os.rename(source, target)
        _sync(source.parent)
        if target.parent != source.parent:
            _sync(target.parent)
    except OSError as error:
        raise RestoreCutoverError("cutover-data-move-failed") from error


def _runtime_environment(instance_root: Path, instance: dict[str, Any], release: Release) -> None:
    user = load_config(instance_root / "config/instance.json", release)
    identity = ensure_instance_identity(instance_root)
    write_environment(
        instance_root / "config/runtime.env",
        {
            **user,
            **release_owned_environment(release),
            **load_personal_runtime_environment(instance_root),
            **runtime_owned_environment(
                instance_root,
                instance_id=instance["instance_id"],
                instance_key_thumbprint=identity["public_key_thumbprint"],
            ),
        },
        replace=True,
        apply=True,
    )


def _activate_restored_content(
    instance_root: Path,
    instance: dict[str, Any],
    release: Release,
    docker: Path,
    runner: Runner,
) -> dict[str, Any]:
    prefix = command_prefix(docker, instance_root, release)
    _invoke(
        runner,
        (*prefix, "up", "--detach", "--wait", "--wait-timeout", "180", "openviking"),
        release.root,
        "restored-openviking-start-failed",
    )
    _invoke(
        runner,
        (*prefix, "run", "--rm", "--no-deps", "--entrypoint", "python", "oc-app",
         "-m", "deployment.openviking_bootstrap"),
        release.root,
        "restored-openviking-account-provision-failed",
    )
    _runtime_environment(instance_root, instance, release)
    _invoke(
        runner,
        (*prefix, "run", "--rm", "--no-deps", "--entrypoint", "python", "oc-app",
         "-m", "storage.providers.openviking.operations", "migrate",
         "--storage-root", "/var/lib/contextoctopus/storage", "--mode", "fresh"),
        release.root,
        "restored-openviking-binding-failed",
    )
    return {
        "provider": "openviking",
        "endpoint": "private-live-service",
        "binding": "fresh",
        "credential_disclosed": False,
    }


def _probe_live(
    prefix: tuple[str, ...],
    release: Release,
    runner: Runner,
) -> dict[str, Any]:
    result = _invoke(
        runner,
        (*prefix, "exec", "-T", "oc-app", "python", "-B", "-m",
         "deployment.restore_business_probe"),
        release.root,
        "restored-live-business-probes-failed",
    )
    try:
        return validate_probe_receipt(result)
    except RuntimeError as error:
        raise RestoreCutoverError("restored-live-business-probes-failed") from error


def execute_restore_cutover(
    instance_root: Path,
    *,
    operation_id: str,
    confirmed_operation_id: str,
    switched_at: str,
    docker: Path,
    runner: Runner = _run,
    maintenance: Maintenance = personal_writer_maintenance,
    activate_content: Activation = _activate_restored_content,
    apply: bool = False,
) -> dict[str, Any]:
    """Switch one verified Personal restore, or prove the original was restored."""
    if apply is not True:
        raise RestoreCutoverError("restore-cutover-requires-apply")
    if not _OPERATION_ID.fullmatch(operation_id):
        raise RestoreCutoverError("invalid-restore-operation-id")
    if confirmed_operation_id != operation_id:
        raise RestoreCutoverError("restore-cutover-confirmation-mismatch")
    try:
        validate_utc_timestamp(switched_at, "switched_at")
    except ValueError as error:
        raise RestoreCutoverError("cutover-time-must-be-utc-rfc3339") from error
    if not docker.is_absolute() or not docker.is_file() or not os.access(docker, os.X_OK):
        raise RestoreCutoverError("docker-path-must-be-absolute")

    with maintenance_lock(instance_root):
        action = plan_restore_cutover(instance_root, operation_id)
        if not action["allowed"]:
            raise RestoreCutoverError("restore-cutover-plan-blocked")
        require_receipt_absent(instance_root, f"restore-cutover-{operation_id}.json")
        instance = inspect_instance(instance_root)
        release = load_release(instance_root / "releases" / instance["current_release_id"])
        prefix = command_prefix(docker, instance_root, release)
        operation_root = instance_root / "backups/restores" / operation_id
        rollback = operation_root / "rollback"
        failed = operation_root / "failed-cutover"
        if rollback.exists() or rollback.is_symlink() or failed.exists() or failed.is_symlink():
            raise RestoreCutoverError("cutover-evidence-target-already-exists")
        rollback.mkdir(mode=0o700)
        _private_directory(rollback)

        sources = {
            "oc": operation_root / "oc-owned",
            "kanboard": operation_root / "kanboard-owned",
            "openviking": operation_root / "candidate/openviking-data",
        }
        live = {name: instance_root / "data" / name for name in sources}
        moved: list[str] = []
        client = instance_root / "config" / OPENVIKING_CLIENT_FILE
        client_saved = False
        coordination_saved = False
        failure = None
        rollback_ok = False
        rollback_probe = None
        new_probe = None
        content_activation = None
        try:
            maintenance(
                "enter", instance, release, operation_id,
                instance_root=instance_root, docker=docker, runner=runner,
            )
            for name in ("oc", "kanboard", "openviking"):
                _move(live[name], rollback / name)
                try:
                    _move(sources[name], live[name])
                except RestoreCutoverError:
                    _move(rollback / name, live[name])
                    raise
                moved.append(name)

            candidate_coordination = live["oc"] / "providers/openviking/coordination"
            _private_directory(candidate_coordination)
            _move(candidate_coordination, rollback / "candidate-coordination")
            coordination_saved = True
            candidate_coordination.mkdir(mode=0o700)
            _private_directory(candidate_coordination)

            _move(client, rollback / OPENVIKING_CLIENT_FILE)
            client_saved = True
            content_activation = activate_content(
                instance_root, instance, release, docker, runner,
            )
            maintenance(
                "exit", instance, release, operation_id,
                instance_root=instance_root, docker=docker, runner=runner,
            )
            new_probe = _probe_live(prefix, release, runner)
        except Exception:  # noqa: BLE001 - every post-move failure must trigger rollback.
            failure = "restored-runtime-cutover-failed"
            try:
                runner((*prefix, "down", "--remove-orphans"), release.root)
            except (OSError, subprocess.SubprocessError):
                pass
            try:
                failed.mkdir(mode=0o700)
                _private_directory(failed)
                if client_saved:
                    if client.exists() or client.is_symlink():
                        _move(client, failed / OPENVIKING_CLIENT_FILE)
                    _move(rollback / OPENVIKING_CLIENT_FILE, client)
                for name in reversed(moved):
                    if live[name].exists() or live[name].is_symlink():
                        _move(live[name], failed / name)
                    _move(rollback / name, live[name])
                _runtime_environment(instance_root, instance, release)
                maintenance(
                    "exit", instance, release, operation_id,
                    instance_root=instance_root, docker=docker, runner=runner,
                )
                rollback_probe = _probe_live(prefix, release, runner)
                rollback_ok = True
            except Exception:  # noqa: BLE001 - preserve the original failure and mark manual recovery.
                rollback_ok = False

        ok = failure is None and new_probe is not None
        receipt = {
            "schema": CUTOVER_RECEIPT_SCHEMA,
            "ok": ok,
            "operation_id": operation_id,
            "switched_at": switched_at,
            "instance_id": instance["instance_id"],
            "release_id": release.release_id,
            "confirmation_matched": True,
            "status": "switched" if ok else "rolled-back" if rollback_ok else "manual-recovery-required",
            "failure": failure,
            "new_runtime_probe": new_probe,
            "original_runtime_probe": rollback_probe,
            "content_activation": content_activation,
            "original_data_retained": ok or rollback_ok,
            "original_data_deleted": False,
            "automatic_rollback": "not-needed" if ok else "passed" if rollback_ok else "failed",
            "credential_disclosed": False,
            "business_content_disclosed": False,
            "coordination_rebound": ok and coordination_saved,
        }
        write_receipt(
            instance_root, f"restore-cutover-{operation_id}.json", receipt, apply=True,
        )
        if not ok:
            reason = "restore-cutover-rolled-back" if rollback_ok else "restore-cutover-manual-recovery-required"
            raise RestoreCutoverError(reason, receipt)
        return receipt


__all__ = [
    "CUTOVER_PLAN_SCHEMA",
    "CUTOVER_RECEIPT_SCHEMA",
    "RestoreCutoverError",
    "execute_restore_cutover",
    "plan_restore_cutover",
]
