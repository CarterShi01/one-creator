"""Redacted, user-exportable diagnostics for one private instance."""

from __future__ import annotations

import json
import os
import shutil
import stat
from pathlib import Path
from typing import Any

from deployment.instance import InstanceError, inspect_instance
from deployment.status import Probe, Runner, instance_status

DIAGNOSTICS_SCHEMA = "contextoctopus.diagnostics/1"
_MAX_RECEIPT_BYTES = 1024 * 1024
_RECEIPT_SCHEMAS = {
    "contextoctopus.install-receipt/1": "install",
    "contextoctopus.update-receipt/1": "update",
    "contextoctopus.backup-evidence/1": "backup",
    "contextoctopus.restore-receipt/1": "restore",
}


def _receipt_summaries(root: Path) -> tuple[list[dict[str, Any]], list[str]]:
    directory = root / "state" / "receipts"
    if not directory.exists():
        return [], []
    try:
        info = directory.lstat()
    except OSError:
        return [], ["receipt-directory-unreadable"]
    if not (
        stat.S_ISDIR(info.st_mode)
        and info.st_uid == os.geteuid()
        and stat.S_IMODE(info.st_mode) == 0o700
    ):
        return [], ["receipt-directory-unsafe"]
    summaries = []
    warnings = []
    try:
        paths = sorted(directory.iterdir(), key=lambda path: path.name)[-100:]
    except OSError:
        return [], ["receipt-directory-unreadable"]
    for path in paths:
        try:
            file_info = path.lstat()
            if not (
                stat.S_ISREG(file_info.st_mode)
                and file_info.st_uid == os.geteuid()
                and file_info.st_nlink == 1
                and stat.S_IMODE(file_info.st_mode) == 0o600
                and file_info.st_size <= _MAX_RECEIPT_BYTES
            ):
                raise ValueError
            document = json.loads(path.read_bytes())
            if not isinstance(document, dict):
                raise TypeError
            schema = document.get("schema")
            if not isinstance(schema, str):
                continue
            action = _RECEIPT_SCHEMAS.get(schema)
            if action is None:
                continue
        except (OSError, UnicodeDecodeError, json.JSONDecodeError, TypeError, ValueError):
            warnings.append("receipt-unreadable-or-unsafe")
            continue
        summary = {
            "schema": schema,
            "action": action,
            "ok": document.get("ok") is True,
        }
        allowed = {
            "operation_id", "installed_at", "updated_at", "verified_at",
            "restored_at",
            "release_id", "from_release_id", "to_release_id", "result",
            "restore_required", "capture_run_id",
        }
        for name in allowed:
            value = document.get(name)
            if isinstance(value, (str, bool)):
                summary[name] = value
        summaries.append(summary)
    return summaries, sorted(set(warnings))


def diagnostics_report(
    root: Path,
    *,
    docker: Path | None = None,
    runner: Runner | None = None,
    probe: Probe | None = None,
) -> dict[str, Any]:
    """Produce bounded evidence; never include log, config or receipt bodies."""
    try:
        instance = inspect_instance(root)
    except InstanceError:
        return {
            "schema": DIAGNOSTICS_SCHEMA,
            "installed": False,
            "ready": False,
            "reason": "instance-not-installed-or-invalid",
            "contains_logs": False,
            "contains_config_values": False,
        }
    status_kwargs: dict[str, Any] = {"docker": docker}
    if runner is not None:
        status_kwargs["runner"] = runner
    if probe is not None:
        status_kwargs["probe"] = probe
    runtime = instance_status(root, **status_kwargs)
    usage = shutil.disk_usage(root)
    free_gib = usage.free // (1024 ** 3)
    receipts, receipt_warnings = _receipt_summaries(root)
    environment = root / "config" / "runtime.env"
    try:
        environment_info = environment.lstat()
        environment_state = "present-private" if (
            stat.S_ISREG(environment_info.st_mode)
            and environment_info.st_uid == os.geteuid()
            and environment_info.st_nlink == 1
            and stat.S_IMODE(environment_info.st_mode) == 0o600
        ) else "unsafe"
    except OSError:
        environment_state = "missing"
    return {
        "schema": DIAGNOSTICS_SCHEMA,
        "installed": True,
        "ready": runtime["ready"],
        "instance": {
            "instance_id": instance["instance_id"],
            "target": instance["target"],
            "layout_version": instance["layout_version"],
            "current_release_id": instance["current_release_id"],
            "previous_release_id": instance["previous_release_id"],
        },
        "runtime": runtime,
        "storage": {
            "free_gib": free_gib,
            "headroom": "pass" if free_gib >= 20 else ("warn" if free_gib >= 5 else "fail"),
        },
        "configuration": {"runtime_environment": environment_state},
        "receipts": receipts,
        "warnings": receipt_warnings,
        "contains_logs": False,
        "contains_config_values": False,
        "safe_to_share_after_user_review": True,
    }
