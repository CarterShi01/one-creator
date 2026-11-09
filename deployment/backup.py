"""Coordinate trusted writer maintenance with the existing recovery engine."""

from __future__ import annotations

import json
import os
import re
import stat
import subprocess
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from deployment.instance import (
    inspect_instance,
    maintenance_lock,
    require_receipt_absent,
    write_receipt,
)
from deployment.recovery import (
    build_backup_evidence,
    plan_backup,
    recovery_command,
    validate_recovery_bindings,
)
from deployment.release import Release, load_installed_release
from deployment.timestamps import validate_utc_timestamp

WRITER_MAINTENANCE_SCHEMA = "contextoctopus.writer-maintenance/1"
BACKUP_ATTEMPT_SCHEMA = "contextoctopus.backup-attempt/1"
_MAX_RECEIPT_BYTES = 1024 * 1024
_OPERATION_ID = re.compile(r"[0-9a-f]{32}")

Runner = Callable[[Sequence[str], Path], subprocess.CompletedProcess[str]]
MaintenanceAdapter = Callable[[str, dict[str, Any], Release, str], dict[str, Any]]


class BackupError(RuntimeError):
    """Backup orchestration failed without exposing subprocess output."""


def backup_plan(
    instance_root: Path,
    recovery_config: Path,
    repository_root: Path,
    *,
    writer_maintenance_available: bool = False,
) -> dict[str, Any]:
    """Plan current-instance backup and expose every missing trusted adapter."""
    instance = inspect_instance(instance_root)
    current_id = instance.get("current_release_id")
    if not isinstance(current_id, str):
        raise BackupError("current-release-unavailable")
    release = load_installed_release(instance_root / "releases" / current_id)
    document = plan_backup(release, recovery_config)
    blockers = list(document["blockers"])
    try:
        _private_file(recovery_config)
    except BackupError as error:
        blockers.append(str(error))
    if not repository_root.is_absolute() or not validate_recovery_bindings(repository_root)["ok"]:
        blockers.append("trusted-recovery-engine-unavailable")
    if not writer_maintenance_available:
        blockers.append("trusted-writer-maintenance-unavailable")
    blockers = list(dict.fromkeys(blockers))
    return {
        **document,
        "instance_id": instance["instance_id"],
        "allowed": not blockers,
        "blockers": blockers,
        "apply_available": not blockers,
    }


def _run(command: Sequence[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    environment = {
        name: os.environ[name]
        for name in ("PATH", "HOME", "XDG_CONFIG_HOME")
        if name in os.environ
    }
    return subprocess.run(
        list(command), cwd=cwd, check=False, capture_output=True, text=True,
        timeout=3600, env=environment,
    )


def _private_file(path: Path) -> None:
    if not path.is_absolute():
        raise BackupError("recovery-config-must-be-absolute")
    try:
        info = path.lstat()
    except OSError as error:
        raise BackupError("recovery-config-unavailable") from error
    if not (
        stat.S_ISREG(info.st_mode)
        and info.st_uid == os.geteuid()
        and info.st_nlink == 1
        and stat.S_IMODE(info.st_mode) == 0o600
        and info.st_size <= _MAX_RECEIPT_BYTES
    ):
        raise BackupError("recovery-config-unsafe")


def _receipt(result: subprocess.CompletedProcess[str], failure: str) -> dict[str, Any]:
    if result.returncode != 0 or len(result.stdout.encode(errors="replace")) > _MAX_RECEIPT_BYTES:
        raise BackupError(failure)
    try:
        document = json.loads(result.stdout)
    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        raise BackupError(failure) from error
    if not isinstance(document, dict):
        raise BackupError(failure)
    return document


def _maintenance(
    document: Any,
    *,
    state: str,
    instance: dict[str, Any],
    release: Release,
    operation_id: str,
) -> None:
    expected = {
        "schema": WRITER_MAINTENANCE_SCHEMA,
        "instance_id": instance["instance_id"],
        "release_id": release.release_id,
        "operation_id": operation_id,
        "state": state,
        "owners": list(release.recovery_owners),
    }
    if document != expected:
        raise BackupError(f"writers-not-{state}")


def execute_backup(
    instance_root: Path,
    recovery_config: Path,
    repository_root: Path,
    *,
    operation_id: str,
    verified_at: str,
    maintenance: MaintenanceAdapter | None,
    python: Path = Path(sys.executable),
    runner: Runner = _run,
    apply: bool = False,
) -> dict[str, Any]:
    """Capture and decrypt-verify every current release owner under one pause."""
    if apply is not True:
        raise BackupError("backup-requires-apply")
    if not _OPERATION_ID.fullmatch(operation_id):
        raise BackupError("invalid-backup-operation-id")
    try:
        validate_utc_timestamp(verified_at, "verified_at")
    except ValueError as error:
        raise BackupError("backup-time-must-be-utc-rfc3339") from error
    if maintenance is None:
        raise BackupError("trusted-writer-maintenance-unavailable")
    _private_file(recovery_config)
    if not repository_root.is_absolute() or not validate_recovery_bindings(repository_root)["ok"]:
        raise BackupError("trusted-recovery-engine-unavailable")
    if not python.is_absolute() or not python.is_file() or not os.access(python, os.X_OK):
        raise BackupError("trusted-python-unavailable")

    with maintenance_lock(instance_root):
        instance = inspect_instance(instance_root)
        require_receipt_absent(instance_root, f"backup-{operation_id}.json")
        current_id = instance.get("current_release_id")
        if not isinstance(current_id, str):
            raise BackupError("current-release-unavailable")
        release = load_installed_release(instance_root / "releases" / current_id)
        plan = plan_backup(release, recovery_config)
        if not plan["allowed"]:
            raise BackupError("backup-plan-blocked")

        entered = False
        primary_error: BackupError | None = None
        resume_error: BackupError | None = None
        evidence: dict[str, Any] | None = None
        try:
            entered = True
            try:
                paused = maintenance("enter", instance, release, operation_id)
            except Exception as error:
                raise BackupError("writers-pause-failed") from error
            _maintenance(
                paused,
                state="paused-and-drained",
                instance=instance,
                release=release,
                operation_id=operation_id,
            )
            capture_command = recovery_command(
                "backup",
                config=recovery_config,
                jobs=release.recovery_owners,
                python=python,
            )
            try:
                capture_result = runner(capture_command, repository_root)
            except (OSError, subprocess.SubprocessError) as error:
                raise BackupError("recovery-capture-execution-failed") from error
            capture = _receipt(capture_result, "recovery-capture-failed")
            run_id = capture.get("run_id")
            if not isinstance(run_id, str) or not _OPERATION_ID.fullmatch(run_id):
                raise BackupError("recovery-capture-receipt-invalid")
            verifications = []
            for owner in release.recovery_owners:
                command = recovery_command(
                    "verify",
                    config=recovery_config,
                    jobs=(owner,),
                    run_id=run_id,
                    python=python,
                )
                try:
                    result = runner(command, repository_root)
                except (OSError, subprocess.SubprocessError) as error:
                    raise BackupError("recovery-verification-execution-failed") from error
                verifications.append(_receipt(result, "recovery-verification-failed"))
            try:
                evidence = build_backup_evidence(
                    release,
                    capture,
                    verifications,
                    instance_id=instance["instance_id"],
                    operation_id=operation_id,
                    verified_at=verified_at,
                )
            except ValueError as error:
                raise BackupError("recovery-evidence-invalid") from error
        except BackupError as error:
            primary_error = error
        finally:
            if entered:
                try:
                    resumed = maintenance("exit", instance, release, operation_id)
                    _maintenance(
                        resumed,
                        state="resumed",
                        instance=instance,
                        release=release,
                        operation_id=operation_id,
                    )
                except (OSError, RuntimeError, TypeError, ValueError):
                    resume_error = BackupError("writers-resume-failed")
        failure = resume_error or primary_error
        if failure is not None:
            attempt = {
                "schema": BACKUP_ATTEMPT_SCHEMA,
                "ok": False,
                "operation_id": operation_id,
                "verified_at": verified_at,
                "instance_id": instance["instance_id"],
                "release_id": release.release_id,
                "failure": str(failure),
                "writers": "unknown" if resume_error is not None else "resumed",
                "update_evidence": False,
            }
            write_receipt(
                instance_root,
                f"backup-{operation_id}.json",
                attempt,
                apply=True,
            )
            raise failure
        if evidence is None:
            raise BackupError("backup-evidence-unavailable")
        write_receipt(
            instance_root,
            f"backup-{operation_id}.json",
            evidence,
            apply=True,
        )
        return evidence
