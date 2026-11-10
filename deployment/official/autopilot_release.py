#!/usr/bin/env python3
"""Seal and verify one OC Autopilot archive for official-site publication."""

from __future__ import annotations

import argparse
import base64
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import tarfile
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

SCHEMA = "oc.autopilot-publication/1"
SIGNATURE_NAME = "release.json.sig"
MANIFEST_NAME = "release.json"
PINNED_PUBLIC_KEY_B64 = "rpO/4qFr05C2WiIrf0uznnhW2jDxe2r2rEqXHGzrZVo="
VERSION = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+(?:-[0-9A-Za-z]+(?:\.[0-9A-Za-z]+)*)?")
REVISION = re.compile(r"[0-9a-f]{40}")
ARCHIVE = re.compile(r"oc-autopilot-([0-9A-Za-z.-]+)\.tar\.gz")
MAX_ARCHIVE = 512 * 1024 * 1024


class AutopilotReleaseError(ValueError):
    pass


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _regular(path: Path, maximum: int) -> None:
    info = path.lstat()
    if not path.is_file() or path.is_symlink() or info.st_nlink != 1 or info.st_size > maximum:
        raise AutopilotReleaseError(f"unsafe publication file: {path.name}")


def _key(path: Path, expected: str) -> Ed25519PrivateKey:
    info = path.lstat()
    if not path.is_file() or path.is_symlink() or info.st_mode & 0o077 or info.st_uid != os.geteuid():
        raise AutopilotReleaseError("release key must be one owner-only regular file")
    value = serialization.load_pem_private_key(path.read_bytes(), password=None)
    if not isinstance(value, Ed25519PrivateKey):
        raise AutopilotReleaseError("release key is not Ed25519")
    public = value.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    if base64.b64encode(public).decode("ascii") != expected:
        raise AutopilotReleaseError("release key does not match the pinned OC release key")
    return value


def _archive_receipt(path: Path, version: str) -> dict[str, Any]:
    _regular(path, MAX_ARCHIVE)
    root = f"oc-autopilot-{version}"
    inner = None
    seen = 0
    with tarfile.open(path, "r:gz") as archive:
        for member in archive:
            seen += 1
            name = PurePosixPath(member.name)
            if (seen > 10_000 or name.is_absolute() or ".." in name.parts
                    or not name.parts or name.parts[0] != root
                    or member.issym() or member.islnk() or not (member.isfile() or member.isdir())):
                raise AutopilotReleaseError("Autopilot archive inventory is unsafe")
            if member.name == f"{root}/release.json":
                handle = archive.extractfile(member)
                if handle is None or member.size > 128 * 1024:
                    raise AutopilotReleaseError("Autopilot archive release metadata is unsafe")
                inner = json.load(handle)
    if not isinstance(inner, dict) or inner.get("schema") != "oc.autopilot-release/1" \
            or inner.get("version") != version or not isinstance(inner.get("wheels"), dict):
        raise AutopilotReleaseError("Autopilot archive release metadata is invalid")
    engine = inner.get("omnigent")
    if not isinstance(engine, dict) or not REVISION.fullmatch(str(engine.get("commit") or "")):
        raise AutopilotReleaseError("Autopilot archive does not pin its engine source")
    return {"file": path.name, "size": path.stat().st_size, "sha256": sha256(path),
            "engine": engine, "inner_manifest_sha256": hashlib.sha256(
                (json.dumps(inner, sort_keys=True, separators=(",", ":")) + "\n").encode()).hexdigest()}


def parse(raw: bytes) -> dict[str, Any]:
    if len(raw) > 128 * 1024:
        raise AutopilotReleaseError("Autopilot publication manifest is too large")
    try:
        value = json.loads(raw)
    except ValueError as error:
        raise AutopilotReleaseError("Autopilot publication manifest is not JSON") from error
    if not isinstance(value, dict) or set(value) != {
        "schema", "version", "source_revision", "created_at", "archive", "installer", "engine",
    } or value.get("schema") != SCHEMA or not VERSION.fullmatch(str(value.get("version") or "")) \
            or not REVISION.fullmatch(str(value.get("source_revision") or "")):
        raise AutopilotReleaseError("Autopilot publication manifest shape is invalid")
    for name in ("archive", "installer"):
        row = value.get(name)
        if not isinstance(row, dict) or set(row) != {"file", "size", "sha256"} \
                or not isinstance(row["size"], int) or row["size"] <= 0 \
                or not re.fullmatch(r"[0-9a-f]{64}", str(row["sha256"])):
            raise AutopilotReleaseError(f"Autopilot {name} descriptor is invalid")
    if value["archive"]["file"] != f"oc-autopilot-{value['version']}.tar.gz" \
            or value["installer"]["file"] != "install.sh":
        raise AutopilotReleaseError("Autopilot publication filenames are invalid")
    engine = value.get("engine")
    if not isinstance(engine, dict) or set(engine) != {"commit", "version", "patches"} \
            or not REVISION.fullmatch(str(engine.get("commit") or "")) \
            or not isinstance(engine.get("patches"), list):
        raise AutopilotReleaseError("Autopilot engine descriptor is invalid")
    return value


def verify(directory: Path, *, public_key_b64: str = PINNED_PUBLIC_KEY_B64) -> dict[str, Any]:
    manifest = directory / MANIFEST_NAME
    signature = directory / SIGNATURE_NAME
    _regular(manifest, 128 * 1024)
    _regular(signature, 64)
    raw = manifest.read_bytes()
    try:
        public = base64.b64decode(public_key_b64, validate=True)
        Ed25519PublicKey.from_public_bytes(public).verify(signature.read_bytes(), raw)
    except (ValueError, InvalidSignature) as error:
        raise AutopilotReleaseError("Autopilot publication signature is invalid") from error
    value = parse(raw)
    for name in ("archive", "installer"):
        row = value[name]
        path = directory / row["file"]
        _regular(path, MAX_ARCHIVE if name == "archive" else 128 * 1024)
        if path.stat().st_size != row["size"] or sha256(path) != row["sha256"]:
            raise AutopilotReleaseError(f"Autopilot {name} bytes differ from the signed manifest")
    receipt = _archive_receipt(directory / value["archive"]["file"], value["version"])
    if receipt["engine"] != value["engine"]:
        raise AutopilotReleaseError("Autopilot engine pin differs from the signed manifest")
    return value


def seal(directory: Path, source_revision: str, private_key: Path, *,
         public_key_b64: str = PINNED_PUBLIC_KEY_B64, created_at: str | None = None) -> dict[str, Any]:
    if not REVISION.fullmatch(source_revision):
        raise AutopilotReleaseError("source revision must be one full Git commit")
    latest = directory / "LATEST"
    installer = directory / "install.sh"
    _regular(latest, 128)
    _regular(installer, 128 * 1024)
    version = latest.read_text(encoding="utf-8").strip()
    if not VERSION.fullmatch(version):
        raise AutopilotReleaseError("LATEST does not contain one semantic version")
    receipt = _archive_receipt(directory / f"oc-autopilot-{version}.tar.gz", version)
    manifest = {
        "schema": SCHEMA,
        "version": version,
        "source_revision": source_revision,
        "created_at": created_at or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "archive": {key: receipt[key] for key in ("file", "size", "sha256")},
        "installer": {"file": "install.sh", "size": installer.stat().st_size, "sha256": sha256(installer)},
        "engine": receipt["engine"],
    }
    raw = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
    parse(raw)
    key = _key(private_key, public_key_b64)
    (directory / MANIFEST_NAME).write_bytes(raw)
    (directory / SIGNATURE_NAME).write_bytes(key.sign(raw))
    return verify(directory, public_key_b64=public_key_b64)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    seal_command = commands.add_parser("seal")
    seal_command.add_argument("--directory", type=Path, required=True)
    seal_command.add_argument("--source-revision", required=True)
    seal_command.add_argument("--private-key", type=Path, required=True)
    verify_command = commands.add_parser("verify")
    verify_command.add_argument("--directory", type=Path, required=True)
    args = parser.parse_args()
    try:
        value = (seal(args.directory.resolve(), args.source_revision, args.private_key.resolve())
                 if args.command == "seal" else verify(args.directory.resolve()))
    except (AutopilotReleaseError, OSError, tarfile.TarError, KeyError) as error:
        print(json.dumps({"ok": False, "reason": str(error)}))
        return 1
    print(json.dumps({"ok": True, "version": value["version"],
                      "source_revision": value["source_revision"]}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
