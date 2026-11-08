#!/usr/bin/env python3
"""Build and receive immutable ContextOctopus Personal release publications.

The receiver is deliberately standard-library-only so the exact reviewed file
can be installed as an OpenSSH forced command on the static release host.
"""

from __future__ import annotations

import argparse
import fcntl
import gzip
import hashlib
import json
import os
import re
import shutil
import stat
import sys
import tarfile
import tempfile
import urllib.error
import urllib.request
from collections.abc import Callable
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path, PurePosixPath
from typing import Any, BinaryIO
from urllib.parse import urlsplit

PUBLICATION_SCHEMA = "contextoctopus.personal-release-publication/1"
RECEIPT_SCHEMA = "contextoctopus.personal-release-publication-receipt/1"
PUBLIC_VERIFICATION_SCHEMA = "contextoctopus.personal-release-public-verification/1"
DEFAULT_PUBLIC_BASE_URL = "https://oc.enjoyapier.cloud/releases"
DEFAULT_RELEASE_ROOT = Path("/var/www/contextoctopus-releases")

_VERSION = re.compile(
    r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)"
    r"(?:-[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?",
)
_REVISION = re.compile(r"[0-9a-f]{40}")
_SHA256 = re.compile(r"[0-9a-f]{64}")
_TIMESTAMP = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")
_INSTALLER_IMAGE = re.compile(
    r"oc\.enjoyapier\.cloud/contextoctopus/personal/installer@sha256:[0-9a-f]{64}",
)
_RELEASE_IMAGE_PREFIXES = {
    "edge": "oc.enjoyapier.cloud/contextoctopus/personal/edge@",
    "panel": "oc.enjoyapier.cloud/contextoctopus/personal/panel@",
    "oc-app": "oc.enjoyapier.cloud/contextoctopus/personal/oc-app@",
    "kanboard": "oc.enjoyapier.cloud/contextoctopus/mirror/kanboard@",
    "omnigent": "oc.enjoyapier.cloud/contextoctopus/personal/omnigent@",
    "postgres": "oc.enjoyapier.cloud/contextoctopus/mirror/postgres@",
    "work-automation": "oc.enjoyapier.cloud/contextoctopus/personal/work-automation@",
}
_MAX_PACKAGE_BYTES = 64 * 1024 * 1024
_MAX_RELEASE_BYTES = 32 * 1024 * 1024
_MAX_INSTALLER_BYTES = 1024 * 1024
_MAX_METADATA_BYTES = 64 * 1024
_MAX_EXTRACTED_BYTES = _MAX_RELEASE_BYTES + _MAX_INSTALLER_BYTES + 3 * _MAX_METADATA_BYTES
_RELEASE_MEMBERS = frozenset({
    "compose.yaml",
    "config.schema.json",
    "release.json",
    "release.signature.json",
})


class ReleaseHostError(RuntimeError):
    """Publication bytes or release-host state violate the closed contract."""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ReleaseHostError("publication JSON contains a duplicate key")
        result[key] = value
    return result


def _read_json(path: Path, maximum: int) -> dict[str, Any]:
    try:
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > maximum:
            raise ReleaseHostError(f"{path.name} must be one bounded single-link regular file")
        document = json.loads(path.read_bytes(), object_pairs_hook=_pairs)
    except ReleaseHostError:
        raise
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ReleaseHostError(f"{path.name} is unreadable") from error
    if not isinstance(document, dict):
        raise ReleaseHostError(f"{path.name} must contain one JSON object")
    return document


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    try:
        with path.open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(block)
    except OSError as error:
        raise ReleaseHostError(f"cannot hash {path.name}") from error
    return digest.hexdigest()


def _timestamp(value: Any) -> str:
    if not isinstance(value, str) or not _TIMESTAMP.fullmatch(value):
        raise ReleaseHostError("publication created_at must be UTC RFC3339 seconds")
    try:
        parsed = datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
    except ValueError as error:
        raise ReleaseHostError("publication created_at is invalid") from error
    if parsed.strftime("%Y-%m-%dT%H:%M:%SZ") != value:
        raise ReleaseHostError("publication created_at is not canonical")
    return value


def _version(value: Any) -> str:
    if not isinstance(value, str) or len(value) > 80 or not _VERSION.fullmatch(value):
        raise ReleaseHostError("publication version is invalid")
    return value


def _source_revision(value: Any) -> str:
    if not isinstance(value, str) or not _REVISION.fullmatch(value):
        raise ReleaseHostError("publication source revision must be a full Git SHA")
    return value


def _public_base_url(value: str) -> str:
    try:
        parsed = urlsplit(value)
        port = parsed.port
    except ValueError as error:
        raise ReleaseHostError("public base URL is invalid") from error
    hostname = (parsed.hostname or "").lower()
    path = parsed.path.rstrip("/")
    path_parts = path.removeprefix("/").split("/") if path else []
    if (
        parsed.scheme != "https"
        or not hostname
        or hostname in {"localhost", "127.0.0.1", "::1"}
        or hostname.endswith((".localhost", ".local"))
        or parsed.username is not None
        or parsed.password is not None
        or port not in {None, 443}
        or any(
            not part
            or part in {".", ".."}
            or not re.fullmatch(r"[A-Za-z0-9._~-]+", part)
            for part in path_parts
        )
        or parsed.query
        or parsed.fragment
        or any(character in value for character in ("\n", "\r"))
    ):
        raise ReleaseHostError("public base URL must be credential-free public HTTPS")
    return f"https://{hostname}{path}"


def _regular_file(path: Path, maximum: int) -> os.stat_result:
    try:
        info = path.lstat()
    except OSError as error:
        raise ReleaseHostError(f"required artifact is missing: {path.name}") from error
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise ReleaseHostError(f"artifact must be a single-link regular file: {path.name}")
    if info.st_size <= 0 or info.st_size > maximum:
        raise ReleaseHostError(f"artifact has an invalid size: {path.name}")
    return info


def _artifact_names(version: str) -> dict[str, str]:
    return {
        "installer": f"contextoctopus-installer-{version}",
        "release": f"contextoctopus-personal-{version}.tar.gz",
    }


def _checksum(path: Path, artifact: Path) -> str:
    _regular_file(path, _MAX_METADATA_BYTES)
    digest = _sha256(artifact)
    expected = f"{digest}  {artifact.name}\n".encode()
    try:
        actual = path.read_bytes()
    except OSError as error:
        raise ReleaseHostError(f"cannot read {path.name}") from error
    if actual != expected:
        raise ReleaseHostError(
            f"{path.name} must contain one portable SHA-256 line for {artifact.name}",
        )
    return digest


def _inspect_installer(path: Path, version: str) -> None:
    _regular_file(path, _MAX_INSTALLER_BYTES)
    try:
        source = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise ReleaseHostError("installer launcher is unreadable") from error
    version_line = f"readonly CONTEXTOCTOPUS_INSTALLER_VERSION='{version}'"
    image_matches = _INSTALLER_IMAGE.findall(source)
    if not source.startswith("#!/usr/bin/env bash\n") or source.count(version_line) != 1:
        raise ReleaseHostError("installer launcher is not bound to the publication version")
    if len(image_matches) != 1:
        raise ReleaseHostError("installer launcher is not bound to one digest-pinned runtime")


def _inspect_release_archive(path: Path, version: str) -> None:
    _regular_file(path, _MAX_RELEASE_BYTES)
    seen: set[str] = set()
    release_document: dict[str, Any] | None = None
    try:
        with tarfile.open(path, "r:gz") as archive:
            for member in archive:
                if (
                    member.name not in _RELEASE_MEMBERS
                    or member.name in seen
                    or not member.isfile()
                    or member.size < 0
                    or member.size > 16 * 1024 * 1024
                    or member.pax_headers
                ):
                    raise ReleaseHostError("Personal release archive has unsafe or unexpected members")
                seen.add(member.name)
                if member.name == "release.json":
                    stream = archive.extractfile(member)
                    if stream is None:
                        raise ReleaseHostError("Personal release manifest is missing")
                    raw = stream.read(_MAX_METADATA_BYTES + 1)
                    if len(raw) > _MAX_METADATA_BYTES:
                        raise ReleaseHostError("Personal release manifest exceeds its size limit")
                    parsed = json.loads(raw, object_pairs_hook=_pairs)
                    if not isinstance(parsed, dict):
                        raise ReleaseHostError("Personal release manifest must be an object")
                    release_document = parsed
    except ReleaseHostError:
        raise
    except (OSError, tarfile.TarError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ReleaseHostError("Personal release archive is unreadable") from error
    if seen != _RELEASE_MEMBERS or release_document is None:
        raise ReleaseHostError("Personal release archive does not contain the closed artifact set")
    if (
        release_document.get("schema") != "contextoctopus.release/1"
        or release_document.get("product") != "ContextOctopus"
        or release_document.get("profile") != "personal"
        or release_document.get("version") != version
    ):
        raise ReleaseHostError("Personal release manifest does not match the publication")
    rows = release_document.get("images")
    if not isinstance(rows, list) or len(rows) != len(_RELEASE_IMAGE_PREFIXES):
        raise ReleaseHostError("Personal release manifest does not contain the fixed image set")
    names: list[str] = []
    for row in rows:
        if not isinstance(row, dict) or set(row) != {"name", "reference"}:
            raise ReleaseHostError("Personal release image row is invalid")
        name = row.get("name")
        reference = row.get("reference")
        if not isinstance(name, str) or name not in _RELEASE_IMAGE_PREFIXES:
            raise ReleaseHostError("Personal release image name is invalid")
        prefix = _RELEASE_IMAGE_PREFIXES[name]
        digest = reference.removeprefix(prefix) if isinstance(reference, str) else ""
        if (
            not isinstance(reference, str)
            or not reference.startswith(prefix)
            or not re.fullmatch(r"sha256:[0-9a-f]{64}", digest)
        ):
            raise ReleaseHostError("Personal release image is outside official OC custody")
        names.append(name)
    if names != list(_RELEASE_IMAGE_PREFIXES):
        raise ReleaseHostError("Personal release image ordering changed")


def _publication_document(
    candidate_dir: Path,
    *,
    version: str,
    source_revision: str,
    created_at: str,
) -> dict[str, Any]:
    version = _version(version)
    source_revision = _source_revision(source_revision)
    created_at = _timestamp(created_at)
    names = _artifact_names(version)
    installer = candidate_dir / names["installer"]
    release = candidate_dir / names["release"]
    _inspect_installer(installer, version)
    _inspect_release_archive(release, version)
    installer_digest = _checksum(candidate_dir / f"{installer.name}.sha256", installer)
    release_digest = _checksum(candidate_dir / f"{release.name}.sha256", release)
    return {
        "schema": PUBLICATION_SCHEMA,
        "product": "ContextOctopus",
        "profile": "personal",
        "version": version,
        "source_revision": source_revision,
        "created_at": created_at,
        "base_path": f"/personal/{version}",
        "artifacts": {
            "installer": {
                "filename": installer.name,
                "sha256": installer_digest,
                "size": installer.stat().st_size,
                "media_type": "application/x-sh",
            },
            "release": {
                "filename": release.name,
                "sha256": release_digest,
                "size": release.stat().st_size,
                "media_type": "application/gzip",
            },
        },
    }


def _tar_info(name: str, size: int, mode: int) -> tarfile.TarInfo:
    info = tarfile.TarInfo(name)
    info.size = size
    info.mode = mode
    info.uid = 0
    info.gid = 0
    info.uname = ""
    info.gname = ""
    info.mtime = 0
    return info


def build_publication_package(
    candidate_dir: Path,
    destination: Path,
    *,
    version: str,
    source_revision: str,
    created_at: str,
) -> dict[str, Any]:
    """Create one deterministic, closed publication package."""
    if not candidate_dir.is_absolute() or not candidate_dir.is_dir() or candidate_dir.is_symlink():
        raise ReleaseHostError("candidate directory must be one absolute real directory")
    if not destination.is_absolute() or destination == Path("/"):
        raise ReleaseHostError("publication package destination must be absolute and non-root")
    if destination.exists() or destination.is_symlink():
        raise ReleaseHostError("publication package destination must be absent")
    document = _publication_document(
        candidate_dir,
        version=version,
        source_revision=source_revision,
        created_at=created_at,
    )
    names = _artifact_names(version)
    publication = (json.dumps(document, sort_keys=True, separators=(",", ":")) + "\n").encode()
    entries: list[tuple[str, bytes | Path, int]] = [("publication.json", publication, 0o444)]
    for kind in ("installer", "release"):
        artifact = candidate_dir / names[kind]
        entries.extend([
            (artifact.name, artifact, 0o555 if kind == "installer" else 0o444),
            (f"{artifact.name}.sha256", candidate_dir / f"{artifact.name}.sha256", 0o444),
        ])
    temporary = destination.parent / f".{destination.name}.{os.getpid()}.tmp"
    try:
        destination.parent.mkdir(parents=True, exist_ok=True)
        if temporary.exists() or temporary.is_symlink():
            raise ReleaseHostError("publication package staging path already exists")
        descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            with (
                os.fdopen(descriptor, "wb", closefd=False) as raw,
                gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as compressed,
                tarfile.open(fileobj=compressed, mode="w", format=tarfile.GNU_FORMAT) as archive,
            ):
                for name, source, mode in entries:
                    if isinstance(source, bytes):
                        archive.addfile(_tar_info(name, len(source), mode), BytesIO(source))
                    else:
                        with source.open("rb") as stream:
                            archive.addfile(_tar_info(name, source.stat().st_size, mode), stream)
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
        os.replace(temporary, destination)
        os.chmod(destination, 0o600)
    except ReleaseHostError:
        raise
    except OSError as error:
        raise ReleaseHostError("publication package assembly failed") from error
    finally:
        try:
            if temporary.exists():
                temporary.unlink()
        except OSError:
            pass
    return {
        "schema": PUBLICATION_SCHEMA,
        "ok": True,
        "version": version,
        "source_revision": source_revision,
        "package": str(destination),
        "package_sha256": _sha256(destination),
        "installer_sha256": document["artifacts"]["installer"]["sha256"],
        "release_sha256": document["artifacts"]["release"]["sha256"],
    }


def _safe_release_root(root: Path) -> None:
    if not root.is_absolute() or root == Path("/"):
        raise ReleaseHostError("release root must be absolute and non-root")
    try:
        info = root.lstat()
    except OSError as error:
        raise ReleaseHostError("release root is unavailable") from error
    if (
        not stat.S_ISDIR(info.st_mode)
        or root.is_symlink()
        or info.st_uid != os.geteuid()
        or stat.S_IMODE(info.st_mode) & 0o022
    ):
        raise ReleaseHostError("release root must be a real owner-controlled directory")


def _extract_package(package: Path, staging: Path) -> None:
    seen: set[str] = set()
    extracted_bytes = 0
    try:
        staging.mkdir(mode=0o700)
        with tarfile.open(package, "r:gz") as archive:
            for member in archive:
                pure = PurePosixPath(member.name)
                if (
                    len(pure.parts) != 1
                    or pure.name in {"", ".", ".."}
                    or "\\" in member.name
                    or member.name in seen
                    or not member.isfile()
                    or member.pax_headers
                    or member.size <= 0
                    or member.size > _MAX_RELEASE_BYTES
                    or len(seen) >= 5
                    or extracted_bytes + member.size > _MAX_EXTRACTED_BYTES
                ):
                    raise ReleaseHostError("publication package contains an unsafe member")
                seen.add(member.name)
                extracted_bytes += member.size
                stream = archive.extractfile(member)
                if stream is None:
                    raise ReleaseHostError("publication package member is unreadable")
                target = staging / member.name
                with target.open("xb") as output:
                    remaining = member.size
                    while remaining:
                        block = stream.read(min(1024 * 1024, remaining))
                        if not block:
                            raise ReleaseHostError("publication package member is truncated")
                        output.write(block)
                        remaining -= len(block)
                    if stream.read(1):
                        raise ReleaseHostError("publication package member exceeds its declared size")
                    output.flush()
                    os.fsync(output.fileno())
                os.chmod(target, 0o600)
    except ReleaseHostError:
        raise
    except (OSError, tarfile.TarError) as error:
        raise ReleaseHostError("publication package cannot be extracted safely") from error


def load_publication(root: Path) -> dict[str, Any]:
    """Validate one extracted or already-published immutable version."""
    document = _read_json(root / "publication.json", _MAX_METADATA_BYTES)
    if set(document) != {
        "schema", "product", "profile", "version", "source_revision",
        "created_at", "base_path", "artifacts",
    }:
        raise ReleaseHostError("publication manifest fields are invalid")
    if (
        document["schema"] != PUBLICATION_SCHEMA
        or document["product"] != "ContextOctopus"
        or document["profile"] != "personal"
    ):
        raise ReleaseHostError("publication identity is invalid")
    version = _version(document["version"])
    _source_revision(document["source_revision"])
    _timestamp(document["created_at"])
    if document["base_path"] != f"/personal/{version}":
        raise ReleaseHostError("publication base path is not version-immutable")
    artifacts = document["artifacts"]
    if not isinstance(artifacts, dict) or set(artifacts) != {"installer", "release"}:
        raise ReleaseHostError("publication artifacts are invalid")
    names = _artifact_names(version)
    expected_files = {"publication.json"}
    for kind, maximum, media_type in (
        ("installer", _MAX_INSTALLER_BYTES, "application/x-sh"),
        ("release", _MAX_RELEASE_BYTES, "application/gzip"),
    ):
        artifact = artifacts[kind]
        if not isinstance(artifact, dict) or set(artifact) != {
            "filename", "sha256", "size", "media_type",
        }:
            raise ReleaseHostError(f"{kind} publication fields are invalid")
        if (
            artifact["filename"] != names[kind]
            or not isinstance(artifact["sha256"], str)
            or not _SHA256.fullmatch(artifact["sha256"])
            or not isinstance(artifact["size"], int)
            or artifact["size"] <= 0
            or artifact["size"] > maximum
            or artifact["media_type"] != media_type
        ):
            raise ReleaseHostError(f"{kind} publication metadata is invalid")
        path = root / names[kind]
        info = _regular_file(path, maximum)
        if info.st_size != artifact["size"] or _sha256(path) != artifact["sha256"]:
            raise ReleaseHostError(f"{kind} artifact does not match publication metadata")
        _checksum(root / f"{path.name}.sha256", path)
        expected_files.update({path.name, f"{path.name}.sha256"})
    try:
        actual_files = {path.name for path in root.iterdir()}
    except OSError as error:
        raise ReleaseHostError("publication directory is unreadable") from error
    if actual_files != expected_files:
        raise ReleaseHostError("publication directory contains unexpected files")
    _inspect_installer(root / names["installer"], version)
    _inspect_release_archive(root / names["release"], version)
    return document


def _copy_stream_bounded(stream: BinaryIO, destination: Path) -> None:
    total = 0
    try:
        with destination.open("xb") as output:
            while True:
                block = stream.read(min(1024 * 1024, _MAX_PACKAGE_BYTES + 1 - total))
                if not block:
                    break
                total += len(block)
                if total > _MAX_PACKAGE_BYTES:
                    raise ReleaseHostError("publication package exceeds its size limit")
                output.write(block)
            if total == 0:
                raise ReleaseHostError("publication package is empty")
            output.flush()
            os.fsync(output.fileno())
    except ReleaseHostError:
        raise
    except OSError as error:
        raise ReleaseHostError("publication package could not be received") from error


def _same_publication(left: Path, right: Path) -> bool:
    left_document = load_publication(left)
    right_document = load_publication(right)
    if left_document != right_document:
        return False
    names = _artifact_names(left_document["version"])
    return all(
        _sha256(left / name) == _sha256(right / name)
        for name in (
            "publication.json",
            names["installer"],
            f"{names['installer']}.sha256",
            names["release"],
            f"{names['release']}.sha256",
        )
    )


def _harden_publication(root: Path, version: str) -> None:
    names = _artifact_names(version)
    for name in (
        "publication.json",
        names["installer"],
        f"{names['installer']}.sha256",
        names["release"],
        f"{names['release']}.sha256",
    ):
        os.chmod(root / name, 0o555 if name == names["installer"] else 0o444)
    os.chmod(root, 0o555)
    directory_fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(directory_fd)
    finally:
        os.close(directory_fd)


def _receipt(document: dict[str, Any], origin: str, status_value: str) -> dict[str, Any]:
    base_url = origin + document["base_path"]
    installer = document["artifacts"]["installer"]
    release = document["artifacts"]["release"]
    return {
        "schema": RECEIPT_SCHEMA,
        "ok": True,
        "status": status_value,
        "version": document["version"],
        "source_revision": document["source_revision"],
        "publication_url": f"{base_url}/publication.json",
        "installer_url": f"{base_url}/{installer['filename']}",
        "installer_sha256": installer["sha256"],
        "release_url": f"{base_url}/{release['filename']}",
        "release_sha256": release["sha256"],
    }


def _commit_publication(
    staging: Path,
    document: dict[str, Any],
    *,
    incoming: Path,
    personal: Path,
    origin: str,
) -> dict[str, Any]:
    lock_path = incoming / "publication.lock"
    try:
        lock_fd = os.open(
            lock_path,
            os.O_RDWR | os.O_CREAT | os.O_CLOEXEC | os.O_NOFOLLOW,
            0o600,
        )
    except OSError as error:
        raise ReleaseHostError("publication lock cannot be opened safely") from error
    try:
        info = os.fstat(lock_fd)
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_nlink != 1
            or info.st_uid != os.geteuid()
            or stat.S_IMODE(info.st_mode) & 0o077
        ):
            raise ReleaseHostError("publication lock ownership or mode is unsafe")
        fcntl.flock(lock_fd, fcntl.LOCK_EX)
        destination = personal / document["version"]
        if destination.exists() or destination.is_symlink():
            if destination.is_dir() and not destination.is_symlink() and _same_publication(staging, destination):
                _harden_publication(destination, document["version"])
                return _receipt(document, origin, "already-published")
            raise ReleaseHostError("immutable publication version already exists with different bytes")
        os.rename(staging, destination)
        _harden_publication(destination, document["version"])
        parent_fd = os.open(personal, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(parent_fd)
        finally:
            os.close(parent_fd)
        return _receipt(document, origin, "published")
    except OSError as error:
        raise ReleaseHostError("publication commit failed") from error
    finally:
        try:
            fcntl.flock(lock_fd, fcntl.LOCK_UN)
        finally:
            os.close(lock_fd)


def receive_publication(
    stream: BinaryIO,
    release_root: Path,
    *,
    public_base_url: str = DEFAULT_PUBLIC_BASE_URL,
) -> dict[str, Any]:
    """Receive, validate and atomically publish one immutable version."""
    _safe_release_root(release_root)
    base_url = _public_base_url(public_base_url)
    incoming = release_root / ".incoming"
    personal = release_root / "personal"
    for directory, mode in ((incoming, 0o700), (personal, 0o755)):
        try:
            directory.mkdir(mode=mode, exist_ok=True)
            info = directory.lstat()
        except OSError as error:
            raise ReleaseHostError("release-host directory cannot be prepared") from error
        if (
            not stat.S_ISDIR(info.st_mode)
            or directory.is_symlink()
            or info.st_uid != os.geteuid()
            or stat.S_IMODE(info.st_mode) & 0o022
        ):
            raise ReleaseHostError("release-host directory ownership or mode is unsafe")
        try:
            os.chmod(directory, mode)
        except OSError as error:
            raise ReleaseHostError("release-host directory mode cannot be enforced") from error
    temporary = Path(tempfile.mkdtemp(prefix="receive-", dir=incoming))
    os.chmod(temporary, 0o700)
    package = temporary / "publication.tar.gz"
    staging = temporary / "content"
    try:
        _copy_stream_bounded(stream, package)
        _extract_package(package, staging)
        document = load_publication(staging)
        return _commit_publication(
            staging,
            document,
            incoming=incoming,
            personal=personal,
            origin=base_url,
        )
    except OSError as error:
        raise ReleaseHostError("publication commit failed") from error
    finally:
        shutil.rmtree(temporary, ignore_errors=True)


def verify_receipt(
    receipt_path: Path,
    package_path: Path,
    *,
    public_base_url: str = DEFAULT_PUBLIC_BASE_URL,
) -> dict[str, Any]:
    """Verify the receiver result against the exact locally retained package."""
    receipt = _read_json(receipt_path, _MAX_METADATA_BYTES)
    with tempfile.TemporaryDirectory(prefix="contextoctopus-receipt-") as raw:
        staging = Path(raw) / "content"
        _extract_package(package_path, staging)
        document = load_publication(staging)
    expected = _receipt(document, _public_base_url(public_base_url), receipt.get("status", ""))
    if receipt.get("status") not in {"published", "already-published"} or receipt != expected:
        raise ReleaseHostError("release-host receipt does not match the retained publication package")
    return receipt


def _required_public_headers(headers: Any, label: str) -> None:
    cache_control = str(headers.get("Cache-Control", "")).lower()
    cache_tokens = {part.strip() for part in cache_control.split(",")}
    if not {"public", "max-age=31536000", "immutable"} <= cache_tokens:
        raise ReleaseHostError(f"{label} is missing the immutable public cache policy")
    if str(headers.get("Strict-Transport-Security", "")).lower() != "max-age=31536000":
        raise ReleaseHostError(f"{label} is missing the exact HSTS policy")
    if str(headers.get("X-Content-Type-Options", "")).lower() != "nosniff":
        raise ReleaseHostError(f"{label} is missing nosniff")


def verify_publication(
    receipt_path: Path,
    package_path: Path,
    *,
    public_base_url: str = DEFAULT_PUBLIC_BASE_URL,
    opener: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    """Retrieve the five public files without redirects and prove byte identity."""
    receipt = verify_receipt(
        receipt_path,
        package_path,
        public_base_url=public_base_url,
    )
    with tempfile.TemporaryDirectory(prefix="contextoctopus-public-verification-") as raw:
        staging = Path(raw) / "content"
        _extract_package(package_path, staging)
        document = load_publication(staging)
        names = _artifact_names(document["version"])
        expected = {
            receipt["publication_url"]: staging / "publication.json",
            receipt["installer_url"]: staging / names["installer"],
            f"{receipt['installer_url']}.sha256": staging / f"{names['installer']}.sha256",
            receipt["release_url"]: staging / names["release"],
            f"{receipt['release_url']}.sha256": staging / f"{names['release']}.sha256",
        }
        network_open = opener or urllib.request.build_opener(_NoRedirect()).open
        observations: list[dict[str, Any]] = []
        for url, local_path in expected.items():
            request = urllib.request.Request(
                url,
                headers={"User-Agent": "ContextOctopus-Publication-Verifier/1"},
                method="GET",
            )
            try:
                response = network_open(request, timeout=60)
            except (OSError, urllib.error.URLError) as error:
                raise ReleaseHostError(f"public artifact is unavailable: {local_path.name}") from error
            try:
                status_code = getattr(response, "status", None)
                if status_code is None and hasattr(response, "getcode"):
                    status_code = response.getcode()
                final_url = response.geturl()
                if status_code not in {None, 200} or final_url != url:
                    raise ReleaseHostError(f"public artifact redirected or returned non-200: {local_path.name}")
                _required_public_headers(response.headers, local_path.name)
                expected_size = local_path.stat().st_size
                content_length = response.headers.get("Content-Length")
                if content_length is not None and content_length != str(expected_size):
                    raise ReleaseHostError(f"public artifact length header differs: {local_path.name}")
                remote_bytes = response.read(expected_size + 1)
                if len(remote_bytes) != expected_size or remote_bytes != local_path.read_bytes():
                    raise ReleaseHostError(f"public artifact bytes differ: {local_path.name}")
            finally:
                response.close()
            observations.append({
                "url": url,
                "filename": local_path.name,
                "size": expected_size,
                "sha256": _sha256(local_path),
                "redirected": False,
                "immutable_cache": True,
            })
    return {
        "schema": PUBLIC_VERIFICATION_SCHEMA,
        "ok": True,
        "version": receipt["version"],
        "source_revision": receipt["source_revision"],
        "public_base_url": _public_base_url(public_base_url),
        "artifact_count": len(observations),
        "artifacts": observations,
    }


def _result_error(error: ReleaseHostError) -> int:
    print(json.dumps({"schema": RECEIPT_SCHEMA, "ok": False, "reason": str(error)}, sort_keys=True))
    return 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    build = subparsers.add_parser("build", help="build one deterministic publication package")
    build.add_argument("--candidate-dir", type=Path, required=True)
    build.add_argument("--destination", type=Path, required=True)
    build.add_argument("--version", required=True)
    build.add_argument("--source-revision", required=True)
    build.add_argument("--created-at", required=True)
    receive = subparsers.add_parser("receive", help="receive a package from standard input")
    receive.add_argument("--release-root", type=Path, default=DEFAULT_RELEASE_ROOT)
    receive.add_argument("--public-base-url", default=DEFAULT_PUBLIC_BASE_URL)
    receive.add_argument("--require-original-command", default="publish-personal-release")
    verify = subparsers.add_parser("verify-receipt", help="verify a receiver receipt")
    verify.add_argument("--receipt", type=Path, required=True)
    verify.add_argument("--package", type=Path, required=True)
    verify.add_argument("--public-base-url", default=DEFAULT_PUBLIC_BASE_URL)
    verify_public = subparsers.add_parser(
        "verify-publication",
        help="retrieve and compare every immutable public file",
    )
    verify_public.add_argument("--receipt", type=Path, required=True)
    verify_public.add_argument("--package", type=Path, required=True)
    verify_public.add_argument("--public-base-url", default=DEFAULT_PUBLIC_BASE_URL)
    args = parser.parse_args(argv)
    try:
        if args.command == "build":
            result = build_publication_package(
                args.candidate_dir.resolve(),
                args.destination.resolve(),
                version=args.version,
                source_revision=args.source_revision,
                created_at=args.created_at,
            )
        elif args.command == "receive":
            original = os.environ.get("SSH_ORIGINAL_COMMAND", "")
            if args.require_original_command and original != args.require_original_command:
                raise ReleaseHostError("release receiver requires the exact forced SSH command")
            result = receive_publication(
                sys.stdin.buffer,
                args.release_root.resolve(),
                public_base_url=args.public_base_url,
            )
        elif args.command == "verify-receipt":
            result = verify_receipt(
                args.receipt.resolve(),
                args.package.resolve(),
                public_base_url=args.public_base_url,
            )
        else:
            result = verify_publication(
                args.receipt.resolve(),
                args.package.resolve(),
                public_base_url=args.public_base_url,
            )
    except ReleaseHostError as error:
        return _result_error(error)
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
