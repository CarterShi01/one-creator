#!/usr/bin/env python3
"""Validate an Omnigent authority backup before any destructive restore."""

from __future__ import annotations

import hashlib
import json
import re
import stat
import sys
import tarfile
from pathlib import Path, PurePosixPath


COMMIT = "fc89a3ba3c4698a7d742343b443a7b2bdc01120a"
CONTENTS = ("postgres.dump", "artifacts.tar.gz", "SHA256SUMS")
_SUM = re.compile(r"^([0-9a-f]{64})  ([A-Za-z0-9._-]+)$")
_MAX_ARCHIVE_ENTRIES = 1_000_000
_MAX_EXPANDED_BYTES = 1024 * 1024 * 1024 * 1024  # corruption/bomb guard, not retention


def _regular(path: Path) -> None:
    metadata = path.lstat()
    if not stat.S_ISREG(metadata.st_mode):
        raise ValueError(f"backup member must be a regular file: {path.name}")


def _digest(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def validate(directory: Path) -> dict[str, int]:
    root = directory.resolve(strict=True)
    if not root.is_dir():
        raise ValueError("backup source is not a directory")
    for name in ("manifest.json", *CONTENTS):
        _regular(root / name)

    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    if manifest.get("schema") != "oc.omnigent-backup/1":
        raise ValueError("unsupported backup manifest schema")
    if manifest.get("upstream_commit") != COMMIT:
        raise ValueError("backup belongs to a different Omnigent source lock")
    if manifest.get("contents") != list(CONTENTS):
        raise ValueError("backup manifest contents are not the closed set")

    expected: dict[str, str] = {}
    for line in (root / "SHA256SUMS").read_text(encoding="ascii").splitlines():
        match = _SUM.fullmatch(line)
        if match is None or match.group(2) in expected:
            raise ValueError("SHA256SUMS has an invalid or duplicate row")
        expected[match.group(2)] = match.group(1)
    if set(expected) != {"postgres.dump", "artifacts.tar.gz"}:
        raise ValueError("SHA256SUMS does not name the exact authority payload")
    for name, wanted in expected.items():
        if _digest(root / name) != wanted:
            raise ValueError(f"checksum mismatch: {name}")

    with (root / "postgres.dump").open("rb") as stream:
        if stream.read(5) != b"PGDMP":
            raise ValueError("postgres.dump is not a PostgreSQL custom archive")

    entries = 0
    expanded = 0
    with tarfile.open(root / "artifacts.tar.gz", mode="r:gz") as archive:
        while member := archive.next():
            entries += 1
            if entries > _MAX_ARCHIVE_ENTRIES:
                raise ValueError("artifact archive has too many entries")
            path = PurePosixPath(member.name)
            if (path.is_absolute() or not path.parts or path.parts[0] != "artifacts"
                    or any(part in {"", ".", ".."} for part in path.parts)):
                raise ValueError("artifact archive contains an unsafe path")
            if not (member.isdir() or member.isreg()):
                raise ValueError("artifact archive contains links or special files")
            expanded += max(0, member.size)
            if expanded > _MAX_EXPANDED_BYTES:
                raise ValueError("artifact archive expanded size exceeds the safety bound")
    return {"artifact_entries": entries, "artifact_expanded_bytes": expanded}


def main() -> int:
    if len(sys.argv) != 2:
        raise SystemExit("usage: validate_backup.py /absolute/backup-directory")
    try:
        result = validate(Path(sys.argv[1]))
    except (OSError, UnicodeError, ValueError, json.JSONDecodeError, tarfile.TarError) as error:
        raise SystemExit(f"ERROR: invalid Omnigent backup: {error}") from error
    print(
        "Omnigent backup valid: "
        f"artifact_entries={result['artifact_entries']} "
        f"expanded_bytes={result['artifact_expanded_bytes']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
