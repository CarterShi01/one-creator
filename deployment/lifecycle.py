"""Pure lifecycle decisions shared by every deployment placement."""

from __future__ import annotations

from typing import Any

from deployment.model import DeploymentPlan
from deployment.recovery import RecoveryEvidenceError, validate_backup_evidence
from deployment.release import Release

ACTION_SCHEMA = "contextoctopus.lifecycle-plan/1"
STATE_SCHEMA = "contextoctopus.instance-state/1"


def plan_install(
    placement: DeploymentPlan,
    doctor: dict[str, Any],
    release: Release,
    *,
    signature_verified: bool,
) -> dict[str, Any]:
    blockers: list[str] = []
    if not doctor.get("host_ready"):
        blockers.append("host-not-ready")
    if doctor.get("target") != placement.target:
        blockers.append("doctor-target-mismatch")
    if doctor.get("instance_root") != str(placement.instance_root):
        blockers.append("doctor-root-mismatch")
    if not signature_verified:
        blockers.append("signature-not-verified")
    return {
        "schema": ACTION_SCHEMA,
        "action": "install",
        "target": placement.target,
        "instance_root": str(placement.instance_root),
        "release_id": release.release_id,
        "version": release.version,
        "data_format": release.data_format,
        "allowed": not blockers,
        "blockers": blockers,
        "steps": [
            "verify-release",
            "acquire-instance-lock",
            "create-owned-layout",
            "persist-canonical-private-config",
            "validate-compose",
            "pull-pinned-images",
            "start-compose",
            "run-ready-probes",
            "write-install-receipt",
            "offer-agent-connection",
        ],
        "failure_policy": "stop-and-preserve-diagnostics",
    }


def plan_update(
    state: dict[str, Any],
    current_release: Release,
    release: Release,
    *,
    signature_verified: bool,
    backup_evidence: dict[str, Any] | None,
) -> dict[str, Any]:
    blockers: list[str] = []
    if state.get("schema") != STATE_SCHEMA:
        blockers.append("invalid-instance-state")
    current_version = state.get("current_version")
    current_format = state.get("data_format")
    if (
        current_version != current_release.version
        or current_format != current_release.data_format
    ):
        blockers.append("current-release-state-mismatch")
    if current_release.release_id == release.release_id:
        blockers.append("release-already-current")
    if not isinstance(current_format, int) or current_format < 1:
        blockers.append("invalid-current-data-format")
    elif release.data_format < current_format:
        blockers.append("data-format-downgrade")
    if not signature_verified:
        blockers.append("signature-not-verified")
    try:
        validate_backup_evidence(
            current_release,
            backup_evidence,
            instance_id=state.get("instance_id"),
        )
    except RecoveryEvidenceError:
        blockers.append("verified-backup-required")
    rollback = "release-switch" if current_format == release.data_format else "isolated-restore"
    return {
        "schema": ACTION_SCHEMA,
        "action": "update",
        "current_version": current_version,
        "target_version": release.version,
        "current_data_format": current_format,
        "target_data_format": release.data_format,
        "allowed": not blockers,
        "blockers": blockers,
        "steps": [
            "verify-release",
            "doctor",
            "verify-pre-update-backup",
            "pull-pinned-images",
            "enter-maintenance-window",
            "apply-migration-if-required",
            "start-target-release",
            "run-ready-and-business-probes",
            "commit-update-receipt",
        ],
        "failure_policy": (
            "switch-to-previous-release"
            if rollback == "release-switch"
            else "stop-and-restore-pre-update-backup-to-isolated-root"
        ),
        "rollback_mode": rollback,
    }


def plan_restore(
    state: dict[str, Any],
    current_release: Release,
    *,
    backup_evidence: dict[str, Any] | None,
    target_absent: bool,
) -> dict[str, Any]:
    blockers: list[str] = []
    if state.get("schema") != STATE_SCHEMA:
        blockers.append("invalid-instance-state")
    try:
        validate_backup_evidence(
            current_release,
            backup_evidence,
            instance_id=state.get("instance_id"),
        )
    except RecoveryEvidenceError:
        blockers.append("verified-backup-required")
    if not target_absent:
        blockers.append("restore-target-must-be-absent")
    return {
        "schema": ACTION_SCHEMA,
        "action": "restore",
        "allowed": not blockers,
        "blockers": blockers,
        "steps": [
            "acquire-maintenance-lock",
            "retrieve-and-verify-backup",
            "restore-to-absent-isolated-root",
            "run-owner-verification",
            "run-minimum-business-probes",
            "write-restore-receipt",
            "request-explicit-cutover",
        ],
        "overwrites_live_root": False,
        "starts_business_services": False,
    }
