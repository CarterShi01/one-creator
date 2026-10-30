"""Restore a verified backup into isolated owner targets; never cut over live data."""

from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from deployment.config import is_full_personal_release
from deployment.instance import (
    inspect_instance,
    maintenance_lock,
    require_receipt_absent,
    write_receipt,
)
from deployment.lifecycle import STATE_SCHEMA, plan_restore
from deployment.personal_restore import PersonalRestoreCandidate, PersonalRestoreError
from deployment.recovery import recovery_command, validate_recovery_bindings
from deployment.release import load_release
from deployment.timestamps import validate_utc_timestamp

RESTORE_RECEIPT_SCHEMA = "contextoctopus.restore-receipt/1"
_MAX_RECEIPT_BYTES = 1024 * 1024

Runner = Callable[[Sequence[str], Path], subprocess.CompletedProcess[str]]


class RestoreError(RuntimeError):
    """Isolated restore failed or remains unfit for cutover."""

    def __init__(self, message: str, receipt: dict[str, Any] | None = None):
        super().__init__(message)
        self.receipt = receipt


def restore_plan(
    instance_root: Path,
    recovery_config: Path,
    repository_root: Path,
    backup_evidence: dict[str, Any],
) -> dict[str, Any]:
    """Plan a same-release restore into a new isolated target."""
    instance = inspect_instance(instance_root)
    current_id = instance.get("current_release_id")
    if not isinstance(current_id, str):
        raise RestoreError("current-release-unavailable")
    release = load_release(instance_root / "releases" / current_id)
    state = {
        "schema": STATE_SCHEMA,
        "instance_id": instance["instance_id"],
        "current_version": release.version,
        "data_format": release.data_format,
    }
    document = plan_restore(
        state,
        release,
        backup_evidence=backup_evidence,
        target_absent=True,
    )
    blockers = list(document["blockers"])
    try:
        _private_file(recovery_config)
    except RestoreError as error:
        blockers.append(str(error))
    if not repository_root.is_absolute() or not validate_recovery_bindings(repository_root)["ok"]:
        blockers.append("trusted-recovery-engine-unavailable")
    blockers = list(dict.fromkeys(blockers))
    personal = is_full_personal_release(release)
    return {
        **document,
        "instance_id": instance["instance_id"],
        "release_id": release.release_id,
        "recovery_config": str(recovery_config),
        "allowed": not blockers,
        "blockers": blockers,
        "target": "new-instance-owned-isolated-directory",
        "starts_business_services": personal,
        "business_probes_included": personal,
        "cutover_included": False,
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
    try:
        info = path.lstat()
    except OSError as error:
        raise RestoreError("recovery-config-unavailable") from error
    if not (
        path.is_absolute()
        and stat.S_ISREG(info.st_mode)
        and info.st_uid == os.geteuid()
        and info.st_nlink == 1
        and stat.S_IMODE(info.st_mode) == 0o600
        and info.st_size <= _MAX_RECEIPT_BYTES
    ):
        raise RestoreError("recovery-config-unsafe")


def _private_directory(path: Path) -> None:
    try:
        info = path.lstat()
    except OSError as error:
        raise RestoreError("isolated-restore-directory-missing") from error
    if not (
        stat.S_ISDIR(info.st_mode)
        and info.st_uid == os.geteuid()
        and stat.S_IMODE(info.st_mode) == 0o700
    ):
        raise RestoreError("isolated-restore-directory-unsafe")


def _restore_receipt(
    result: subprocess.CompletedProcess[str],
    *,
    owner: str,
    capture_run_id: str,
) -> str:
    if result.returncode != 0 or len(result.stdout.encode(errors="replace")) > _MAX_RECEIPT_BYTES:
        raise RestoreError("owner-restore-failed")
    try:
        document = json.loads(result.stdout)
    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        raise RestoreError("owner-restore-receipt-invalid") from error
    if not isinstance(document, dict):
        raise RestoreError("owner-restore-receipt-invalid")
    rows = document.get("jobs")
    if not (
        document.get("schema") == "oc.ops-recovery-receipt/1"
        and document.get("action") == "restore"
        and document.get("source_run_id") == capture_run_id
        and document.get("ok") is True
        and document.get("status") == "success"
        and isinstance(rows, list)
        and len(rows) == 1
        and isinstance(rows[0], dict)
        and rows[0].get("job_id") == owner
        and rows[0].get("capture_run_id") == capture_run_id
        and rows[0].get("status") == "verified"
        and rows[0].get("decrypted_verified") is True
        and rows[0].get("restored") is True
        and rows[0].get("verification_level") == "isolated-owner-restore"
    ):
        raise RestoreError("owner-restore-receipt-invalid")
    run_id = document.get("run_id")
    if not isinstance(run_id, str) or len(run_id) != 32 or any(
        character not in "0123456789abcdef" for character in run_id
    ):
        raise RestoreError("owner-restore-receipt-invalid")
    return run_id


def _operation_root(instance_root: Path, operation_id: str) -> Path:
    restores = instance_root / "backups" / "restores"
    if restores.exists() or restores.is_symlink():
        _private_directory(restores)
    else:
        try:
            restores.mkdir(mode=0o700)
        except OSError as error:
            raise RestoreError("restore-parent-cannot-be-created") from error
        _private_directory(restores)
    target = restores / operation_id
    if target.exists() or target.is_symlink():
        raise RestoreError("restore-operation-target-must-be-absent")
    try:
        target.mkdir(mode=0o700)
    except OSError as error:
        raise RestoreError("restore-operation-target-cannot-be-created") from error
    _private_directory(target)
    return target


def execute_restore(
    instance_root: Path,
    recovery_config: Path,
    repository_root: Path,
    backup_evidence: dict[str, Any],
    *,
    operation_id: str,
    restored_at: str,
    python: Path = Path(sys.executable),
    runner: Runner = _run,
    docker: Path | None = None,
    docker_runner: Runner | None = None,
    candidate_factory: Callable[..., Any] = PersonalRestoreCandidate,
    apply: bool = False,
) -> dict[str, Any]:
    """Restore every owner and, for Personal, prove an isolated product runtime."""
    if apply is not True:
        raise RestoreError("restore-requires-apply")
    if (
        len(operation_id) != 32
        or any(character not in "0123456789abcdef" for character in operation_id)
    ):
        raise RestoreError("invalid-restore-operation-id")
    try:
        validate_utc_timestamp(restored_at, "restored_at")
    except ValueError as error:
        raise RestoreError("restore-time-must-be-utc-rfc3339") from error
    _private_file(recovery_config)
    if not repository_root.is_absolute() or not validate_recovery_bindings(repository_root)["ok"]:
        raise RestoreError("trusted-recovery-engine-unavailable")
    if not python.is_absolute() or not python.is_file() or not os.access(python, os.X_OK):
        raise RestoreError("trusted-python-unavailable")

    with maintenance_lock(instance_root):
        instance = inspect_instance(instance_root)
        require_receipt_absent(instance_root, f"restore-{operation_id}.json")
        current_id = instance.get("current_release_id")
        if not isinstance(current_id, str):
            raise RestoreError("current-release-unavailable")
        release = load_release(instance_root / "releases" / current_id)
        state = {
            "schema": STATE_SCHEMA,
            "instance_id": instance["instance_id"],
            "current_version": release.version,
            "data_format": release.data_format,
        }
        plan = plan_restore(
            state,
            release,
            backup_evidence=backup_evidence,
            target_absent=True,
        )
        if not plan["allowed"]:
            raise RestoreError("restore-plan-blocked")
        root = _operation_root(instance_root, operation_id)
        personal = is_full_personal_release(release)
        candidate = None
        candidate_state = "not-applicable"
        if personal:
            if (
                docker is None
                or not docker.is_absolute()
                or not docker.is_file()
                or not os.access(docker, os.X_OK)
            ):
                raise RestoreError("restore-candidate-docker-unavailable")
            try:
                options = {
                    "instance_root": instance_root,
                    "operation_root": root,
                    "release": release,
                    "repository_root": repository_root,
                    "recovery_config": recovery_config,
                    "capture_run_id": backup_evidence["capture_run_id"],
                    "operation_id": operation_id,
                    "instance_id": instance["instance_id"],
                    "docker": docker,
                }
                if docker_runner is not None:
                    options["runner"] = docker_runner
                candidate = candidate_factory(**options)
                candidate.prepare()
                candidate_state = "content-provider-ready"
            except (OSError, RuntimeError, ValueError, PersonalRestoreError) as error:
                receipt = {
                    "schema": RESTORE_RECEIPT_SCHEMA,
                    "ok": False,
                    "operation_id": operation_id,
                    "restored_at": restored_at,
                    "instance_id": instance["instance_id"],
                    "release_id": release.release_id,
                    "backup_operation_id": backup_evidence["operation_id"],
                    "backup_capture_run_id": backup_evidence["capture_run_id"],
                    "owners": [],
                    "failed_owner": None,
                    "failure": "isolated-runtime-prepare-failed",
                    "isolated": True,
                    "overwrites_live_root": False,
                    "starts_business_services": True,
                    "business_probes": "failed",
                    "cutover_allowed": False,
                    "candidate": {"state": "failed", "published_ports": 0},
                    "next_step": "inspect-private-restore-evidence",
                }
                write_receipt(
                    instance_root, f"restore-{operation_id}.json", receipt, apply=True,
                )
                raise RestoreError("isolated-runtime-prepare-failed", receipt) from error
        restored = []
        failed_owner = None
        failure = None
        for owner in release.recovery_owners:
            target = root / owner
            destination = approval = None
            if owner == "openviking-content" and candidate is not None:
                destination, approval = candidate.restore_destination()
            command = recovery_command(
                "restore",
                config=recovery_config,
                jobs=(owner,),
                run_id=backup_evidence["capture_run_id"],
                target=target,
                restore_destination=destination,
                destination_approval=approval,
                python=python,
            )
            try:
                result = runner(command, repository_root)
                restore_run_id = _restore_receipt(
                    result,
                    owner=owner,
                    capture_run_id=backup_evidence["capture_run_id"],
                )
                _private_directory(target)
            except (OSError, subprocess.SubprocessError, RestoreError):
                failed_owner = owner
                failure = "owner-restore-failed"
                break
            restored.append({
                "owner": owner,
                "restore_run_id": restore_run_id,
                "target": owner,
                "owner_verified": True,
                "business_probes": "not-run",
            })
        owner_ok = failed_owner is None and len(restored) == len(release.recovery_owners)
        probe = None
        probe_failure = None
        if owner_ok and candidate is not None:
            try:
                probe = candidate.probe({
                    row["owner"]: root / row["owner"] for row in restored
                })
                candidate_state = "verified-and-stopped"
                for row in restored:
                    row["business_probes"] = "passed"
            except (OSError, RuntimeError, ValueError, PersonalRestoreError):
                probe_failure = "business-probes-failed"
                candidate_state = "failed-and-stopped"
        elif candidate is not None:
            try:
                candidate.cleanup()
                candidate_state = "owner-restore-failed-and-stopped"
            except (OSError, RuntimeError, ValueError, PersonalRestoreError):
                candidate_state = "cleanup-incomplete"
                failure = "candidate-cleanup-incomplete"
        ok = owner_ok and (not personal or probe is not None) and failure is None
        if owner_ok and probe_failure:
            failure = probe_failure
        receipt = {
            "schema": RESTORE_RECEIPT_SCHEMA,
            "ok": ok,
            "operation_id": operation_id,
            "restored_at": restored_at,
            "instance_id": instance["instance_id"],
            "release_id": release.release_id,
            "backup_operation_id": backup_evidence["operation_id"],
            "backup_capture_run_id": backup_evidence["capture_run_id"],
            "owners": restored,
            "failed_owner": failed_owner,
            "failure": failure,
            "isolated": True,
            "overwrites_live_root": False,
            "starts_business_services": personal,
            "business_probes": "passed" if probe is not None else "not-run" if not personal else "failed",
            "business_probe_receipt": probe,
            "cutover_allowed": probe is not None,
            "candidate": {
                "state": candidate_state,
                "published_ports": 0,
                "data_root": "candidate/openviking-data" if personal else None,
            },
            "next_step": "confirm-verified-restore-cutover" if probe is not None else "inspect-private-restore-evidence",
        }
        write_receipt(
            instance_root,
            f"restore-{operation_id}.json",
            receipt,
            apply=True,
        )
        if not ok:
            reason = "isolated-owner-restore-failed" if not owner_ok else "isolated-business-probes-failed"
            raise RestoreError(reason, receipt)
        return receipt
