"""Product-facing plans over the existing trusted owner recovery engine."""

from __future__ import annotations

import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from deployment.release import SUPPORTED_RECOVERY_OWNERS, Release

RECOVERY_PLAN_SCHEMA = "contextoctopus.recovery-plan/1"

_OWNER_RECIPES = {
    "oc-owned": "storage/storage-ops/recovery.json",
    "notebook-dr": "oc_app/modules/notebook/operations/recovery.json",
    "openviking-content": "storage/providers/openviking/recovery.json",
}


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
        if run_id is not None or target is not None:
            raise ValueError("backup does not accept a run ID or restore target")
        command.extend(("--apply", "--source-stopped", "--approved-window"))
    elif action == "verify":
        if not run_id or target is not None:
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
