"""Safely acquire a signed release from a bounded local archive."""

from __future__ import annotations

import ipaddress
import os
import shutil
import stat
import tarfile
import tempfile
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.parse import urlsplit

from deployment.release import Release, load_release
from deployment.signature import Runner, verify_release_signature

_MAX_ARCHIVE_BYTES = 32 * 1024 * 1024
_MAX_MEMBER_BYTES = 16 * 1024 * 1024
_MAX_TOTAL_BYTES = 32 * 1024 * 1024
_MAX_MEMBERS = 32
_DEDICATED_RELEASE_HOST = "releases.contextoctopus.com"
_FALLBACK_RELEASE_HOST = "oc.enjoyapier.cloud"
_FALLBACK_RELEASE_PREFIX = "/releases/personal/"
ACQUISITION_PLAN_SCHEMA = "contextoctopus.release-acquisition-plan/1"
ACQUISITION_RESULT_SCHEMA = "contextoctopus.release-acquisition-result/1"

Opener = Callable[..., Any]


class AcquisitionError(RuntimeError):
    """Release material was unsafe, invalid or not trusted."""


def plan_release_acquisition(
    destination: Path,
    *,
    url: str | None = None,
    archive: Path | None = None,
    cosign: Path | None = None,
) -> dict[str, Any]:
    """Validate one download/offline input without fetching or extracting it."""
    blockers: list[str] = []
    if (url is None) == (archive is None):
        blockers.append("choose-exactly-one-release-source")
    source_kind = "https" if url is not None else "offline-archive"
    if url is not None:
        try:
            _release_url(url)
        except AcquisitionError as error:
            blockers.append(str(error))
    if archive is not None:
        try:
            _archive(archive)
        except AcquisitionError as error:
            blockers.append(str(error))
    if not destination.is_absolute() or destination == Path("/"):
        blockers.append("release-destination-must-be-absolute-and-non-root")
    elif destination.exists() or destination.is_symlink():
        blockers.append("release-destination-must-be-absent")
    else:
        try:
            _private_parent(destination.parent)
        except AcquisitionError as error:
            blockers.append(str(error))
    if (
        cosign is None
        or not cosign.is_absolute()
        or not cosign.is_file()
        or not os.access(cosign, os.X_OK)
    ):
        blockers.append("trusted-verifier-unavailable")
    blockers = list(dict.fromkeys(blockers))
    return {
        "schema": ACQUISITION_PLAN_SCHEMA,
        "action": "acquire-release",
        "source": source_kind,
        "destination": str(destination),
        "allowed": not blockers,
        "blockers": blockers,
        "network_access": url is not None,
        "credentials_allowed_in_url": False,
        "destination_must_be_absent": True,
        "trust_gate": "fixed-sigstore-workflow-identity",
        "steps": [
            "download-bounded-archive" if url is not None else "open-local-bounded-archive",
            "extract-to-private-staging",
            "reject-links-devices-traversal-duplicates-and-extra-files",
            "validate-manifest-and-artifact-digests",
            "verify-fixed-sigstore-identity",
            "atomically-commit-absent-destination",
        ],
    }


def _release_url(value: str) -> str:
    try:
        parsed = urlsplit(value)
        port = parsed.port
    except ValueError as error:
        raise AcquisitionError("release URL is invalid") from error
    hostname = (parsed.hostname or "").lower()
    trusted_location = hostname == _DEDICATED_RELEASE_HOST or (
        hostname == _FALLBACK_RELEASE_HOST
        and parsed.path.startswith(_FALLBACK_RELEASE_PREFIX)
    )
    private_hostname = (
        hostname == "localhost"
        or hostname.endswith((".localhost", ".local"))
    )
    try:
        private_hostname = private_hostname or not ipaddress.ip_address(hostname).is_global
    except ValueError:
        pass
    if (
        parsed.scheme != "https"
        or not hostname
        or not trusted_location
        or private_hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
        or not parsed.path
        or any(character in value for character in ("\n", "\r"))
        or (port is not None and not 1 <= port <= 65535)
    ):
        raise AcquisitionError(
            "release URL must use trusted credential-free public HTTPS without query",
        )
    return value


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


def acquire_release_url(
    url: str,
    destination: Path,
    *,
    cosign: Path,
    signature_runner: Runner,
    opener: Opener = urllib.request.urlopen,
    apply: bool = False,
) -> tuple[Release, dict[str, Any]]:
    """Download a bounded public HTTPS archive, then use the local trust gate."""
    if apply is not True:
        raise AcquisitionError("release acquisition requires apply")
    source = _release_url(url)
    if not destination.is_absolute() or destination == Path("/"):
        raise AcquisitionError("release destination must be absolute and non-root")
    _private_parent(destination.parent)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=".contextoctopus-download-",
        suffix=".tar",
        dir=destination.parent,
    )
    temporary = Path(temporary_name)
    try:
        os.fchmod(descriptor, 0o600)
        request = urllib.request.Request(
            source,
            headers={"User-Agent": "ContextOctopus-Installer/1"},
            method="GET",
        )
        try:
            response = opener(request, timeout=60)
        except (OSError, urllib.error.URLError) as error:
            raise AcquisitionError("release download failed") from error
        try:
            _release_url(response.geturl())
            length_value = response.headers.get("Content-Length")
            content_length = None
            if length_value is not None:
                try:
                    content_length = int(length_value)
                except (TypeError, ValueError) as error:
                    raise AcquisitionError("release download length is invalid") from error
                if content_length < 0 or content_length > _MAX_ARCHIVE_BYTES:
                    raise AcquisitionError("release download is too large")
            total = 0
            with os.fdopen(descriptor, "wb", closefd=False) as output:
                while True:
                    block = response.read(1024 * 1024)
                    if not block:
                        break
                    total += len(block)
                    if total > _MAX_ARCHIVE_BYTES:
                        raise AcquisitionError("release download exceeds the limit")
                    output.write(block)
                output.flush()
                os.fsync(output.fileno())
            if not total:
                raise AcquisitionError("release download is empty")
            if content_length is not None and total != content_length:
                raise AcquisitionError("release download length does not match the response")
        finally:
            response.close()
        os.close(descriptor)
        descriptor = -1
        return acquire_release_archive(
            temporary,
            destination,
            cosign=cosign,
            signature_runner=signature_runner,
            apply=True,
        )
    finally:
        if descriptor >= 0:
            os.close(descriptor)
        try:
            temporary.unlink()
        except FileNotFoundError:
            pass
