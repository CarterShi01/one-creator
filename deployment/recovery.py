"""Product-facing plans over the existing trusted owner recovery engine."""

from __future__ import annotations

import json
import os
import re
import stat
import sys
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path
from typing import Any

from deployment.config import personal_snapshot_consistency
from deployment.release import SUPPORTED_RECOVERY_OWNERS, Release

RECOVERY_PLAN_SCHEMA = "contextoctopus.recovery-plan/1"
BACKUP_EVIDENCE_SCHEMA = "contextoctopus.backup-evidence/1"
_RUN_ID = re.compile(r"[0-9a-f]{32}")
_INSTANCE_ID = re.compile(r"[0-9a-f]{32}")
_MAX_EVIDENCE_BYTES = 1024 * 1024

_OWNER_RECIPES = {
    "kanboard-owned": "storage/providers/kanboard/recovery.json",
    "oc-owned": "storage/storage-ops/recovery.json",
    "notebook-dr": "oc_app/modules/notebook/operations/recovery.json",
}


class RecoveryEvidenceError(ValueError):
    """Recovery receipts do not prove a complete release backup."""


def _pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        _require(key not in result, "duplicate backup evidence key")
        result[key] = value
    return result


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise RecoveryEvidenceError(message)


def _utc(value: Any) -> None:
    _require(isinstance(value, str) and value.endswith("Z"), "backup verified_at must be UTC")
    try:
        datetime.fromisoformat(value.removesuffix("Z") + "+00:00")
    except ValueError as error:
        raise RecoveryEvidenceError("backup verified_at must be RFC3339") from error


def _run_id(value: Any, label: str) -> str:
    _require(isinstance(value, str) and bool(_RUN_ID.fullmatch(value)), f"invalid {label}")
    return value


def _job(receipt: dict[str, Any], owner: str) -> dict[str, Any]:
    rows = receipt.get("jobs")
    if not isinstance(rows, list):
        raise RecoveryEvidenceError("recovery receipt jobs are invalid")
    matches = [row for row in rows if isinstance(row, dict) and row.get("job_id") == owner]
    _require(len(matches) == 1, "recovery receipt must contain each owner exactly once")
    return matches[0]


def build_backup_evidence(
    release: Release,
    capture_receipt: dict[str, Any],
    verification_receipts: Sequence[dict[str, Any]],
    *,
    instance_id: str,
    operation_id: str,
    verified_at: str,
) -> dict[str, Any]:
    """Bind trusted Ops capture/verify receipts to one immutable release.

    The product wrapper deliberately retains only non-secret identifiers.  It
    cannot turn a remote-payload check into restore evidence: every release
    owner needs a separate decrypted owner verification receipt.
    """
    _utc(verified_at)
    _require(bool(_INSTANCE_ID.fullmatch(instance_id)), "invalid backup instance ID")
    _require(bool(_RUN_ID.fullmatch(operation_id)), "invalid backup operation ID")
    _require(
        capture_receipt.get("schema") == "oc.ops-recovery-receipt/1"
        and capture_receipt.get("action") == "run"
        and capture_receipt.get("ok") is True
        and capture_receipt.get("status") == "success",
        "capture receipt is not a successful trusted recovery run",
    )
    capture_run_id = _run_id(capture_receipt.get("run_id"), "capture run ID")
    capture_owners = {
        row.get("job_id") for row in capture_receipt.get("jobs", [])
        if isinstance(row, dict)
    }
    _require(
        capture_owners == set(release.recovery_owners),
        "capture owners do not exactly match the release",
    )
    for owner in release.recovery_owners:
        row = _job(capture_receipt, owner)
        _require(
            row.get("capture_run_id") == capture_run_id
            and row.get("status") == "verified"
            and row.get("exported") is True
            and row.get("published") is True
            and row.get("verified") is True,
            "capture owner is not published and remotely verified",
        )

    by_owner: dict[str, dict[str, Any]] = {}
    for receipt in verification_receipts:
        _require(isinstance(receipt, dict), "verification receipt must be an object")
        _require(
            receipt.get("schema") == "oc.ops-recovery-receipt/1"
            and receipt.get("action") == "verify"
            and receipt.get("source_run_id") == capture_run_id
            and receipt.get("ok") is True
            and receipt.get("status") == "success",
            "owner verification is not a successful check of the capture run",
        )
        rows = receipt.get("jobs")
        if not isinstance(rows, list) or len(rows) != 1:
            raise RecoveryEvidenceError("verification must contain one owner")
        row = rows[0]
        if not isinstance(row, dict):
            raise RecoveryEvidenceError("verification owner is invalid")
        owner = row.get("job_id")
        if not isinstance(owner, str) or owner not in release.recovery_owners:
            raise RecoveryEvidenceError("verification owner is not in the release")
        _require(owner not in by_owner, "duplicate owner verification")
        _require(
            row.get("capture_run_id") == capture_run_id
            and row.get("status") == "verified"
            and row.get("published") is True
            and row.get("verified") is True
            and row.get("decrypted_verified") is True
            and row.get("verification_level") == "decrypted-owner-verify",
            "owner verification is not decrypted-owner-verify",
        )
        by_owner[owner] = {
            "owner": owner,
            "verification_run_id": _run_id(receipt.get("run_id"), "verification run ID"),
            "verification_level": "decrypted-owner-verify",
        }
    _require(set(by_owner) == set(release.recovery_owners), "not every release owner was verified")
    evidence = {
        "schema": BACKUP_EVIDENCE_SCHEMA,
        "ok": True,
        "instance_id": instance_id,
        "operation_id": operation_id,
        "release_id": release.release_id,
        "manifest_sha256": release.manifest_sha256,
        "capture_run_id": capture_run_id,
        "verified_at": verified_at,
        "owners": [by_owner[owner] for owner in release.recovery_owners],
    }
    validate_backup_evidence(release, evidence)
    return evidence


def validate_backup_evidence(
    release: Release,
    evidence: Any,
    *,
    instance_id: str | None = None,
) -> dict[str, Any]:
    """Validate the small product receipt before update or restore planning."""
    _require(isinstance(evidence, dict), "backup evidence must be an object")
    if evidence.get("schema") == "contextoctopus.personal-snapshot-receipt/1":
        required = {
            "schema", "ok", "instance_id", "release_id", "manifest_sha256",
            "operation_id", "created_at", "archive", "archive_sha256",
            "archive_bytes", "file_count", "payload_bytes", "coverage",
            "consistency", "verified", "services_resumed",
        }
        _require(set(evidence) == required, "invalid Personal snapshot evidence fields")
        _require(evidence.get("ok") is True, "Personal snapshot is not successful")
        evidence_instance = evidence.get("instance_id")
        _require(
            isinstance(evidence_instance, str) and bool(_INSTANCE_ID.fullmatch(evidence_instance)),
            "invalid backup instance ID",
        )
        if instance_id is not None:
            _require(evidence_instance == instance_id, "backup evidence belongs to a different instance")
        _run_id(evidence.get("operation_id"), "backup operation ID")
        _utc(evidence.get("created_at"))
        _require(
            evidence.get("release_id") == release.release_id
            and evidence.get("manifest_sha256") == release.manifest_sha256,
            "backup evidence belongs to a different release",
        )
        _require(
            evidence.get("coverage") == [
                "oc-app-data", "kanboard-data", "omnigent-artifacts",
                "omnigent-postgres", "prefect-server-data", "prefect-postgres",
                "prefect-worker-data", "private-instance-config", "instance-identity",
            ]
            and evidence.get("consistency") == personal_snapshot_consistency(release)
            and evidence.get("verified") is True
            and evidence.get("services_resumed") is True,
            "Personal snapshot does not prove complete consistent coverage",
        )
        _require(
            isinstance(evidence.get("archive"), str)
            and isinstance(evidence.get("archive_sha256"), str)
            and bool(re.fullmatch(r"[0-9a-f]{64}", evidence["archive_sha256"]))
            and type(evidence.get("archive_bytes")) is int
            and evidence["archive_bytes"] > 0
            and type(evidence.get("file_count")) is int
            and evidence["file_count"] >= 1
            and type(evidence.get("payload_bytes")) is int
            and evidence["payload_bytes"] >= 0,
            "Personal snapshot archive evidence is invalid",
        )
        return evidence
    _require(set(evidence) == {
        "schema", "ok", "instance_id", "operation_id", "release_id",
        "manifest_sha256", "capture_run_id", "verified_at", "owners",
    }, "invalid backup evidence fields")
    _require(evidence.get("schema") == BACKUP_EVIDENCE_SCHEMA, "unsupported backup evidence schema")
    _require(evidence.get("ok") is True, "backup evidence is not successful")
    evidence_instance = evidence.get("instance_id")
    _require(
        isinstance(evidence_instance, str) and bool(_INSTANCE_ID.fullmatch(evidence_instance)),
        "invalid backup instance ID",
    )
    if instance_id is not None:
        _require(evidence_instance == instance_id, "backup evidence belongs to a different instance")
    _run_id(evidence.get("operation_id"), "backup operation ID")
    _require(
        evidence.get("release_id") == release.release_id
        and evidence.get("manifest_sha256") == release.manifest_sha256,
        "backup evidence belongs to a different release",
    )
    _run_id(evidence.get("capture_run_id"), "capture run ID")
    _utc(evidence.get("verified_at"))
    rows = evidence.get("owners")
    _require(isinstance(rows, list), "backup owner evidence is invalid")
    owners: list[str] = []
    for row in rows:
        _require(isinstance(row, dict) and set(row) == {
            "owner", "verification_run_id", "verification_level",
        }, "invalid backup owner evidence fields")
        owner = row.get("owner")
        if not isinstance(owner, str):
            raise RecoveryEvidenceError("invalid backup owner")
        owners.append(owner)
        _run_id(row.get("verification_run_id"), "verification run ID")
        _require(
            row.get("verification_level") == "decrypted-owner-verify",
            "backup owner was not decrypted and verified",
        )
    _require(
        owners == list(release.recovery_owners) and len(owners) == len(set(owners)),
        "backup evidence does not exactly cover release owners",
    )
    return evidence


def load_backup_evidence(
    path: Path,
    release: Release,
    *,
    instance_id: str,
) -> dict[str, Any]:
    """Read one owner-only product receipt without accepting ambient state."""
    if not path.is_absolute():
        raise RecoveryEvidenceError("backup evidence path must be absolute")
    try:
        info = path.lstat()
        _require(
            stat.S_ISREG(info.st_mode)
            and info.st_uid == os.geteuid()
            and info.st_nlink == 1
            and stat.S_IMODE(info.st_mode) == 0o600
            and info.st_size <= _MAX_EVIDENCE_BYTES,
            "backup evidence file is unsafe",
        )
        document = json.loads(path.read_bytes(), object_pairs_hook=_pairs)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise RecoveryEvidenceError("backup evidence file is unreadable") from error
    if isinstance(document, dict) and document.get("schema") == "contextoctopus.personal-snapshot-receipt/1":
        # A snapshot receipt is useful only while its owner-only archive still
        # has the exact bytes it attests.  Derive the Instance root from the
        # canonical state/receipts location and perform the stronger check.
        try:
            instance_root = path.parents[2]
        except IndexError as error:
            raise RecoveryEvidenceError("Personal snapshot receipt location is invalid") from error
        from deployment.personal_snapshot import load_snapshot_receipt
        return load_snapshot_receipt(path, instance_root)
    return validate_backup_evidence(release, document, instance_id=instance_id)


def plan_backup(release: Release, config: Path) -> dict[str, Any]:
    blockers: list[str] = []
    if not config.is_absolute():
        blockers.append("recovery-config-must-be-absolute")
    unknown = sorted(set(release.recovery_owners) - SUPPORTED_RECOVERY_OWNERS)
    if unknown:
        blockers.append("unsupported-recovery-owner")
    jobs = [
        {"id": owner, "recipe": _OWNER_RECIPES[owner]}
        for owner in release.recovery_owners
        if owner in _OWNER_RECIPES
    ]
    return {
        "schema": RECOVERY_PLAN_SCHEMA,
        "action": "backup",
        "release_id": release.release_id,
        "config": str(config),
        "allowed": not blockers,
        "blockers": blockers,
        "jobs": jobs,
        "steps": [
            "validate-private-config",
            "enter-maintenance-window",
            "stop-and-drain-all-selected-writers",
            "capture-owner-backups",
            "publish-to-user-selected-target",
            "retrieve-decrypt-and-owner-verify",
            "write-combined-backup-receipt",
            "explicitly-resume-services",
        ],
        "consistency": "one-source-stopped-window-with-per-owner-capture-times",
        "automatic_resume": False,
        "complete_instance_checkpoint": False,
        "note": (
            "Every selected owner is verified, but the current engine does not claim "
            "an atomic cross-owner checkpoint."
        ),
    }


def recovery_command(
    action: str,
    *,
    config: Path,
    jobs: Sequence[str],
    run_id: str | None = None,
    target: Path | None = None,
    python: Path | None = None,
) -> tuple[str, ...]:
    """Build fixed argv for the trusted Ops CLI; never accept command text."""
    if action not in {"backup", "verify", "restore"}:
        raise ValueError("unsupported recovery action")
    if not config.is_absolute():
        raise ValueError("recovery config must be absolute")
    if not jobs or len(jobs) != len(set(jobs)):
        raise ValueError("unique recovery jobs are required")
    if set(jobs) - SUPPORTED_RECOVERY_OWNERS:
        raise ValueError("unsupported recovery job")
    executable = python or Path(sys.executable)
    if not executable.is_absolute():
        raise ValueError("Python executable must be absolute")
    command = [
        str(executable),
        "-B",
        "ops/recovery/cli.py",
        "run" if action == "backup" else action,
        "--config",
        str(config),
    ]
    for job in jobs:
        command.extend(("--job", job))
    if action == "backup":
        if (
            run_id is not None
            or target is not None
        ):
            raise ValueError("backup does not accept a run ID or restore target")
        command.extend(("--apply", "--source-stopped", "--approved-window"))
    elif action == "verify":
        if (
            not run_id
            or target is not None
        ):
            raise ValueError("verify requires a run ID and no restore target")
        command.extend((
            "--run-id", run_id,
            "--verification-level", "decrypted-owner-verify",
        ))
    else:
        if len(jobs) != 1 or not run_id or target is None or not target.is_absolute():
            raise ValueError("restore requires one job, a run ID and an absolute absent target")
        command.extend((
            "--run-id", run_id,
            "--target", str(target),
            "--apply",
            "--approved-window",
        ))
    return tuple(command)


def validate_recovery_bindings(repository_root: Path) -> dict[str, Any]:
    """Check that every product-level owner still has its trusted repository recipe."""
    checks = {
        owner: (repository_root / recipe).is_file()
        for owner, recipe in _OWNER_RECIPES.items()
    }
    return {
        "schema": "contextoctopus.recovery-bindings/1",
        "checks": checks,
        "ok": all(checks.values()),
    }
