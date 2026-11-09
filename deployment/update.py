"""Guarded, receipt-producing update executor for one owned instance."""

from __future__ import annotations

import json
import os
import re
import stat
import subprocess
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from deployment.compose import COMPOSE_PROJECT, command_prefix
from deployment.config import (
    ConfigError,
    is_full_personal_release,
    load_config,
    release_owned_environment,
    runtime_owned_environment,
    write_environment,
)
from deployment.executor import (
    InstallError,
    Probe,
    Runner,
    _invoke,
    _probe,
    _run,
    validate_compose_model,
)
from deployment.instance import (
    inspect_instance,
    maintenance_lock,
    require_receipt_absent,
    stage_release,
    switch_release,
    write_receipt,
)
from deployment.lifecycle import STATE_SCHEMA, plan_update
from deployment.model import build_plan
from deployment.pairing import ensure_instance_identity
from deployment.personal_first_run import (
    load_personal_runtime_environment,
    upgrade_personal_secrets,
)
from deployment.platforms import current_architecture
from deployment.release import Release, load_installed_release, load_release
from deployment.signature import signature_matches_release
from deployment.timestamps import validate_utc_timestamp

UPDATE_RECEIPT_SCHEMA = "contextoctopus.update-receipt/1"
MIGRATION_EVIDENCE_SCHEMA = "contextoctopus.migration-evidence/1"
_OPERATION_ID = re.compile(r"[0-9a-f]{32}")

Migration = Callable[[Release, Release], dict[str, Any]]


class UpdateError(RuntimeError):
    """The update was rejected or failed; receipt is safe product evidence."""

    def __init__(self, message: str, receipt: dict[str, Any] | None = None):
        super().__init__(message)
        self.receipt = receipt


def _signature_ok(signature: dict[str, Any], release: Release) -> bool:
    return signature_matches_release(signature, release)


def _runtime_environment(path: Path) -> None:
    try:
        info = path.lstat()
    except OSError as error:
        raise UpdateError("runtime-environment-unavailable") from error
    if not (
        stat.S_ISREG(info.st_mode)
        and info.st_uid == os.geteuid()
        and info.st_nlink == 1
        and stat.S_IMODE(info.st_mode) == 0o600
    ):
        raise UpdateError("runtime-environment-unsafe")


def _compose(
    runner: Runner,
    command: Sequence[str],
    cwd: Path,
    failure: str,
) -> None:
    result = _invoke(runner, command, cwd, failure + "-execution-failed")
    if result.returncode != 0:
        raise UpdateError(failure)


def _write_runtime_environment(
    path: Path,
    environment: dict[str, str],
    failure: str,
) -> None:
    try:
        write_environment(path, environment, replace=True, apply=True)
    except (ConfigError, OSError) as error:
        raise UpdateError(failure) from error


def _verify_staged_signature(release: Release, signature: dict[str, Any]) -> None:
    if not signature_matches_release(signature, release):
        raise UpdateError("staged-signature-mismatch")


def _backup_receipt_fields(backup_evidence: dict[str, Any]) -> dict[str, Any]:
    """Normalize both supported backup schemas before any update side effect.

    Owner-recovery evidence has a separate capture run, while the complete
    Personal snapshot is itself the capture.  Keep the capture field nullable
    instead of treating the Personal operation ID as a different identifier.
    """
    operation_id = backup_evidence.get("operation_id")
    if not isinstance(operation_id, str) or not _OPERATION_ID.fullmatch(operation_id):
        raise UpdateError("backup-operation-id-invalid")
    capture_run_id = backup_evidence.get("capture_run_id")
    if capture_run_id is not None and (
        not isinstance(capture_run_id, str)
        or not _OPERATION_ID.fullmatch(capture_run_id)
    ):
        raise UpdateError("backup-capture-run-id-invalid")
    return {
        "backup_operation_id": operation_id,
        "backup_capture_run_id": capture_run_id,
    }


def _probe_release(release: Release, probe: Probe) -> list[dict[str, Any]]:
    evidence = [{"id": item["id"], "ok": bool(probe(item))} for item in release.probes]
    if not all(item["ok"] for item in evidence):
        raise UpdateError("release-probe-failed")
    return evidence


def _migration_evidence(
    current: Release,
    target: Release,
    migration: Migration | None,
) -> dict[str, Any] | None:
    if current.data_format == target.data_format:
        return None
    if migration is None:
        raise UpdateError("trusted-data-migration-unavailable")
    try:
        evidence = migration(current, target)
    except Exception as error:
        raise UpdateError("trusted-data-migration-failed") from error
    expected = {
        "schema": MIGRATION_EVIDENCE_SCHEMA,
        "from_data_format": current.data_format,
        "to_data_format": target.data_format,
        "applied": True,
    }
    if evidence != expected:
        raise UpdateError("trusted-data-migration-evidence-invalid")
    return evidence


def execute_update(
    instance_root: Path,
    release: Release,
    signature: dict[str, Any],
    backup_evidence: dict[str, Any],
    *,
    operation_id: str,
    updated_at: str,
    docker: Path,
    runner: Runner = _run,
    probe: Probe = _probe,
    migration: Migration | None = None,
    apply: bool = False,
) -> dict[str, Any]:
    """Apply one signed release; never execute release-provided hooks or shell."""
    if apply is not True:
        raise UpdateError("update-requires-apply")
    if not _OPERATION_ID.fullmatch(operation_id):
        raise UpdateError("invalid-update-operation-id")
    try:
        validate_utc_timestamp(updated_at, "updated_at")
    except ValueError as error:
        raise UpdateError("update-time-must-be-utc-rfc3339") from error
    if not _signature_ok(signature, release):
        raise UpdateError("release-signature-not-verified")
    if not docker.is_absolute() or not docker.is_file() or not os.access(docker, os.X_OK):
        raise UpdateError("docker-path-must-be-absolute")
    if current_architecture() not in release.architectures:
        raise UpdateError("release-does-not-support-host-architecture")

    with maintenance_lock(instance_root):
        instance = inspect_instance(instance_root)
        require_receipt_absent(instance_root, f"update-{operation_id}.json")
        current_id = instance.get("current_release_id")
        if not isinstance(current_id, str):
            raise UpdateError("current-release-unavailable")
        current = load_installed_release(instance_root / "releases" / current_id)
        state = {
            "schema": STATE_SCHEMA,
            "instance_id": instance["instance_id"],
            "current_version": current.version,
            "data_format": current.data_format,
        }
        action = plan_update(
            state,
            current,
            release,
            signature_verified=True,
            backup_evidence=backup_evidence,
        )
        if not action["allowed"]:
            raise UpdateError("update-plan-blocked")
        # Materialize every value needed by either success or failure receipts
        # before staging, rewriting runtime.env, or stopping the current release.
        backup_receipt_fields = _backup_receipt_fields(backup_evidence)
        if current.data_format != release.data_format and migration is None:
            raise UpdateError("trusted-data-migration-unavailable")
        _runtime_environment(instance_root / "config" / "runtime.env")
        staged_root = stage_release(instance_root, release, apply=True)
        target = load_release(staged_root)
        _verify_staged_signature(target, signature)
        current_user_environment = load_config(
            instance_root / "config" / "instance.json",
            current,
        )
        target_user_environment = load_config(
            instance_root / "config" / "instance.json",
            target,
        )
        identity = ensure_instance_identity(instance_root)
        if is_full_personal_release(target) or is_full_personal_release(current):
            # Personal credentials are instance-owned and stable.  A newer
            # release may add a bounded credential, but must never rotate the
            # existing Account, database, OIDC or service credentials while
            # crossing an older installed release.
            upgrade_personal_secrets(instance_root, apply=True)
            personal_environment = load_personal_runtime_environment(instance_root)
        else:
            personal_environment = {}
        owned_environment = runtime_owned_environment(
            instance_root,
            instance_id=instance["instance_id"],
            instance_key_thumbprint=identity["public_key_thumbprint"],
        )
        current_environment = {
            **current_user_environment,
            **release_owned_environment(current),
            **(
                personal_environment
                if is_full_personal_release(current)
                else {}
            ),
            **owned_environment,
        }
        target_environment = {
            **target_user_environment,
            **release_owned_environment(target),
            **(
                personal_environment
                if is_full_personal_release(target)
                else {}
            ),
            **owned_environment,
        }
        runtime_path = instance_root / "config" / "runtime.env"
        _write_runtime_environment(
            runtime_path,
            target_environment,
            "target-runtime-environment-write-failed",
        )
        placement = build_plan(instance["target"], instance_root)
        target_prefix = command_prefix(docker, instance_root, target)
        current_prefix = command_prefix(docker, instance_root, current)

        try:
            rendered = _invoke(
                runner,
                (*target_prefix, "config", "--format", "json"),
                target.root,
                "compose-config-execution-failed",
            )
            if rendered.returncode != 0:
                raise UpdateError("compose-config-failed")
            try:
                compose_model = json.loads(rendered.stdout)
            except (ValueError, TypeError) as error:
                raise UpdateError("compose-config-output-invalid") from error
            try:
                compose_evidence = validate_compose_model(compose_model, target, placement)
            except InstallError as error:
                raise UpdateError(str(error)) from error
            _compose(
                runner,
                (*target_prefix, "pull", "--policy", "always"),
                target.root,
                "compose-pull-failed",
            )
        finally:
            # runtime.env is shared by every installed release.  Target
            # validation deliberately uses the target environment, but an
            # older Compose model may require a release-owned variable that
            # the target removed (for example the former Panel image).  Even a
            # failed preflight must leave the live release restartable.
            _write_runtime_environment(
                runtime_path,
                current_environment,
                "current-runtime-environment-restore-failed",
            )

        migration_attempted = False
        migrated = False
        migration_evidence = None
        try:
            _compose(runner, (*current_prefix, "down"), current.root, "current-compose-down-failed")
            _write_runtime_environment(
                runtime_path,
                target_environment,
                "target-runtime-environment-write-failed",
            )
            migration_attempted = current.data_format != target.data_format
            migration_evidence = _migration_evidence(current, target, migration)
            migrated = migration_evidence is not None
            _compose(
                runner,
                (*target_prefix, "up", "--detach", "--wait", "--wait-timeout", "180"),
                target.root,
                "target-compose-up-failed",
            )
            probes = _probe_release(target, probe)
        except UpdateError as failure:
            try:
                runner((*target_prefix, "down"), target.root)
            except (OSError, subprocess.SubprocessError):
                pass
            rollback_started = False
            restore_required = migrated or migration_attempted
            if not restore_required:
                try:
                    # runtime.env is instance-global. The target release's
                    # digest-pinned images and interpolation defaults cannot
                    # be used to restart the previous Compose model: doing so
                    # can turn a recoverable target failure into a second,
                    # unrelated rollback failure. Restore the exact canonical
                    # environment for the current release before starting it.
                    _write_runtime_environment(
                        runtime_path,
                        current_environment,
                        "current-runtime-environment-restore-failed",
                    )
                    rollback = runner(
                        (*current_prefix, "up", "--detach", "--wait", "--wait-timeout", "180"),
                        current.root,
                    )
                    rollback_started = rollback.returncode == 0
                    if rollback_started:
                        try:
                            _probe_release(current, probe)
                        except UpdateError:
                            rollback_started = False
                except (OSError, subprocess.SubprocessError, UpdateError):
                    rollback_started = False
            result = "restore-required" if restore_required else (
                "rolled-back" if rollback_started else "rollback-failed"
            )
            receipt = {
                "schema": UPDATE_RECEIPT_SCHEMA,
                "ok": False,
                "operation_id": operation_id,
                "updated_at": updated_at,
                "instance_id": instance["instance_id"],
                "compose_project": COMPOSE_PROJECT,
                "from_release_id": current.release_id,
                "to_release_id": target.release_id,
                "from_data_format": current.data_format,
                "to_data_format": target.data_format,
                **backup_receipt_fields,
                "migration": migration_evidence,
                "result": result,
                "failure": str(failure),
                "service_state": "stopped" if restore_required else (
                    "previous-release-started" if rollback_started else "unknown"
                ),
                "restore_required": restore_required,
            }
            write_receipt(
                instance_root, f"update-{operation_id}.json", receipt, apply=True,
            )
            raise UpdateError(str(failure), receipt) from failure

        pointer = switch_release(instance_root, target.release_id, apply=True)
        receipt = {
            "schema": UPDATE_RECEIPT_SCHEMA,
            "ok": True,
            "operation_id": operation_id,
            "updated_at": updated_at,
            "instance_id": instance["instance_id"],
            "compose_project": COMPOSE_PROJECT,
            "from_release_id": current.release_id,
            "to_release_id": target.release_id,
            "from_data_format": current.data_format,
            "to_data_format": target.data_format,
            **backup_receipt_fields,
            "migration": migration_evidence,
            "result": "updated",
            "compose": compose_evidence,
            "probes": probes,
            "release_pointer": {
                "current": pointer["current"],
                "previous": pointer["previous"],
            },
            "restore_required": False,
        }
        write_receipt(instance_root, f"update-{operation_id}.json", receipt, apply=True)
        return receipt
