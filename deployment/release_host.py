#!/usr/bin/env python3
"""Publish immutable OC runtime releases to the official download host.

Standard library only: this one file is both the producer on the build
machine and the forced-command receiver on the release host.  A release is
one directory of public, immutable bytes::

    native/<version>/
      release.json                              signed manifest
      release.json.sig                          OC release-key signature
      oc-runtime-<version>-linux-x86_64.tar.xz  the runtime a server installs
      oc-runtime-<version>-linux-arm64.tar.xz

The receiver accepts one bounded tar stream over a dedicated restricted SSH
key, rejects links, traversal and unknown members, checks every artifact
against the manifest, and atomically renames the version into place.  The same
bytes may be sent again; different bytes for an existing version are refused.
It holds no customer data and never deletes or replaces a published version.
The signature is verified by every installer and updater
(:mod:`deployment.native.release`), not here.
"""

from __future__ import annotations

import argparse
import http.cookiejar
import hashlib
import json
import os
import re
import shutil
import sys
import tarfile
import tempfile
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, BinaryIO

MANIFEST_SCHEMA = "contextoctopus.native-release/1"
RECEIPT_SCHEMA = "contextoctopus.native-release-receipt/1"
PUBLIC_VERIFICATION_SCHEMA = "contextoctopus.native-release-public-verification/1"
DEFAULT_PUBLIC_BASE_URL = "https://oc.enjoyapier.cloud/releases"
DEFAULT_RELEASE_ROOT = Path("/var/www/contextoctopus-releases")
MANIFEST_NAME = "release.json"
SIGNATURE_NAME = "release.json.sig"
PLATFORMS = ("linux-x86_64", "linux-arm64")

_VERSION = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+(?:-[0-9A-Za-z]+(?:\.[0-9A-Za-z]+)*)?")
_RELEASE_ID = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+(?:-[0-9A-Za-z.-]+)?-[0-9a-f]{12}")
_SHA256 = re.compile(r"[0-9a-f]{64}")
_MAX_METADATA_BYTES = 64 * 1024
_MAX_ARTIFACT_BYTES = 2 * 1024 ** 3


class ReleaseHostError(RuntimeError):
    """The publication is malformed, unsafe, or conflicts with published bytes."""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, file_pointer, code, message, headers, new_url):
        return None


def artifact_name(version: str, platform: str) -> str:
    return f"oc-runtime-{version}-{platform}.tar.xz"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _public_base_url(value: str) -> str:
    normalized = value.rstrip("/")
    if not re.fullmatch(r"https://[A-Za-z0-9.-]+(?::[0-9]{1,5})?(?:/[A-Za-z0-9._/-]*)?", normalized):
        raise ReleaseHostError("public base URL must be a credential-free HTTPS URL")
    return normalized


def parse_manifest(raw: bytes) -> dict[str, Any]:
    """Validate the closed manifest shape (not its signature)."""
    if len(raw) > _MAX_METADATA_BYTES:
        raise ReleaseHostError("release manifest is too large")
    try:
        document = json.loads(raw)
    except ValueError as error:
        raise ReleaseHostError("release manifest is not JSON") from error
    fields = {"schema", "version", "release_id", "source_revision", "created_at", "artifacts"}
    if not isinstance(document, dict) or set(document) != fields \
            or document.get("schema") != MANIFEST_SCHEMA:
        raise ReleaseHostError("release manifest has an unknown shape")
    version = document["version"]
    if not isinstance(version, str) or not _VERSION.fullmatch(version):
        raise ReleaseHostError("release version is invalid")
    if not isinstance(document["release_id"], str) or not _RELEASE_ID.fullmatch(document["release_id"]) \
            or not document["release_id"].startswith(version + "-"):
        raise ReleaseHostError("release identity is invalid")
    if not re.fullmatch(r"[0-9a-f]{40}", str(document["source_revision"])):
        raise ReleaseHostError("release source revision is invalid")
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z",
                        str(document["created_at"])):
        raise ReleaseHostError("release timestamp is invalid")
    artifacts = document["artifacts"]
    if not isinstance(artifacts, dict) or set(artifacts) != set(PLATFORMS):
        raise ReleaseHostError("release must carry exactly the supported platforms")
    for platform, row in artifacts.items():
        if (not isinstance(row, dict) or set(row) != {"file", "size", "sha256"}
                or row["file"] != artifact_name(version, platform)
                or type(row["size"]) is not int or not 0 < row["size"] <= _MAX_ARTIFACT_BYTES
                or not isinstance(row["sha256"], str) or not _SHA256.fullmatch(row["sha256"])):
            raise ReleaseHostError("release artifact entry is invalid")
    return document


def _members(manifest: dict[str, Any]) -> list[str]:
    return [MANIFEST_NAME, SIGNATURE_NAME,
            *[manifest["artifacts"][platform]["file"] for platform in PLATFORMS]]


def _check_directory(directory: Path) -> dict[str, Any]:
    """Validate a release directory completely; return its manifest."""
    manifest = parse_manifest((directory / MANIFEST_NAME).read_bytes())
    expected = set(_members(manifest))
    present = {path.name for path in directory.iterdir()}
    if present != expected:
        raise ReleaseHostError("release directory must contain exactly its declared files")
    for name in expected:
        info = (directory / name).lstat()
        if not os.path.isfile(directory / name) or (directory / name).is_symlink() or info.st_nlink != 1:
            raise ReleaseHostError("release files must be single regular files")
    signature = directory / SIGNATURE_NAME
    if not 0 < signature.stat().st_size <= _MAX_METADATA_BYTES:
        raise ReleaseHostError("release signature size is invalid")
    for row in manifest["artifacts"].values():
        path = directory / row["file"]
        if path.stat().st_size != row["size"] or sha256_file(path) != row["sha256"]:
            raise ReleaseHostError("release artifact differs from the manifest")
    return manifest


def build_publication_package(candidate: Path, destination: Path) -> dict[str, Any]:
    """Pack one verified release directory into the tar the receiver accepts."""
    manifest = _check_directory(candidate)
    if destination.exists() or destination.is_symlink():
        raise ReleaseHostError("publication package destination must be absent")
    partial = destination.with_name(destination.name + ".partial")
    with tarfile.open(partial, "w") as bundle:
        for name in _members(manifest):
            info = tarfile.TarInfo(name)
            info.size = (candidate / name).stat().st_size
            info.mode, info.uid, info.gid, info.mtime = 0o644, 0, 0, 0
            with open(candidate / name, "rb") as stream:
                bundle.addfile(info, stream)
    os.replace(partial, destination)
    return {"version": manifest["version"], "release_id": manifest["release_id"],
            "package": str(destination), "package_sha256": sha256_file(destination)}


def _extract(stream: BinaryIO, staging: Path) -> None:
    seen: set[str] = set()
    with tarfile.open(fileobj=stream, mode="r|") as bundle:
        for member in bundle:
            name = member.name
            if (not member.isfile() or "/" in name or "\\" in name or name.startswith(".")
                    or name in seen or len(seen) >= 4
                    or not (name in {MANIFEST_NAME, SIGNATURE_NAME}
                            or re.fullmatch(r"oc-runtime-[0-9A-Za-z.-]+-linux-(x86_64|arm64)\.tar\.xz", name))):
                raise ReleaseHostError("publication contains an unexpected member")
            limit = _MAX_METADATA_BYTES if name in {MANIFEST_NAME, SIGNATURE_NAME} else _MAX_ARTIFACT_BYTES
            if member.size > limit:
                raise ReleaseHostError("publication member is too large")
            seen.add(name)
            source = bundle.extractfile(member)
            with open(staging / name, "wb") as target:
                shutil.copyfileobj(source, target, 1024 * 1024)
            os.chmod(staging / name, 0o644)


def _receipt(manifest: dict[str, Any], manifest_sha256: str, public_base_url: str,
             status: str) -> dict[str, Any]:
    base = f"{public_base_url}/native/{manifest['version']}"
    return {
        "schema": RECEIPT_SCHEMA,
        "status": status,
        "version": manifest["version"],
        "release_id": manifest["release_id"],
        "manifest_url": f"{base}/{MANIFEST_NAME}",
        "manifest_sha256": manifest_sha256,
        "signature_url": f"{base}/{SIGNATURE_NAME}",
        "artifacts": {platform: {"url": f"{base}/{row['file']}", "sha256": row["sha256"],
                                 "size": row["size"]}
                      for platform, row in manifest["artifacts"].items()},
    }


def receive_publication(stream: BinaryIO, release_root: Path, *,
                        public_base_url: str = DEFAULT_PUBLIC_BASE_URL) -> dict[str, Any]:
    public_base_url = _public_base_url(public_base_url)
    native = release_root / "native"
    native.mkdir(mode=0o755, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=".incoming-", dir=native))
    try:
        _extract(stream, staging)
        manifest = _check_directory(staging)
        manifest_sha256 = sha256_file(staging / MANIFEST_NAME)
        target = native / manifest["version"]
        if target.exists() or target.is_symlink():
            same = (not target.is_symlink() and target.is_dir()
                    and {path.name for path in target.iterdir()} == set(_members(manifest))
                    and all(sha256_file(target / name) == sha256_file(staging / name)
                            for name in _members(manifest)))
            if not same:
                raise ReleaseHostError("this version is already published with different bytes")
            return _receipt(manifest, manifest_sha256, public_base_url, "unchanged")
        os.chmod(staging, 0o755)
        os.rename(staging, target)
        return _receipt(manifest, manifest_sha256, public_base_url, "published")
    finally:
        shutil.rmtree(staging, ignore_errors=True)


def _package_manifest(package: Path) -> tuple[dict[str, Any], str]:
    with tarfile.open(package, "r") as bundle:
        raw = bundle.extractfile(bundle.getmember(MANIFEST_NAME)).read(_MAX_METADATA_BYTES + 1)
    return parse_manifest(raw), hashlib.sha256(raw).hexdigest()


def verify_receipt(receipt_path: Path, package: Path, *,
                   public_base_url: str = DEFAULT_PUBLIC_BASE_URL) -> dict[str, Any]:
    """The receipt must describe exactly the package that was sent."""
    manifest, manifest_sha256 = _package_manifest(package)
    try:
        receipt = json.loads(receipt_path.read_bytes()[:_MAX_METADATA_BYTES])
    except ValueError as error:
        raise ReleaseHostError("publication receipt is not JSON") from error
    for status in ("published", "unchanged"):
        if receipt == _receipt(manifest, manifest_sha256, _public_base_url(public_base_url), status):
            return receipt
    raise ReleaseHostError("publication receipt does not match the package")


def _fetch(url: str, sink: Any, cookie_jar: http.cookiejar.FileCookieJar | None = None) -> dict[str, Any]:
    handlers: list[Any] = [urllib.request.ProxyHandler({}), _NoRedirect()]
    if cookie_jar is not None:
        handlers.append(urllib.request.HTTPCookieProcessor(cookie_jar))
    opener = urllib.request.build_opener(*handlers)
    try:
        with opener.open(urllib.request.Request(url, method="GET"), timeout=120) as response:
            if response.status != 200:
                raise ReleaseHostError(f"public file did not return 200: {url}")
            cache = str(response.headers.get("Cache-Control") or "").lower()
            hardened = (bool(response.headers.get("Strict-Transport-Security"))
                        and str(response.headers.get("X-Content-Type-Options") or "").lower() == "nosniff")
            size = 0
            for chunk in iter(lambda: response.read(1024 * 1024), b""):
                size += len(chunk)
                if size > _MAX_ARTIFACT_BYTES:
                    raise ReleaseHostError("public file exceeds its bound")
                sink(chunk)
    except (OSError, urllib.error.URLError) as error:
        raise ReleaseHostError(f"public file is not retrievable: {url}") from error
    return {"url": url, "size": size, "redirected": False,
            "immutable_cache": "immutable" in cache, "hardened": hardened}


def verify_publication(receipt_path: Path, package: Path, *,
                       public_base_url: str = DEFAULT_PUBLIC_BASE_URL,
                       cookie_jar_path: Path | None = None) -> dict[str, Any]:
    """Download every gated public file and compare it with the retained package."""
    receipt = verify_receipt(receipt_path, package, public_base_url=public_base_url)
    cookie_jar = None
    if cookie_jar_path is not None:
        if not cookie_jar_path.is_absolute() or not cookie_jar_path.is_file() or cookie_jar_path.is_symlink():
            raise ReleaseHostError("preview cookie jar must be one absolute regular file")
        cookie_jar = http.cookiejar.MozillaCookieJar(str(cookie_jar_path))
        try:
            cookie_jar.load(ignore_discard=True, ignore_expires=False)
        except (OSError, http.cookiejar.LoadError) as error:
            raise ReleaseHostError("preview cookie jar is not a valid Netscape cookie file") from error
    with tarfile.open(package, "r") as bundle:
        signature_sha256 = hashlib.sha256(
            bundle.extractfile(bundle.getmember(SIGNATURE_NAME)).read()).hexdigest()
    expected = {receipt["manifest_url"]: receipt["manifest_sha256"],
                receipt["signature_url"]: signature_sha256,
                **{row["url"]: row["sha256"] for row in receipt["artifacts"].values()}}
    artifacts = []
    for url, digest in expected.items():
        hasher = hashlib.sha256()
        row = _fetch(url, hasher.update, cookie_jar)
        if hasher.hexdigest() != digest:
            raise ReleaseHostError(f"public file differs from the published release: {url}")
        if not row["immutable_cache"]:
            raise ReleaseHostError(f"public file is not served as immutable: {url}")
        if not row.pop("hardened"):
            raise ReleaseHostError(f"public file lacks HSTS or nosniff: {url}")
        artifacts.append({**row, "sha256": digest})
    return {"schema": PUBLIC_VERIFICATION_SCHEMA, "ok": True, "version": receipt["version"],
            "release_id": receipt["release_id"], "artifact_count": len(artifacts),
            "artifacts": artifacts}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    subparsers = parser.add_subparsers(dest="command", required=True)
    build = subparsers.add_parser("build", help="pack one release directory for publication")
    build.add_argument("--candidate-dir", type=Path, required=True)
    build.add_argument("--destination", type=Path, required=True)
    receive = subparsers.add_parser("receive", help="receive a package from standard input")
    receive.add_argument("--release-root", type=Path, default=DEFAULT_RELEASE_ROOT)
    receive.add_argument("--public-base-url", default=DEFAULT_PUBLIC_BASE_URL)
    receive.add_argument("--require-original-command", default="publish-personal-release")
    for name, text in (("verify-receipt", "verify a receiver receipt"),
                       ("verify-publication", "retrieve and compare every public file")):
        verify = subparsers.add_parser(name, help=text)
        verify.add_argument("--receipt", type=Path, required=True)
        verify.add_argument("--package", type=Path, required=True)
        verify.add_argument("--public-base-url", default=DEFAULT_PUBLIC_BASE_URL)
        if name == "verify-publication":
            verify.add_argument("--cookie-jar", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "build":
            result = build_publication_package(args.candidate_dir.resolve(), args.destination.resolve())
        elif args.command == "receive":
            original = os.environ.get("SSH_ORIGINAL_COMMAND", "")
            if args.require_original_command and original != args.require_original_command:
                raise ReleaseHostError("release receiver requires the exact forced SSH command")
            result = receive_publication(sys.stdin.buffer, args.release_root.resolve(),
                                         public_base_url=args.public_base_url)
        elif args.command == "verify-receipt":
            result = verify_receipt(args.receipt.resolve(), args.package.resolve(),
                                    public_base_url=args.public_base_url)
        else:
            result = verify_publication(args.receipt.resolve(), args.package.resolve(),
                                        public_base_url=args.public_base_url,
                                        cookie_jar_path=args.cookie_jar.resolve() if args.cookie_jar else None)
    except (ReleaseHostError, OSError, KeyError, tarfile.TarError) as error:
        print(json.dumps({"ok": False, "reason": str(error)}), file=sys.stderr)
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
