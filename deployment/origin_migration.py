"""Guarded public-origin migration for one installed Personal instance."""

from __future__ import annotations

import http.client
import json
import os
import re
import ssl
import subprocess
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from deployment.compose import COMPOSE_PROJECT, command_prefix
from deployment.config import (
    ConfigError,
    is_full_personal_release,
    load_config,
    release_owned_environment,
    runtime_owned_environment,
    write_environment,
    write_private_config,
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
from deployment.instance import inspect_instance, maintenance_lock, require_receipt_absent, write_receipt
from deployment.model import build_plan
from deployment.pairing import ensure_instance_identity
from deployment.personal_first_run import load_personal_runtime_environment
from deployment.release import Release, load_installed_release
from deployment.timestamps import validate_utc_timestamp

ORIGIN_MIGRATION_PLAN_SCHEMA = "contextoctopus.origin-migration-plan/1"
ORIGIN_MIGRATION_RECEIPT_SCHEMA = "contextoctopus.origin-migration-receipt/1"
_OPERATION_ID = re.compile(r"[0-9a-f]{32}")
_HOSTNAME = re.compile(
    r"(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+"
    r"[a-z](?:[a-z0-9-]{0,61}[a-z0-9])?",
)
_PUBLIC_NAMES = (
    "OC_APP_ALLOWED_HOSTS",
    "OC_OMNIGENT_PUBLIC_ORIGIN",
    "OC_PRIVATE_PUBLIC_ORIGIN",
)
PublicProbe = Callable[[str, str], dict[str, Any]]


class OriginMigrationError(RuntimeError):
    """An origin migration was rejected or rolled back."""

    def __init__(self, message: str, receipt: dict[str, Any] | None = None):
        super().__init__(message)
        self.receipt = receipt


def _https_origin(value: str, label: str) -> tuple[str, str]:
    if not isinstance(value, str):
        raise OriginMigrationError(f"{label}-invalid")
    try:
        parsed = urlsplit(value)
        port = parsed.port
    except ValueError as error:
        raise OriginMigrationError(f"{label}-must-be-a-canonical-https-origin") from error
    hostname = parsed.hostname or ""
    if (
        parsed.scheme != "https"
        or parsed.username is not None
        or parsed.password is not None
        or port is not None
        or parsed.path
        or parsed.query
        or parsed.fragment
        or hostname != hostname.lower()
        or not _HOSTNAME.fullmatch(hostname)
        or value != f"https://{hostname}"
    ):
        raise OriginMigrationError(f"{label}-must-be-a-canonical-https-origin")
    return value, hostname


def _current(instance_root: Path) -> tuple[dict[str, Any], Release, dict[str, str]]:
    instance = inspect_instance(instance_root)
    release_id = instance.get("current_release_id")
    if not isinstance(release_id, str):
        raise OriginMigrationError("current-release-unavailable")
    release = load_installed_release(instance_root / "releases" / release_id)
    if not is_full_personal_release(release):
        raise OriginMigrationError("origin-migration-requires-personal-release")
    environment = load_config(instance_root / "config" / "instance.json", release)
    if any(not environment.get(name) for name in _PUBLIC_NAMES):
        raise OriginMigrationError("current-origin-configuration-incomplete")
    return instance, release, environment


def plan_origin_migration(
    instance_root: Path,
    private_origin: str,
    workbench_origin: str,
) -> dict[str, Any]:
    """Return a secret-free migration plan without changing the instance."""
    if not instance_root.is_absolute():
        raise OriginMigrationError("instance-root-must-be-absolute")
    private, private_host = _https_origin(private_origin, "private-origin")
    workbench, _workbench_host = _https_origin(workbench_origin, "workbench-origin")
    if private == workbench:
        raise OriginMigrationError("private-and-workbench-origins-must-differ")
    instance, release, current = _current(instance_root)
    proposed = {
        **current,
        "OC_APP_ALLOWED_HOSTS": private_host,
        "OC_OMNIGENT_PUBLIC_ORIGIN": workbench,
        "OC_PRIVATE_PUBLIC_ORIGIN": private,
    }
    changed = [name for name in _PUBLIC_NAMES if current[name] != proposed[name]]
    return {
        "schema": ORIGIN_MIGRATION_PLAN_SCHEMA,
        "allowed": bool(changed),
        "reason": None if changed else "origins-already-current",
        "instance_id": instance["instance_id"],
        "release_id": release.release_id,
        "from": {
            "private_origin": current["OC_PRIVATE_PUBLIC_ORIGIN"],
            "workbench_origin": current["OC_OMNIGENT_PUBLIC_ORIGIN"],
        },
        "to": {"private_origin": private, "workbench_origin": workbench},
        "changed": changed,
        "preconditions": [
            "new origins resolve directly to the Instance host",
            "new origins present publicly trusted TLS certificates",
            "new origins proxy only to the loopback Personal surfaces",
        ],
        "rollback": "restore-canonical-config-and-reconcile-current-release",
    }


def _bounded_https_get(origin: str, path: str) -> tuple[int, bytes]:
    _value, hostname = _https_origin(origin, "probe-origin")
    connection = http.client.HTTPSConnection(
        hostname,
        443,
        timeout=15,
        context=ssl.create_default_context(),
    )
    try:
        connection.request("GET", path, headers={
            "Accept": "application/json, text/plain",
            "User-Agent": "ContextOctopus-Origin-Migration/1",
        })
        response = connection.getresponse()
        body = response.read(4097)
        if len(body) > 4096:
            raise OriginMigrationError("public-origin-probe-response-too-large")
        return response.status, body
    except (OSError, ssl.SSLError, http.client.HTTPException) as error:
        raise OriginMigrationError("public-origin-probe-unreachable") from error
    finally:
        connection.close()


def probe_public_origins(private_origin: str, workbench_origin: str) -> dict[str, Any]:
    """Prove exact public DNS/TLS/proxy reachability without following redirects."""
    private_status, private_body = _bounded_https_get(private_origin, "/healthz")
    workbench_status, workbench_body = _bounded_https_get(workbench_origin, "/health")
    try:
        workbench_document = json.loads(workbench_body)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise OriginMigrationError("workbench-public-probe-invalid") from error
    if private_status != 200 or private_body.strip() != b"ok":
        raise OriginMigrationError("private-public-probe-failed")
    if workbench_status != 200 or workbench_document != {"status": "ok"}:
        raise OriginMigrationError("workbench-public-probe-failed")
    return {
        "private": {"origin": private_origin, "path": "/healthz", "status": 200, "ok": True},
        "workbench": {"origin": workbench_origin, "path": "/health", "status": 200, "ok": True},
    }


def _runtime_environment(
    instance_root: Path,
    instance: dict[str, Any],
    release: Release,
    user_environment: dict[str, str],
) -> dict[str, str]:
    identity = ensure_instance_identity(instance_root)
    return {
        **user_environment,
        **release_owned_environment(release),
        **load_personal_runtime_environment(instance_root),
        **runtime_owned_environment(
            instance_root,
            instance_id=instance["instance_id"],
            instance_key_thumbprint=identity["public_key_thumbprint"],
        ),
    }


def _compose(
    runner: Runner,
    command: Sequence[str],
    cwd: Path,
    failure: str,
) -> None:
    result = _invoke(runner, command, cwd, failure + "-execution-failed")
    if result.returncode != 0:
        raise OriginMigrationError(failure)


def _probe_release(release: Release, probe: Probe) -> list[dict[str, Any]]:
    evidence = [{"id": item["id"], "ok": bool(probe(item))} for item in release.probes]
    if not all(item["ok"] for item in evidence):
        raise OriginMigrationError("release-probe-failed")
    return evidence


def execute_origin_migration(
    instance_root: Path,
    private_origin: str,
    workbench_origin: str,
    *,
    operation_id: str,
    migrated_at: str,
    docker: Path,
    runner: Runner = _run,
    probe: Probe = _probe,
    public_probe: PublicProbe = probe_public_origins,
    apply: bool = False,
) -> dict[str, Any]:
    """Migrate coordinated public origins and roll back every local mutation on failure."""
    if apply is not True:
        raise OriginMigrationError("origin-migration-requires-apply")
    if not _OPERATION_ID.fullmatch(operation_id):
        raise OriginMigrationError("invalid-origin-migration-operation-id")
    try:
        validate_utc_timestamp(migrated_at, "migrated_at")
    except ValueError as error:
        raise OriginMigrationError("origin-migration-time-must-be-utc-rfc3339") from error
    if not docker.is_absolute() or not docker.is_file() or not os.access(docker, os.X_OK):
        raise OriginMigrationError("docker-path-must-be-absolute")

    initial = plan_origin_migration(instance_root, private_origin, workbench_origin)
    if not initial["allowed"]:
        raise OriginMigrationError(str(initial["reason"]))
    public = public_probe(private_origin, workbench_origin)
    if not (
        isinstance(public, dict)
        and public.get("private", {}).get("ok") is True
        and public.get("workbench", {}).get("ok") is True
    ):
        raise OriginMigrationError("public-origin-preflight-failed")

    with maintenance_lock(instance_root):
        plan = plan_origin_migration(instance_root, private_origin, workbench_origin)
        if not plan["allowed"]:
            raise OriginMigrationError(str(plan["reason"]))
        require_receipt_absent(instance_root, f"origin-migration-{operation_id}.json")
        instance, release, current_user = _current(instance_root)
        private, private_host = _https_origin(private_origin, "private-origin")
        workbench, _workbench_host = _https_origin(workbench_origin, "workbench-origin")
        target_user = {
            **current_user,
            "OC_APP_ALLOWED_HOSTS": private_host,
            "OC_OMNIGENT_PUBLIC_ORIGIN": workbench,
            "OC_PRIVATE_PUBLIC_ORIGIN": private,
        }
        current_runtime = _runtime_environment(instance_root, instance, release, current_user)
        target_runtime = _runtime_environment(instance_root, instance, release, target_user)
        config_path = instance_root / "config" / "instance.json"
        runtime_path = instance_root / "config" / "runtime.env"
        prefix = command_prefix(docker, instance_root, release)
        placement = build_plan(instance["target"], instance_root)
        changed = False
        rollback_started = False
        try:
            write_private_config(config_path, target_user, replace=True, apply=True)
            write_environment(runtime_path, target_runtime, replace=True, apply=True)
            changed = True
            rendered = _invoke(
                runner,
                (*prefix, "config", "--format", "json"),
                release.root,
                "compose-config-execution-failed",
            )
            try:
                compose_model = json.loads(rendered.stdout)
            except json.JSONDecodeError as error:
                raise OriginMigrationError("compose-config-output-invalid") from error
            compose_evidence = validate_compose_model(compose_model, release, placement)
            _compose(
                runner,
                (*prefix, "up", "--detach", "--wait", "--wait-timeout", "180"),
                release.root,
                "origin-migration-compose-up-failed",
            )
            probes = _probe_release(release, probe)
        except (
            ConfigError,
            InstallError,
            OriginMigrationError,
            OSError,
            subprocess.SubprocessError,
        ) as failure:
            if changed:
                try:
                    write_private_config(config_path, current_user, replace=True, apply=True)
                    write_environment(runtime_path, current_runtime, replace=True, apply=True)
                    rollback = runner(
                        (*prefix, "up", "--detach", "--wait", "--wait-timeout", "180"),
                        release.root,
                    )
                    rollback_started = rollback.returncode == 0
                    if rollback_started:
                        _probe_release(release, probe)
                except (ConfigError, InstallError, OriginMigrationError, OSError, subprocess.SubprocessError):
                    rollback_started = False
            receipt = {
                "schema": ORIGIN_MIGRATION_RECEIPT_SCHEMA,
                "ok": False,
                "operation_id": operation_id,
                "migrated_at": migrated_at,
                "instance_id": instance["instance_id"],
                "release_id": release.release_id,
                "from": plan["from"],
                "to": plan["to"],
                "result": "rolled-back" if rollback_started else "rollback-failed",
                "failure": str(failure),
                "public_preflight": public,
            }
            write_receipt(instance_root, f"origin-migration-{operation_id}.json", receipt, apply=True)
            raise OriginMigrationError(str(failure), receipt) from failure

        receipt = {
            "schema": ORIGIN_MIGRATION_RECEIPT_SCHEMA,
            "ok": True,
            "operation_id": operation_id,
            "migrated_at": migrated_at,
            "instance_id": instance["instance_id"],
            "release_id": release.release_id,
            "compose_project": COMPOSE_PROJECT,
            "from": plan["from"],
            "to": plan["to"],
            "changed": plan["changed"],
            "public_preflight": public,
            "compose": compose_evidence,
            "probes": probes,
            "result": "migrated",
            "rollback_required": False,
        }
        write_receipt(instance_root, f"origin-migration-{operation_id}.json", receipt, apply=True)
        return receipt
