"""Guarded manual rollback to the previous same-format signed release."""

from __future__ import annotations

import json
import os
import re
import subprocess
import urllib.error
import urllib.request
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
from deployment.docker_environment import local_docker_environment
from deployment.executor import InstallError, validate_compose_model
from deployment.instance import (
    inspect_instance,
    maintenance_lock,
    require_receipt_absent,
    rollback_release,
    write_receipt,
)
from deployment.model import build_plan
from deployment.pairing import ensure_instance_identity
from deployment.personal_first_run import load_personal_runtime_environment
from deployment.platforms import current_architecture
from deployment.release import Release, load_installed_release
from deployment.signature import signature_matches_release
from deployment.timestamps import validate_utc_timestamp

ROLLBACK_RECEIPT_SCHEMA = "contextoctopus.rollback-receipt/1"
ROLLBACK_PLAN_SCHEMA = "contextoctopus.lifecycle-plan/1"
_OPERATION_ID = re.compile(r"[0-9a-f]{32}")

Runner = Callable[[Sequence[str], Path], subprocess.CompletedProcess[str]]
Probe = Callable[[dict[str, Any]], bool]


class RollbackError(RuntimeError):
    """Manual rollback failed without treating data rollback as code rollback."""

    def __init__(self, message: str, receipt: dict[str, Any] | None = None):
        super().__init__(message)
        self.receipt = receipt


def _run(command: Sequence[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        list(command), cwd=cwd, check=False, capture_output=True, text=True,
        timeout=600, env=local_docker_environment(),
    )


def _probe(item: dict[str, Any]) -> bool:
    request = urllib.request.Request(item["url"], method="GET")
    try:
        with urllib.request.urlopen(request, timeout=8) as response:
            return response.status in item["statuses"]
    except (urllib.error.URLError, TimeoutError, OSError):
        return False


def _signature_ok(signature: dict[str, Any], release: Release) -> bool:
    return signature_matches_release(signature, release)


def plan_rollback(
    instance_root: Path,
    *,
    signature_verified: bool,
) -> dict[str, Any]:
    """Plan only a code rollback whose data format is unchanged."""
    instance = inspect_instance(instance_root)
    current_id = instance.get("current_release_id")
    previous_id = instance.get("previous_release_id")
    if not isinstance(current_id, str) or not isinstance(previous_id, str):
        raise RollbackError("current-and-previous-releases-are-required")
    current = load_installed_release(instance_root / "releases" / current_id)
    previous = load_installed_release(instance_root / "releases" / previous_id)
    blockers = []
    if current.data_format != previous.data_format:
        blockers.append("data-format-changed-use-isolated-restore")
    if not signature_verified:
        blockers.append("previous-release-signature-not-verified")
    return {
        "schema": ROLLBACK_PLAN_SCHEMA,
        "action": "rollback",
        "instance_id": instance["instance_id"],
        "from_release_id": current.release_id,
        "to_release_id": previous.release_id,
        "from_version": current.version,
        "to_version": previous.version,
        "data_format": current.data_format,
        "allowed": not blockers,
        "blockers": blockers,
        "steps": [
            "verify-previous-release-signature",
            "validate-canonical-config-against-previous-release",
            "validate-previous-compose-model",
            "stop-current-release",
            "start-previous-release",
            "run-previous-ready-probes",
            "swap-current-and-previous-pointers",
            "write-rollback-receipt",
        ],
        "failure_policy": "restart-and-probe-current-release",
        "restores_data": False,
    }


def _invoke(
    runner: Runner,
    command: Sequence[str],
    cwd: Path,
    failure: str,
) -> subprocess.CompletedProcess[str]:
    try:
        result = runner(command, cwd)
    except (OSError, subprocess.SubprocessError) as error:
        raise RollbackError(failure) from error
    if result.returncode != 0:
        raise RollbackError(failure)
    return result


def _write_runtime_environment(
    path: Path,
    environment: dict[str, str],
    failure: str,
) -> None:
    try:
        write_environment(path, environment, replace=True, apply=True)
    except (ConfigError, OSError) as error:
        raise RollbackError(failure) from error


def _probe_release(release: Release, probe: Probe) -> list[dict[str, Any]]:
    evidence = [{"id": item["id"], "ok": bool(probe(item))} for item in release.probes]
    if not all(item["ok"] for item in evidence):
        raise RollbackError("previous-release-probe-failed")
    return evidence


def execute_rollback(
    instance_root: Path,
    signature: dict[str, Any],
    *,
    operation_id: str,
    rolled_back_at: str,
    docker: Path,
    runner: Runner = _run,
    probe: Probe = _probe,
    apply: bool = False,
) -> dict[str, Any]:
    """Start and probe the previous release before atomically swapping pointers."""
    if apply is not True:
        raise RollbackError("rollback-requires-apply")
    if not _OPERATION_ID.fullmatch(operation_id):
        raise RollbackError("invalid-rollback-operation-id")
    try:
        validate_utc_timestamp(rolled_back_at, "rolled_back_at")
    except ValueError as error:
        raise RollbackError("rollback-time-must-be-utc-rfc3339") from error
    if not docker.is_absolute() or not docker.is_file() or not os.access(docker, os.X_OK):
        raise RollbackError("docker-path-must-be-absolute")

    with maintenance_lock(instance_root):
        instance = inspect_instance(instance_root)
        require_receipt_absent(instance_root, f"rollback-{operation_id}.json")
        current_id = instance.get("current_release_id")
        previous_id = instance.get("previous_release_id")
        if not isinstance(current_id, str) or not isinstance(previous_id, str):
            raise RollbackError("current-and-previous-releases-are-required")
        current = load_installed_release(instance_root / "releases" / current_id)
        previous = load_installed_release(instance_root / "releases" / previous_id)
        if not _signature_ok(signature, previous):
            raise RollbackError("previous-release-signature-not-verified")
        action = plan_rollback(instance_root, signature_verified=True)
        if not action["allowed"]:
            raise RollbackError("rollback-plan-blocked")
        if current_architecture() not in previous.architectures:
            raise RollbackError("previous-release-does-not-support-host-architecture")

        current_user_environment = load_config(
            instance_root / "config" / "instance.json", current,
        )
        previous_user_environment = load_config(
            instance_root / "config" / "instance.json", previous,
        )
        identity = ensure_instance_identity(instance_root)
        personal_environment = (
            load_personal_runtime_environment(instance_root)
            if is_full_personal_release(current) or is_full_personal_release(previous)
            else {}
        )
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
        previous_environment = {
            **previous_user_environment,
            **release_owned_environment(previous),
            **(
                personal_environment
                if is_full_personal_release(previous)
                else {}
            ),
            **owned_environment,
        }
        runtime_path = instance_root / "config" / "runtime.env"
        _write_runtime_environment(
            runtime_path,
            previous_environment,
            "previous-runtime-environment-write-failed",
        )
        placement = build_plan(instance["target"], instance_root)
        current_prefix = command_prefix(docker, instance_root, current)
        previous_prefix = command_prefix(docker, instance_root, previous)
        try:
            rendered = _invoke(
                runner,
                (*previous_prefix, "config", "--format", "json"),
                previous.root,
                "previous-compose-config-failed",
            )
            try:
                model = json.loads(rendered.stdout)
                compose_evidence = validate_compose_model(model, previous, placement)
            except (json.JSONDecodeError, InstallError) as error:
                raise RollbackError("previous-compose-model-invalid") from error
        finally:
            # The current release remains live throughout this validation.
            # Always restore its exact environment, including when the
            # previous model is rejected, so a later restart stays valid.
            _write_runtime_environment(
                runtime_path,
                current_environment,
                "current-runtime-environment-restore-failed",
            )

        try:
            _invoke(
                runner, (*current_prefix, "down"), current.root,
                "current-compose-down-failed",
            )
            _write_runtime_environment(
                runtime_path,
                previous_environment,
                "previous-runtime-environment-write-failed",
            )
            _invoke(
                runner,
                (*previous_prefix, "up", "--detach", "--wait", "--wait-timeout", "180"),
                previous.root,
                "previous-compose-up-failed",
            )
            probes = _probe_release(previous, probe)
        except RollbackError as failure:
            try:
                runner((*previous_prefix, "down"), previous.root)
            except (OSError, subprocess.SubprocessError):
                pass
            current_ready = False
            try:
                _write_runtime_environment(
                    runtime_path,
                    current_environment,
                    "current-runtime-environment-restore-failed",
                )
                restarted = runner(
                    (*current_prefix, "up", "--detach", "--wait", "--wait-timeout", "180"),
                    current.root,
                )
                if restarted.returncode == 0:
                    _probe_release(current, probe)
                    current_ready = True
            except (OSError, subprocess.SubprocessError, RollbackError):
                current_ready = False
            receipt = {
                "schema": ROLLBACK_RECEIPT_SCHEMA,
                "ok": False,
                "operation_id": operation_id,
                "rolled_back_at": rolled_back_at,
                "instance_id": instance["instance_id"],
                "from_release_id": current.release_id,
                "to_release_id": previous.release_id,
                "data_format": current.data_format,
                "result": "rollback-failed-current-restarted" if current_ready else "rollback-failed",
                "failure": str(failure),
                "service_state": "current-release-ready" if current_ready else "unknown",
                "release_pointer_changed": False,
                "restores_data": False,
            }
            write_receipt(
                instance_root, f"rollback-{operation_id}.json", receipt, apply=True,
            )
            raise RollbackError(str(failure), receipt) from failure

        pointer = rollback_release(instance_root, apply=True)
        receipt = {
            "schema": ROLLBACK_RECEIPT_SCHEMA,
            "ok": True,
            "operation_id": operation_id,
            "rolled_back_at": rolled_back_at,
            "instance_id": instance["instance_id"],
            "compose_project": COMPOSE_PROJECT,
            "from_release_id": current.release_id,
            "to_release_id": previous.release_id,
            "data_format": current.data_format,
            "result": "rolled-back",
            "compose": compose_evidence,
            "probes": probes,
            "release_pointer": {
                "current": pointer["current"],
                "previous": pointer["previous"],
            },
            "restores_data": False,
        }
        write_receipt(instance_root, f"rollback-{operation_id}.json", receipt, apply=True)
        return receipt
