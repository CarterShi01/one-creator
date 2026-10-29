"""Safely acquire a signed release from a bounded local archive."""

from __future__ import annotations

import os
import shutil
import stat
import tarfile
import tempfile
from pathlib import Path, PurePosixPath
from typing import Any

from deployment.release import Release, load_release
from deployment.signature import Runner, verify_release_signature

_MAX_ARCHIVE_BYTES = 32 * 1024 * 1024
_MAX_MEMBER_BYTES = 16 * 1024 * 1024
_MAX_TOTAL_BYTES = 32 * 1024 * 1024
_MAX_MEMBERS = 32


class AcquisitionError(RuntimeError):
    """Release material was unsafe, invalid or not trusted."""


def _private_parent(path: Path) -> None:
    try:
        info = path.lstat()
    except OSError as error:
        raise AcquisitionError("release destination parent is missing") from error
    if not (
        stat.S_ISDIR(info.st_mode)
        and info.st_uid == os.geteuid()
        and not stat.S_IMODE(info.st_mode) & 0o022
    ):
        raise AcquisitionError("release destination parent is unsafe")


def _archive(path: Path) -> None:
    if not path.is_absolute():
        raise AcquisitionError("release archive path must be absolute")
    try:
        info = path.lstat()
    except OSError as error:
        raise AcquisitionError("release archive is unavailable") from error
    if not (
        stat.S_ISREG(info.st_mode)
        and info.st_nlink == 1
        and info.st_size <= _MAX_ARCHIVE_BYTES
    ):
        raise AcquisitionError("release archive is unsafe or too large")


def _relative(name: str) -> Path:
    value = PurePosixPath(name)
    raw_parts = name.split("/")
    if (
        not name
        or name.startswith("/")
        or "\\" in name
        or any(part in {"", ".", ".."} for part in raw_parts)
    ):
        raise AcquisitionError("release archive member path is unsafe")
    return Path(*value.parts)


def _extract_members(package: tarfile.TarFile, staging: Path) -> set[Path]:
    files: set[Path] = set()
    seen: set[Path] = set()
    total = 0
    try:
        members = package.getmembers()
    except tarfile.TarError as error:
        raise AcquisitionError("release archive index is invalid") from error
    if not members or len(members) > _MAX_MEMBERS:
        raise AcquisitionError("release archive member count is invalid")
    for member in members:
        relative = _relative(member.name.rstrip("/") if member.isdir() else member.name)
        if relative in seen:
            raise AcquisitionError("release archive has duplicate members")
        seen.add(relative)
        if not (member.isdir() or member.isfile()):
            raise AcquisitionError("release archive contains a non-file member")
        if member.size < 0 or member.size > _MAX_MEMBER_BYTES:
            raise AcquisitionError("release archive member is too large")
        total += member.size
        if total > _MAX_TOTAL_BYTES:
            raise AcquisitionError("release archive expands beyond the limit")
        target = staging / relative
        if member.isdir():
            target.mkdir(mode=0o700, parents=True, exist_ok=True)
            os.chmod(target, 0o700, follow_symlinks=False)
            continue
        target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        source = package.extractfile(member)
        if source is None:
            raise AcquisitionError("release archive member cannot be read")
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
        if hasattr(os, "O_NOFOLLOW"):
            flags |= os.O_NOFOLLOW
        try:
            descriptor = os.open(target, flags, 0o400)
            with os.fdopen(descriptor, "wb") as output:
                remaining = member.size
                while remaining:
                    block = source.read(min(1024 * 1024, remaining))
                    if not block:
                        raise AcquisitionError("release archive member is truncated")
                    output.write(block)
                    remaining -= len(block)
                if source.read(1):
                    raise AcquisitionError("release archive member exceeds its declared size")
                output.flush()
                os.fsync(output.fileno())
            os.chmod(target, 0o400, follow_symlinks=False)
        except OSError as error:
            raise AcquisitionError("release archive member cannot be written") from error
        files.add(relative)
    return files


def _extract(archive: Path, staging: Path) -> set[Path]:
    try:
        with tarfile.open(archive, mode="r:*") as package:
            return _extract_members(package, staging)
    except (OSError, tarfile.TarError) as error:
        raise AcquisitionError("release archive is unreadable") from error


def acquire_release_archive(
    archive: Path,
    destination: Path,
    *,
    cosign: Path,
    signature_runner: Runner,
    apply: bool = False,
) -> tuple[Release, dict[str, Any]]:
    """Extract, content-validate and signature-verify before atomic commit."""
    if apply is not True:
        raise AcquisitionError("release acquisition requires apply")
    _archive(archive)
    if not destination.is_absolute() or destination == Path("/"):
        raise AcquisitionError("release destination must be absolute and non-root")
    if destination.exists() or destination.is_symlink():
        raise AcquisitionError("release destination must be absent")
    _private_parent(destination.parent)
    staging = Path(tempfile.mkdtemp(prefix=".contextoctopus-release-", dir=destination.parent))
    os.chmod(staging, 0o700)
    committed = False
    try:
        files = _extract(archive, staging)
        release = load_release(staging)
        expected = {
            Path("release.json"),
            Path("release.sigstore.json"),
            release.compose_path.relative_to(staging),
            release.config_schema_path.relative_to(staging),
        }
        if files != expected:
            raise AcquisitionError("release archive files do not match the manifest")
        signature = verify_release_signature(
            release,
            cosign=cosign,
            runner=signature_runner,
        )
        if signature.get("verified") is not True:
            raise AcquisitionError("release archive signature is not trusted")
        try:
            os.replace(staging, destination)
        except OSError as error:
            raise AcquisitionError("release destination commit failed") from error
        committed = True
        return load_release(destination), signature
    finally:
        if not committed:
            shutil.rmtree(staging, ignore_errors=True)
