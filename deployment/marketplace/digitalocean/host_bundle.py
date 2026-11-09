#!/usr/bin/env python3
"""Build or extract the exact host-only Python bundle for the Marketplace image."""

from __future__ import annotations

import argparse
import ast
import gzip
import hashlib
import io
import json
import os
import re
import stat
import subprocess
import tarfile
import tempfile
from pathlib import Path, PurePosixPath
from typing import Any

BUNDLE_SCHEMA = "contextoctopus.digitalocean-host-bundle/1"
SOURCE_REVISION = re.compile(r"[0-9a-f]{40}")
MAX_FILE_BYTES = 2 * 1024 * 1024
MAX_TOTAL_BYTES = 8 * 1024 * 1024
MANIFEST_NAME = "contextoctopus-host-bundle.json"
HOST_FILES = (
    "deployment/__init__.py",
    "deployment/compose.py",
    "deployment/docker_environment.py",
    "deployment/instance.py",
    "deployment/model.py",
    "deployment/pairing.py",
    "deployment/portable.py",
    "deployment/providers/__init__.py",
    "deployment/providers/digitalocean_first_login.py",
    "deployment/providers/digitalocean_ingress.py",
    "deployment/release.py",
    "deployment/status.py",
    "deployment/timestamps.py",
)


class HostBundleError(RuntimeError):
    """The host bundle is not the reviewed, deterministic source subset."""


def _digest(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _regular_source(path: Path) -> bytes:
    for component in [path, *path.parents]:
        if component.is_symlink():
            raise HostBundleError("host source contains a symlink boundary")
    try:
        info = path.lstat()
        payload = path.read_bytes()
    except OSError as error:
        raise HostBundleError(f"host source is unavailable: {path}") from error
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_nlink != 1
        or info.st_size != len(payload)
        or not payload
        or len(payload) > MAX_FILE_BYTES
    ):
        raise HostBundleError(f"host source is unsafe: {path}")
    return payload


def _check_product_host(payloads: dict[str, bytes]) -> None:
    """Standalone stdlib-only host gate; no dependency on the source checkout."""
    for name, payload in payloads.items():
        if not name.endswith(".py"):
            continue
        try:
            tree = ast.parse(payload)
        except (SyntaxError, UnicodeError) as error:
            raise HostBundleError("host payload Python is invalid") from error
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                edges = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                edges = [node.module or ""]
            else:
                edges = []
            if any(edge.split(".")[0] == "hermes" for edge in edges):
                raise HostBundleError("host payload imports a dedicated engine")
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                if node.func.id.startswith("Hermes") or node.func.id == "__import__":
                    raise HostBundleError("host payload uses an unreviewed provider")


def _tar_info(name: str, size: int) -> tarfile.TarInfo:
    info = tarfile.TarInfo(name)
    info.size = size
    info.mode = 0o644
    info.uid = 0
    info.gid = 0
    info.uname = "root"
    info.gname = "root"
    info.mtime = 0
    return info


def _verify_git_source(source_root: Path, source_revision: str) -> None:
    commands = (
        ("rev-parse", "HEAD"),
        ("status", "--porcelain=v1", "--", *HOST_FILES),
    )
    outputs: list[str] = []
    for arguments in commands:
        try:
            result = subprocess.run(
                ["git", "-C", str(source_root), *arguments],
                check=False,
                text=True,
                capture_output=True,
            )
        except (OSError, subprocess.SubprocessError) as error:
            raise HostBundleError("host source Git state cannot be verified") from error
        if result.returncode:
            raise HostBundleError("host source Git state cannot be verified")
        outputs.append(result.stdout.strip())
    if outputs[0] != source_revision:
        raise HostBundleError("host source revision does not match Git HEAD")
    if outputs[1]:
        raise HostBundleError("host source allowlist contains uncommitted changes")


def build_bundle(
    source_root: Path,
    destination: Path,
    *,
    source_revision: str,
    _skip_git_check: bool = False,
) -> dict[str, Any]:
    """Create one deterministic gzip tar containing only the first-login import graph."""
    if not SOURCE_REVISION.fullmatch(source_revision):
        raise HostBundleError("source revision must be a lowercase 40-character Git commit")
    if not source_root.is_absolute() or not source_root.is_dir():
        raise HostBundleError("source root must be an existing absolute directory")
    if not destination.is_absolute() or destination == Path("/"):
        raise HostBundleError("bundle destination must be an absolute non-root path")
    if destination.exists() or destination.is_symlink():
        raise HostBundleError("bundle destination must be absent")
    if not _skip_git_check:
        _verify_git_source(source_root, source_revision)
    source_manifest = source_root / "deployment/product-source-manifest.json"
    if source_manifest.exists():
        reviewed = json.loads(_regular_source(source_manifest))
        if tuple(reviewed["marketplace_host_files"]) != HOST_FILES:
            raise HostBundleError("host selection disagrees with product manifest")
    payloads = {name: _regular_source(source_root / name) for name in HOST_FILES}
    _check_product_host(payloads)
    total = sum(map(len, payloads.values()))
    if total > MAX_TOTAL_BYTES:
        raise HostBundleError("host source bundle exceeds its reviewed size limit")
    manifest = {
        "schema": BUNDLE_SCHEMA,
        "source_revision": source_revision,
        "files": {name: _digest(payloads[name]) for name in HOST_FILES},
    }
    manifest_payload = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
    try:
        destination.parent.mkdir(parents=True, exist_ok=True)
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
        if hasattr(os, "O_NOFOLLOW"):
            flags |= os.O_NOFOLLOW
        descriptor = os.open(destination, flags, 0o600)
        with (
            os.fdopen(descriptor, "wb") as raw,
            gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as compressed,
            tarfile.open(mode="w", fileobj=compressed, format=tarfile.PAX_FORMAT) as archive,
        ):
            archive.addfile(
                _tar_info(MANIFEST_NAME, len(manifest_payload)),
                io.BytesIO(manifest_payload),
            )
            for name in HOST_FILES:
                archive.addfile(_tar_info(name, len(payloads[name])), io.BytesIO(payloads[name]))
        sync_descriptor = os.open(destination, os.O_RDONLY)
        try:
            os.fsync(sync_descriptor)
        finally:
            os.close(sync_descriptor)
        os.chmod(destination, 0o600, follow_symlinks=False)
    except OSError as error:
        try:
            destination.unlink()
        except OSError:
            pass
        raise HostBundleError("host source bundle cannot be written") from error
    return {
        **manifest,
        "archive_sha256": _digest(destination.read_bytes()),
        "archive": str(destination),
    }


def _member_name(name: str) -> str:
    value = PurePosixPath(name)
    if (
        not name
        or name.startswith("/")
        or "\\" in name
        or any(part in {"", ".", ".."} for part in value.parts)
        or str(value) != name
    ):
        raise HostBundleError("host bundle contains an unsafe member path")
    return name


def _read_members(archive_path: Path) -> tuple[dict[str, bytes], dict[str, tarfile.TarInfo]]:
    try:
        info = archive_path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise HostBundleError("host bundle archive is unsafe")
        with tarfile.open(archive_path, mode="r:gz") as archive:
            members = archive.getmembers()
            if len(members) != len(HOST_FILES) + 1:
                raise HostBundleError("host bundle member count is invalid")
            payloads: dict[str, bytes] = {}
            metadata: dict[str, tarfile.TarInfo] = {}
            total = 0
            for member in members:
                name = _member_name(member.name)
                if name in payloads or not member.isfile() or member.size > MAX_FILE_BYTES:
                    raise HostBundleError("host bundle member is invalid")
                if (
                    member.mode != 0o644
                    or member.uid != 0
                    or member.gid != 0
                    or member.mtime != 0
                ):
                    raise HostBundleError("host bundle metadata is invalid")
                stream = archive.extractfile(member)
                if stream is None:
                    raise HostBundleError("host bundle member is unreadable")
                payload = stream.read(MAX_FILE_BYTES + 1)
                if len(payload) != member.size:
                    raise HostBundleError("host bundle member is truncated")
                total += len(payload)
                if total > MAX_TOTAL_BYTES:
                    raise HostBundleError("host bundle expands beyond its size limit")
                payloads[name] = payload
                metadata[name] = member
    except (OSError, tarfile.TarError) as error:
        raise HostBundleError("host bundle archive is unreadable") from error
    return payloads, metadata


def verify_bundle(
    archive_path: Path,
    *,
    archive_sha256: str,
    source_revision: str,
) -> tuple[dict[str, Any], dict[str, bytes]]:
    """Verify the outer digest and every exact inner source file."""
    if not re.fullmatch(r"[0-9a-f]{64}", archive_sha256):
        raise HostBundleError("host bundle SHA-256 is invalid")
    if not SOURCE_REVISION.fullmatch(source_revision):
        raise HostBundleError("source revision must be a lowercase 40-character Git commit")
    try:
        if _digest(archive_path.read_bytes()) != archive_sha256:
            raise HostBundleError("host bundle SHA-256 does not match")
    except OSError as error:
        raise HostBundleError("host bundle archive is unavailable") from error
    payloads, _ = _read_members(archive_path)
    if set(payloads) != {MANIFEST_NAME, *HOST_FILES}:
        raise HostBundleError("host bundle file allowlist does not match")
    try:
        manifest = json.loads(payloads[MANIFEST_NAME])
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise HostBundleError("host bundle manifest is unreadable") from error
    expected_keys = {"schema", "source_revision", "files"}
    if (
        not isinstance(manifest, dict)
        or set(manifest) != expected_keys
        or manifest.get("schema") != BUNDLE_SCHEMA
        or manifest.get("source_revision") != source_revision
        or not isinstance(manifest.get("files"), dict)
        or tuple(manifest["files"]) != HOST_FILES
        or any(manifest["files"].get(name) != _digest(payloads[name]) for name in HOST_FILES)
    ):
        raise HostBundleError("host bundle manifest does not match its contents")
    _check_product_host(payloads)
    return manifest, payloads


def extract_bundle(
    archive_path: Path,
    destination: Path,
    *,
    archive_sha256: str,
    source_revision: str,
) -> dict[str, Any]:
    """Verify and atomically install the host bundle without tar extraction semantics."""
    if not destination.is_absolute() or destination == Path("/"):
        raise HostBundleError("host destination must be an absolute non-root path")
    if destination.exists() or destination.is_symlink():
        raise HostBundleError("host destination must be absent")
    for component in destination.parents:
        if component.is_symlink():
            raise HostBundleError("host destination contains a symlink boundary")
    manifest, payloads = verify_bundle(
        archive_path,
        archive_sha256=archive_sha256,
        source_revision=source_revision,
    )
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".contextoctopus-host-", dir=destination.parent) as raw:
        staging = Path(raw) / "app"
        staging.mkdir(mode=0o755)
        for name in HOST_FILES:
            target = staging.joinpath(*PurePosixPath(name).parts)
            target.parent.mkdir(mode=0o755, parents=True, exist_ok=True)
            target.write_bytes(payloads[name])
            os.chmod(target, 0o644, follow_symlinks=False)
        os.replace(staging, destination)
    return {
        **manifest,
        "archive_sha256": archive_sha256,
        "destination": str(destination),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    build = subparsers.add_parser("build")
    build.add_argument("--source-root", type=Path, required=True)
    build.add_argument("--destination", type=Path, required=True)
    build.add_argument("--source-revision", required=True)
    extract = subparsers.add_parser("extract")
    extract.add_argument("--archive", type=Path, required=True)
    extract.add_argument("--destination", type=Path, required=True)
    extract.add_argument("--archive-sha256", required=True)
    extract.add_argument("--source-revision", required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "build":
            result = build_bundle(
                args.source_root,
                args.destination,
                source_revision=args.source_revision,
            )
        else:
            result = extract_bundle(
                args.archive,
                args.destination,
                archive_sha256=args.archive_sha256,
                source_revision=args.source_revision,
            )
    except HostBundleError as error:
        print(json.dumps({"ok": False, "reason": str(error)}, indent=2, sort_keys=True))
        return 1
    print(json.dumps({"ok": True, **result}, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
