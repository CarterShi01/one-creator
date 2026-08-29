#!/usr/bin/env python3
"""Offline checks for the Omnigent backup trust boundary."""

from __future__ import annotations

import hashlib
import io
import json
import tarfile
import tempfile
from pathlib import Path

from validate_backup import COMMIT, CONTENTS, validate


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_manifest(root: Path, *, commit: str = COMMIT) -> None:
    (root / "SHA256SUMS").write_text(
        f"{digest(root / 'postgres.dump')}  postgres.dump\n"
        f"{digest(root / 'artifacts.tar.gz')}  artifacts.tar.gz\n",
        encoding="ascii",
    )
    (root / "manifest.json").write_text(json.dumps({
        "schema": "oc.omnigent-backup/1",
        "created_at": "2026-08-29T00:00:00Z",
        "upstream_commit": commit,
        "contents": list(CONTENTS),
    }), encoding="utf-8")


def write_tar(root: Path, name: str, *, symlink: bool = False) -> None:
    with tarfile.open(root / "artifacts.tar.gz", mode="w:gz") as archive:
        member = tarfile.TarInfo(name)
        if symlink:
            member.type = tarfile.SYMTYPE
            member.linkname = "/etc/passwd"
            archive.addfile(member)
        else:
            body = b"artifact"
            member.size = len(body)
            archive.addfile(member, io.BytesIO(body))


def rejected(root: Path, phrase: str) -> None:
    try:
        validate(root)
    except ValueError as error:
        assert phrase in str(error), error
    else:
        raise AssertionError("unsafe backup fixture was accepted")


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="oc-omnigent-backup-test-") as temporary:
        root = Path(temporary)
        (root / "postgres.dump").write_bytes(b"PGDMPfixture")

        write_tar(root, "artifacts/object.bin")
        write_manifest(root)
        assert validate(root)["artifact_entries"] == 1

        write_tar(root, "../escape")
        write_manifest(root)
        rejected(root, "unsafe path")

        write_tar(root, "artifacts/link", symlink=True)
        write_manifest(root)
        rejected(root, "links or special files")

        write_tar(root, "artifacts/object.bin")
        write_manifest(root, commit="0" * 40)
        rejected(root, "different Omnigent source lock")

        write_manifest(root)
        (root / "postgres.dump").write_bytes(b"PGDMPtampered")
        rejected(root, "checksum mismatch")

    print("Omnigent backup validator: closed payload, checksum, source lock, safe tar pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
