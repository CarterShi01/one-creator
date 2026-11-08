"""Networkless byte-copy helper embedded in the pinned OC App image."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import stat
import sys
import tarfile
from io import BytesIO
from pathlib import Path, PurePosixPath
from typing import Any

SNAPSHOT_SCHEMA = "contextoctopus.personal-snapshot/1"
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
_MAX_FILES = 2_000_000
_MAX_TOTAL_BYTES = 512 * 1024**3
_MAX_MANIFEST_BYTES = 64 * 1024**2
_ARCHIVE_ROOTS = ("data", "config")
_ARCHIVE_FILES = ("state/instance.json",)


class SnapshotHelperError(RuntimeError):
    pass


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _safe_relative(value: str) -> PurePosixPath:
    path = PurePosixPath(value)
    if path.is_absolute() or not path.parts or any(part in {"", ".", ".."} for part in path.parts):
        raise SnapshotHelperError("snapshot-member-path-invalid")
    return path


def _inventory(root: Path) -> tuple[list[dict[str, Any]], int]:
    rows: list[dict[str, Any]] = []
    total = 0
    candidates: list[Path] = []
    for name in _ARCHIVE_ROOTS:
        selected = root / name
        if not selected.is_dir() or selected.is_symlink():
            raise SnapshotHelperError("snapshot-source-root-invalid")
        candidates.append(selected)
        candidates.extend(sorted(selected.rglob("*")))
    for name in _ARCHIVE_FILES:
        candidates.append(root / name)
    for path in candidates:
        relative = path.relative_to(root).as_posix()
        info = path.lstat()
        if stat.S_ISLNK(info.st_mode) or not (stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode)):
            raise SnapshotHelperError("snapshot-source-type-invalid")
        row: dict[str, Any] = {
            "path": relative,
            "type": "directory" if stat.S_ISDIR(info.st_mode) else "file",
            "mode": stat.S_IMODE(info.st_mode),
            "uid": info.st_uid,
            "gid": info.st_gid,
            "size": info.st_size if stat.S_ISREG(info.st_mode) else 0,
        }
        if stat.S_ISREG(info.st_mode):
            row["sha256"] = _sha256(path)
            total += info.st_size
        rows.append(row)
        if len(rows) > _MAX_FILES or total > _MAX_TOTAL_BYTES:
            raise SnapshotHelperError("snapshot-source-limit-exceeded")
    return rows, total


def archive(args: argparse.Namespace) -> dict[str, Any]:
    root = Path(args.root)
    target = Path(args.archive)
    rows, total = _inventory(root)
    document = {
        "schema": SNAPSHOT_SCHEMA,
        "instance_id": args.instance_id,
        "release_id": args.release_id,
        "operation_id": args.operation_id,
        "created_at": args.created_at,
        "coverage": list(SNAPSHOT_COVERAGE),
        "files": rows,
    }
    manifest = (json.dumps(document, sort_keys=True, separators=(",", ":")) + "\n").encode()
    if len(manifest) > _MAX_MANIFEST_BYTES:
        raise SnapshotHelperError("snapshot-manifest-limit-exceeded")
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    temporary = target.parent / ("." + target.name + ".partial")
    if target.exists() or target.is_symlink() or temporary.exists() or temporary.is_symlink():
        raise SnapshotHelperError("snapshot-archive-conflict")
    try:
        with tarfile.open(temporary, "w:gz", format=tarfile.PAX_FORMAT) as output:
            header = tarfile.TarInfo("snapshot.json")
            header.size = len(manifest)
            header.mode = 0o600
            header.uid = args.owner_uid
            header.gid = args.owner_gid
            header.mtime = 0
            output.addfile(header, BytesIO(manifest))
            for row in rows:
                path = root / row["path"]
                info = tarfile.TarInfo(row["path"] + ("/" if row["type"] == "directory" else ""))
                info.mode = row["mode"]
                info.uid = row["uid"]
                info.gid = row["gid"]
                info.mtime = 0
                if row["type"] == "directory":
                    info.type = tarfile.DIRTYPE
                    output.addfile(info)
                else:
                    info.size = row["size"]
                    with path.open("rb") as stream:
                        output.addfile(info, stream)
                    if _sha256(path) != row["sha256"]:
                        raise SnapshotHelperError("snapshot-source-changed")
        os.chmod(temporary, 0o600)
        os.chown(temporary, args.owner_uid, args.owner_gid)
        os.replace(temporary, target)
    finally:
        if temporary.exists():
            temporary.unlink()
    return {
        "schema": SNAPSHOT_SCHEMA,
        "ok": True,
        "instance_id": args.instance_id,
        "release_id": args.release_id,
        "operation_id": args.operation_id,
        "archive_sha256": _sha256(target),
        "archive_bytes": target.stat().st_size,
        "file_count": sum(row["type"] == "file" for row in rows),
        "payload_bytes": total,
        "coverage": list(SNAPSHOT_COVERAGE),
    }


def _read_archive(target: Path, expected_sha256: str) -> tuple[dict[str, Any], list[tarfile.TarInfo]]:
    if _sha256(target) != expected_sha256:
        raise SnapshotHelperError("snapshot-archive-digest-mismatch")
    with tarfile.open(target, "r:gz") as source:
        members = source.getmembers()
        if not members or members[0].name != "snapshot.json" or len(members) > _MAX_FILES + 1:
            raise SnapshotHelperError("snapshot-member-set-invalid")
        if sum(member.size for member in members if member.isfile()) > _MAX_TOTAL_BYTES + _MAX_MANIFEST_BYTES:
            raise SnapshotHelperError("snapshot-member-limit-exceeded")
        stream = source.extractfile(members[0])
        if stream is None:
            raise SnapshotHelperError("snapshot-manifest-unreadable")
        raw = stream.read(_MAX_MANIFEST_BYTES + 1)
    if len(raw) > _MAX_MANIFEST_BYTES:
        raise SnapshotHelperError("snapshot-manifest-limit-exceeded")
    try:
        document = json.loads(raw)
    except (UnicodeError, json.JSONDecodeError) as error:
        raise SnapshotHelperError("snapshot-manifest-invalid") from error
    if not isinstance(document, dict) or document.get("schema") != SNAPSHOT_SCHEMA:
        raise SnapshotHelperError("snapshot-manifest-invalid")
    return document, members[1:]


def restore(args: argparse.Namespace) -> dict[str, Any]:
    root = Path(args.root)
    target = Path(args.archive)
    document, members = _read_archive(target, args.expected_sha256)
    if document.get("instance_id") != args.instance_id or document.get("release_id") != args.release_id:
        raise SnapshotHelperError("snapshot-identity-mismatch")
    source_operation = document.get("operation_id")
    if not isinstance(source_operation, str) or not _OPERATION_ID.fullmatch(source_operation):
        raise SnapshotHelperError("snapshot-manifest-invalid")
    rows = document.get("files")
    if not isinstance(rows, list) or len(rows) != len(members):
        raise SnapshotHelperError("snapshot-member-set-invalid")
    expected = {row.get("path"): row for row in rows if isinstance(row, dict)}
    if len(expected) != len(rows):
        raise SnapshotHelperError("snapshot-manifest-invalid")
    operation = root / "backups" / "restores" / args.operation_id
    if operation.exists() or operation.is_symlink():
        raise SnapshotHelperError("snapshot-restore-target-conflict")
    candidate = operation / "candidate"
    candidate.mkdir(mode=0o700, parents=True)
    try:
        with tarfile.open(target, "r:gz") as source:
            for member in source.getmembers()[1:]:
                relative = _safe_relative(member.name.rstrip("/"))
                row = expected.get(relative.as_posix())
                if row is None:
                    raise SnapshotHelperError("snapshot-member-set-invalid")
                if relative.parts[0] != "data":
                    continue
                if member.issym() or member.islnk() or member.isdev():
                    raise SnapshotHelperError("snapshot-member-type-invalid")
                output_path = candidate.joinpath(*relative.parts)
                if row.get("type") == "directory" and member.isdir():
                    output_path.mkdir(mode=0o700, parents=True, exist_ok=True)
                elif row.get("type") == "file" and member.isfile():
                    output_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                    stream = source.extractfile(member)
                    if stream is None:
                        raise SnapshotHelperError("snapshot-member-unreadable")
                    with output_path.open("xb") as output:
                        shutil.copyfileobj(stream, output, 1024 * 1024)
                    if output_path.stat().st_size != row.get("size") or _sha256(output_path) != row.get("sha256"):
                        raise SnapshotHelperError("snapshot-member-digest-mismatch")
                else:
                    raise SnapshotHelperError("snapshot-member-type-invalid")
                os.chmod(output_path, int(row["mode"]), follow_symlinks=False)
                os.chown(output_path, int(row["uid"]), int(row["gid"]), follow_symlinks=False)
        restored_data = candidate / "data"
        live_data = root / "data"
        previous = operation / "previous-data"
        if not restored_data.is_dir() or not live_data.is_dir() or previous.exists():
            raise SnapshotHelperError("snapshot-restored-data-invalid")
        os.replace(live_data, previous)
        os.replace(restored_data, live_data)
    except Exception:
        if operation.exists() and not (operation / "previous-data").exists():
            shutil.rmtree(operation, ignore_errors=True)
        raise
    return {
        "schema": RESTORE_RECEIPT_SCHEMA,
        "ok": True,
        "operation_id": args.operation_id,
        "source_operation_id": source_operation,
        "cutover": True,
    }


def rollback(args: argparse.Namespace) -> dict[str, Any]:
    root = Path(args.root)
    operation = root / "backups" / "restores" / args.operation_id
    previous = operation / "previous-data"
    live = root / "data"
    failed = operation / "failed-data"
    if not previous.is_dir() or not live.is_dir() or failed.exists():
        raise SnapshotHelperError("snapshot-rollback-state-invalid")
    os.replace(live, failed)
    os.replace(previous, live)
    return {
        "schema": RESTORE_RECEIPT_SCHEMA,
        "ok": True,
        "operation_id": args.operation_id,
        "cutover": False,
        "rolled_back": True,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("_archive", "_restore", "_rollback"))
    parser.add_argument("--root", required=True)
    parser.add_argument("--archive")
    parser.add_argument("--instance-id")
    parser.add_argument("--release-id")
    parser.add_argument("--operation-id", required=True)
    parser.add_argument("--created-at")
    parser.add_argument("--expected-sha256")
    parser.add_argument("--owner-uid", type=int)
    parser.add_argument("--owner-gid", type=int)
    args = parser.parse_args(argv)
    try:
        if args.action == "_archive":
            document = archive(args)
        elif args.action == "_restore":
            document = restore(args)
        else:
            document = rollback(args)
    except (OSError, SnapshotHelperError, tarfile.TarError, ValueError):
        document = {"schema": RESTORE_RECEIPT_SCHEMA, "ok": False, "reason": "snapshot-helper-failed"}
        print(json.dumps(document, sort_keys=True))
        return 2
    print(json.dumps(document, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
