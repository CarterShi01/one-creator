"""Whole-instance, source-stopped snapshots for the Personal product profile.

The public lifecycle client orchestrates the maintenance window.  The pinned
OC App image performs the byte copy as root in a networkless helper container,
so PostgreSQL's uid-owned files can be read and restored without granting the
installer container host privileges.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import subprocess
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from deployment.config import is_full_personal_release, personal_snapshot_consistency
from deployment.docker_environment import local_docker_environment
from deployment.instance import (
    inspect_instance,
    maintenance_lock,
    require_receipt_absent,
    write_receipt,
)
from deployment.personal_maintenance import personal_writer_maintenance
from deployment.release import Release, load_installed_release
from deployment.timestamps import validate_utc_timestamp

SNAPSHOT_SCHEMA = "contextoctopus.personal-snapshot/1"
SNAPSHOT_RECEIPT_SCHEMA = "contextoctopus.personal-snapshot-receipt/1"
RESTORE_RECEIPT_SCHEMA = "contextoctopus.personal-snapshot-restore/1"
SNAPSHOT_COVERAGE = (
    "oc-app-data",
    "kanboard-data",
    "omnigent-artifacts",
    "omnigent-postgres",
    "prefect-server-data",
    "prefect-postgres",
    "prefect-worker-data",
    "private-instance-config",
    "instance-identity",
)
_OPERATION_ID = re.compile(r"[0-9a-f]{32}")
_DIGEST = re.compile(r"[0-9a-f]{64}")
_MAX_HELPER_OUTPUT = 64 * 1024

Runner = Callable[[Sequence[str], Path], subprocess.CompletedProcess[str]]


class PersonalSnapshotError(RuntimeError):
    """The complete Personal snapshot could not be proven safe and usable."""


def _run(command: Sequence[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        list(command),
        cwd=cwd,
        check=False,
        capture_output=True,
        text=True,
        timeout=3600,
        env=local_docker_environment(),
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
        raise PersonalSnapshotError(failure) from error
    if (
        result.returncode != 0
        or len(result.stdout.encode(errors="replace")) > _MAX_HELPER_OUTPUT
        or len(result.stderr.encode(errors="replace")) > _MAX_HELPER_OUTPUT
    ):
        raise PersonalSnapshotError(failure)
    return result


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _current(instance_root: Path) -> tuple[dict[str, Any], Release]:
    instance = inspect_instance(instance_root)
    release_id = instance.get("current_release_id")
    if not isinstance(release_id, str):
        raise PersonalSnapshotError("current-release-unavailable")
    release = load_installed_release(instance_root / "releases" / release_id)
    if not is_full_personal_release(release):
        raise PersonalSnapshotError("whole-instance-snapshot-requires-personal-release")
    return instance, release


def _oc_app_image(release: Release) -> str:
    rows = [row["reference"] for row in release.images if row.get("name") == "oc-app"]
    if len(rows) != 1:
        raise PersonalSnapshotError("snapshot-helper-image-unavailable")
    return rows[0]


def _helper_command(
    docker: Path,
    instance_root: Path,
    release: Release,
    arguments: Sequence[str],
) -> tuple[str, ...]:
    return (
        str(docker), "run", "--rm", "--network", "none", "--read-only",
        "--cap-drop", "ALL",
        "--cap-add", "DAC_READ_SEARCH", "--cap-add", "DAC_OVERRIDE",
        "--cap-add", "CHOWN", "--cap-add", "FOWNER",
        "--security-opt", "no-new-privileges",
        "--user", "0:0", "--entrypoint", "python",
        "--mount", f"type=bind,src={instance_root},dst=/instance",
        _oc_app_image(release), "-B", "-m", "deployment.personal_snapshot_helper",
        *arguments,
    )


def _helper_receipt(result: subprocess.CompletedProcess[str], schema: str) -> dict[str, Any]:
    try:
        document = json.loads(result.stdout)
    except (UnicodeError, json.JSONDecodeError) as error:
        raise PersonalSnapshotError("snapshot-helper-receipt-invalid") from error
    if not isinstance(document, dict) or document.get("schema") != schema or document.get("ok") is not True:
        raise PersonalSnapshotError("snapshot-helper-receipt-invalid")
    return document


def create_personal_snapshot(
    instance_root: Path,
    *,
    operation_id: str,
    created_at: str,
    docker: Path,
    runner: Runner = _run,
    apply: bool = False,
) -> dict[str, Any]:
    """Stop the full Personal stack, capture every persistent root, verify, and resume."""
    if apply is not True:
        raise PersonalSnapshotError("snapshot-requires-apply")
    if not _OPERATION_ID.fullmatch(operation_id):
        raise PersonalSnapshotError("snapshot-operation-invalid")
    try:
        validate_utc_timestamp(created_at, "created_at")
    except ValueError as error:
        raise PersonalSnapshotError("snapshot-time-invalid") from error
    if not docker.is_absolute() or not docker.is_file() or not os.access(docker, os.X_OK):
        raise PersonalSnapshotError("docker-unavailable")

    with maintenance_lock(instance_root):
        instance, release = _current(instance_root)
        receipt_name = f"snapshot-{operation_id}.json"
        require_receipt_absent(instance_root, receipt_name)
        archive = instance_root / "backups" / "snapshots" / f"{operation_id}.tar.gz"
        archive.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if archive.exists() or archive.is_symlink():
            raise PersonalSnapshotError("snapshot-archive-must-be-absent")
        entered = False
        primary: Exception | None = None
        helper: dict[str, Any] | None = None
        try:
            # enter() can stop every writer and then fail a post-stop check.
            # From this point onward recovery must always resume the stack.
            entered = True
            personal_writer_maintenance(
                "enter", instance, release, operation_id,
                instance_root=instance_root, docker=docker, runner=runner,
            )
            result = _invoke(
                runner,
                _helper_command(docker, instance_root, release, (
                    "_archive", "--root", "/instance",
                    "--archive", f"/instance/backups/snapshots/{operation_id}.tar.gz",
                    "--instance-id", instance["instance_id"],
                    "--release-id", release.release_id,
                    "--operation-id", operation_id,
                    "--created-at", created_at,
                    "--owner-uid", str(os.geteuid()),
                    "--owner-gid", str(os.getegid()),
                )),
                release.root,
                "snapshot-helper-failed",
            )
            helper = _helper_receipt(result, SNAPSHOT_SCHEMA)
            if (
                helper.get("instance_id") != instance["instance_id"]
                or helper.get("release_id") != release.release_id
                or helper.get("operation_id") != operation_id
                or helper.get("coverage") != list(SNAPSHOT_COVERAGE)
            ):
                raise PersonalSnapshotError("snapshot-helper-receipt-invalid")
        except Exception as error:  # resume is mandatory after every entered window
            primary = error
        finally:
            if entered:
                try:
                    personal_writer_maintenance(
                        "exit", instance, release, operation_id,
                        instance_root=instance_root, docker=docker, runner=runner,
                    )
                except Exception as error:
                    raise PersonalSnapshotError("writers-resume-failed") from error
        if primary is not None:
            if isinstance(primary, PersonalSnapshotError):
                raise primary
            raise PersonalSnapshotError("snapshot-failed") from primary
        if helper is None or not archive.is_file():
            raise PersonalSnapshotError("snapshot-archive-unavailable")
        actual_digest = _sha256(archive)
        actual_size = archive.stat().st_size
        if helper.get("archive_sha256") != actual_digest or helper.get("archive_bytes") != actual_size:
            raise PersonalSnapshotError("snapshot-archive-verification-failed")
        receipt = {
            "schema": SNAPSHOT_RECEIPT_SCHEMA,
            "ok": True,
            "instance_id": instance["instance_id"],
            "release_id": release.release_id,
            "manifest_sha256": release.manifest_sha256,
            "operation_id": operation_id,
            "created_at": created_at,
            "archive": str(archive),
            "archive_sha256": actual_digest,
            "archive_bytes": actual_size,
            "file_count": helper["file_count"],
            "payload_bytes": helper["payload_bytes"],
            "coverage": list(SNAPSHOT_COVERAGE),
            "consistency": personal_snapshot_consistency(release),
            "verified": True,
            "services_resumed": True,
        }
        write_receipt(instance_root, receipt_name, receipt, apply=True)
        return receipt
def load_snapshot_receipt(path: Path, instance_root: Path) -> dict[str, Any]:
    """Validate a local snapshot receipt and its immutable archive bytes."""
    try:
        info = path.lstat()
        document = json.loads(path.read_bytes())
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise PersonalSnapshotError("snapshot-receipt-unreadable") from error
    required = {
        "schema", "ok", "instance_id", "release_id", "manifest_sha256",
        "operation_id", "created_at", "archive", "archive_sha256",
        "archive_bytes", "file_count", "payload_bytes", "coverage",
        "consistency", "verified", "services_resumed",
    }
    if not (
        stat.S_ISREG(info.st_mode)
        and info.st_uid == os.geteuid()
        and info.st_nlink == 1
        and stat.S_IMODE(info.st_mode) == 0o600
        and isinstance(document, dict)
        and set(document) == required
        and document.get("schema") == SNAPSHOT_RECEIPT_SCHEMA
        and document.get("ok") is True
        and document.get("verified") is True
        and document.get("services_resumed") is True
        and document.get("coverage") == list(SNAPSHOT_COVERAGE)
        and document.get("consistency") in {
            "all-eight-services-source-stopped",
            "all-nine-services-source-stopped",
        }
        and isinstance(document.get("operation_id"), str)
        and _OPERATION_ID.fullmatch(document["operation_id"])
        and isinstance(document.get("archive_sha256"), str)
        and _DIGEST.fullmatch(document["archive_sha256"])
    ):
        raise PersonalSnapshotError("snapshot-receipt-invalid")
    instance, release = _current(instance_root)
    if (
        document["instance_id"] != instance["instance_id"]
        or document["release_id"] != release.release_id
        or document["manifest_sha256"] != release.manifest_sha256
        or document["consistency"] != personal_snapshot_consistency(release)
    ):
        raise PersonalSnapshotError("snapshot-does-not-match-current-instance")
    archive = Path(document["archive"])
    expected_parent = instance_root / "backups" / "snapshots"
    if not archive.is_absolute() or archive.parent != expected_parent or archive.is_symlink():
        raise PersonalSnapshotError("snapshot-archive-path-invalid")
    try:
        archive_info = archive.lstat()
    except OSError as error:
        raise PersonalSnapshotError("snapshot-archive-unavailable") from error
    if (
        not stat.S_ISREG(archive_info.st_mode)
        or archive_info.st_uid != os.geteuid()
        or archive_info.st_nlink != 1
        or stat.S_IMODE(archive_info.st_mode) != 0o600
        or archive_info.st_size != document["archive_bytes"]
        or _sha256(archive) != document["archive_sha256"]
    ):
        raise PersonalSnapshotError("snapshot-archive-verification-failed")
    return document


def restore_personal_snapshot(
    instance_root: Path,
    evidence: Path,
    *,
    operation_id: str,
    restored_at: str,
    docker: Path,
    runner: Runner = _run,
    apply: bool = False,
) -> dict[str, Any]:
    """Restore data atomically, prove the full stack, and retain rollback bytes."""
    if apply is not True:
        raise PersonalSnapshotError("snapshot-restore-requires-apply")
    if not _OPERATION_ID.fullmatch(operation_id):
        raise PersonalSnapshotError("snapshot-restore-operation-invalid")
    try:
        validate_utc_timestamp(restored_at, "restored_at")
    except ValueError as error:
        raise PersonalSnapshotError("snapshot-restore-time-invalid") from error
    with maintenance_lock(instance_root):
        instance, release = _current(instance_root)
        source = load_snapshot_receipt(evidence, instance_root)
        receipt_name = f"snapshot-restore-{operation_id}.json"
        require_receipt_absent(instance_root, receipt_name)
        entered = False
        cutover = False
        try:
            # Treat the window as entered before the call for the same reason:
            # an observation failure must not strand all services stopped.
            entered = True
            personal_writer_maintenance(
                "enter", instance, release, operation_id,
                instance_root=instance_root, docker=docker, runner=runner,
            )
            result = _invoke(
                runner,
                _helper_command(docker, instance_root, release, (
                    "_restore", "--root", "/instance",
                    "--archive", "/instance/backups/snapshots/" + Path(source["archive"]).name,
                    "--instance-id", instance["instance_id"],
                    "--release-id", release.release_id,
                    "--operation-id", operation_id,
                    "--expected-sha256", source["archive_sha256"],
                )),
                release.root,
                "snapshot-restore-helper-failed",
            )
            helper = _helper_receipt(result, RESTORE_RECEIPT_SCHEMA)
            cutover = helper.get("cutover") is True
            if not cutover or helper.get("source_operation_id") != source["operation_id"]:
                raise PersonalSnapshotError("snapshot-restore-helper-receipt-invalid")
            personal_writer_maintenance(
                "exit", instance, release, operation_id,
                instance_root=instance_root, docker=docker, runner=runner,
            )
            entered = False
        except Exception as error:
            if cutover:
                rollback = _invoke(
                    runner,
                    _helper_command(docker, instance_root, release, (
                        "_rollback", "--root", "/instance", "--operation-id", operation_id,
                    )),
                    release.root,
                    "snapshot-restore-rollback-failed",
                )
                _helper_receipt(rollback, RESTORE_RECEIPT_SCHEMA)
            if entered:
                try:
                    personal_writer_maintenance(
                        "exit", instance, release, operation_id,
                        instance_root=instance_root, docker=docker, runner=runner,
                    )
                except Exception as resume_error:
                    raise PersonalSnapshotError("snapshot-restore-resume-failed") from resume_error
            if isinstance(error, PersonalSnapshotError):
                raise error
            raise PersonalSnapshotError("snapshot-restore-failed") from error
        receipt = {
            "schema": RESTORE_RECEIPT_SCHEMA,
            "ok": True,
            "instance_id": instance["instance_id"],
            "release_id": release.release_id,
            "operation_id": operation_id,
            "source_operation_id": source["operation_id"],
            "restored_at": restored_at,
            "coverage": list(SNAPSHOT_COVERAGE),
            "cutover": True,
            "rollback_retained": True,
            "services_resumed": True,
        }
        write_receipt(instance_root, receipt_name, receipt, apply=True)
        return receipt
