"""Signed runtime releases: what a Linux server installs and updates from.

Build side (the controlled release machine)::

    release.py package  --bundle <runtime dir> --platform linux-x86_64 --version 3.1.0 --output <dir>
    release.py sign     --release-dir <dir> --source-revision <sha> --private-key <pem>
    release.py website  --receipt <receipt.json> --verification <public.json> --destination <dir>

``package`` turns one built bundle (:mod:`deployment.native.build_bundle`)
into a deterministic archive; ``sign`` writes the manifest and signs it with
the OC release key; ``website`` renders the two files the official site
serves — ``install.sh`` and ``server/catalog.json`` — from a publication the
release host has received and that was verified from the public internet
(:mod:`deployment.release_host`).

Server side: :func:`fetch_runtime` is the updater.  It reads the catalog from
the official origin, verifies the manifest signature against the public key
pinned in this file, downloads the archive for this machine, checks it
against the signed manifest and unpacks it beside the running version.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import lzma
import os
import platform as host_platform
import re
import shutil
import subprocess
import sys
import tarfile
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from deployment.release_host import (  # noqa: E402
    MANIFEST_NAME, MANIFEST_SCHEMA, PLATFORMS, SIGNATURE_NAME, ReleaseHostError,
    artifact_name, parse_manifest, sha256_file,
)

CATALOG_SCHEMA = "oc.server-acquisition/2"
SIGNATURE_SCHEMA = "contextoctopus.native-release-signature/1"
OFFICIAL_ORIGINS = frozenset({"https://oc.enjoyapier.cloud"})
# Product trust material: the private half is held outside the repository on
# the controlled release machine.
PINNED_RELEASE_PUBLIC_KEY_B64 = "rpO/4qFr05C2WiIrf0uznnhW2jDxe2r2rEqXHGzrZVo="
_MAX_METADATA_BYTES = 64 * 1024
_SEMVER = re.compile(
    r"(?P<major>0|[1-9][0-9]*)\."
    r"(?P<minor>0|[1-9][0-9]*)\."
    r"(?P<patch>0|[1-9][0-9]*)"
    r"(?:-(?P<prerelease>[0-9A-Za-z]+(?:\.[0-9A-Za-z]+)*))?"
)


class ReleaseError(RuntimeError):
    """A release is malformed, untrusted, or could not be retrieved."""


def _parse_semver(value: str) -> tuple[tuple[int, int, int], tuple[str, ...] | None] | None:
    """Return the comparable parts of the release host's SemVer subset."""
    match = _SEMVER.fullmatch(value)
    if match is None:
        return None
    prerelease = match.group("prerelease")
    return ((int(match.group("major")), int(match.group("minor")), int(match.group("patch"))),
            tuple(prerelease.split(".")) if prerelease is not None else None)


def _compare_semver(left: str, right: str) -> int:
    """Compare two validated SemVer values, returning -1, 0 or 1."""
    left_parts = _parse_semver(left)
    right_parts = _parse_semver(right)
    if left_parts is None or right_parts is None:
        raise ValueError("invalid semantic version")
    if left_parts[0] != right_parts[0]:
        return -1 if left_parts[0] < right_parts[0] else 1
    left_pre, right_pre = left_parts[1], right_parts[1]
    if left_pre is None or right_pre is None:
        if left_pre is right_pre:
            return 0
        return 1 if left_pre is None else -1
    for left_identifier, right_identifier in zip(left_pre, right_pre):
        if left_identifier == right_identifier:
            continue
        left_numeric = left_identifier.isdigit()
        right_numeric = right_identifier.isdigit()
        if left_numeric and right_numeric:
            return -1 if int(left_identifier) < int(right_identifier) else 1
        if left_numeric != right_numeric:
            return -1 if left_numeric else 1
        return -1 if left_identifier < right_identifier else 1
    if len(left_pre) == len(right_pre):
        return 0
    return -1 if len(left_pre) < len(right_pre) else 1


def _release_version(release_id: str | None) -> str | None:
    """Extract SemVer from ``<semver>-<12 hex revision>`` when well formed."""
    if not release_id:
        return None
    try:
        version, revision = release_id.rsplit("-", 1)
    except ValueError:
        return None
    return version if re.fullmatch(r"[0-9a-f]{12}", revision) and _parse_semver(version) else None


def _message(manifest_sha256: str) -> bytes:
    return f"ContextOctopus native release signature v1\n{manifest_sha256}\n".encode("ascii")


def current_platform() -> str:
    machine = host_platform.machine().lower()
    architecture = {"x86_64": "x86_64", "amd64": "x86_64", "aarch64": "arm64", "arm64": "arm64"}.get(machine)
    if not sys.platform.startswith("linux") or architecture is None:
        raise ReleaseError("runtime releases exist for Linux x86_64 and arm64 servers")
    return f"linux-{architecture}"


# --------------------------------------------------------------------------
# Build side


def package_runtime(bundle: Path, platform: str, version: str, output: Path) -> Path:
    """Write the deterministic ``oc-runtime-<version>-<platform>.tar.xz``."""
    if platform not in PLATFORMS:
        raise ReleaseError("only Linux bundles are published as server releases")
    try:
        manifest = json.loads((bundle / "runtime.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ReleaseError("the bundle has no runtime manifest") from error
    if manifest.get("platform") != platform or not str(manifest.get("release_id", "")).startswith(version + "-"):
        raise ReleaseError("the bundle was built for another platform or version")
    for part in ("edge/caddy", "web/index.html", "python/bin/python3", "product", "envs/core"):
        if not (bundle / part).exists():
            raise ReleaseError(f"a server release needs {part} in the bundle")
    _require_protected(bundle, manifest)
    output.mkdir(parents=True, exist_ok=True)
    target = output / artifact_name(version, platform)
    partial = target.with_name(target.name + ".partial")
    root = bundle.resolve()
    regular_members: set[str] = set()
    with open(partial, "wb") as raw, lzma.LZMAFile(raw, mode="wb", format=lzma.FORMAT_XZ, preset=6) as zipped, \
            tarfile.open(fileobj=zipped, mode="w", format=tarfile.PAX_FORMAT) as archive:
        for path in sorted(root.rglob("*")):
            name = path.relative_to(root).as_posix()
            if path.is_symlink():
                link = os.readlink(path)
                if os.path.isabs(link) or root not in (path.parent / link).resolve().parents:
                    raise ReleaseError(f"bundle link leaves the bundle: {name}")
            info = archive.gettarinfo(str(path), arcname=name)
            info.uid = info.gid = 0
            info.uname = info.gname = ""
            info.mtime = 0
            info.mode = (0o755 if info.isdir() or info.mode & 0o100 else 0o644)
            if info.isreg():
                with open(path, "rb") as stream:
                    archive.addfile(info, stream)
                regular_members.add(name)
            elif info.islnk():
                # uv installs from its cache with hard links.  TarFile records
                # the second environment's copy as a hard-link entry, not as
                # a regular file.  Keep that space-efficient representation,
                # but only when it points to a regular member we already put
                # in this archive; an arbitrary or forward link is refused.
                if info.linkname not in regular_members:
                    raise ReleaseError(f"bundle hard link has no archived target: {name}")
                archive.addfile(info)
            elif info.isdir() or info.issym():
                archive.addfile(info)
            else:
                raise ReleaseError(f"unsupported bundle member: {name}")
    os.replace(partial, target)
    return target


def _require_protected(bundle: Path, manifest: dict[str, Any]) -> None:
    """A release never ships Python source (deployment/native/protect.py)."""
    library = (manifest.get("protection") or {}).get("library")
    if not isinstance(library, dict) or library.get("file") not in {"_oc_native.so", "_oc_native.pyd"}:
        raise ReleaseError("a release bundle must be built protected; this one ships Python sources")
    try:
        receipt = json.loads((bundle / "product" / "product-protection.json").read_text(encoding="utf-8"))
        digest = sha256_file(bundle / "product" / library["file"])
    except (OSError, ValueError) as error:
        raise ReleaseError("the protected product is incomplete") from error
    if not isinstance(receipt, dict) or (receipt.get("library") or {}).get("sha256") != digest \
            or library.get("sha256") != digest:
        raise ReleaseError("the native product library does not match its protection receipt")
    for root in (bundle / "product", bundle / "facade"):
        for path in root.rglob("*"):
            if path.suffix.lower() in {".py", ".pyi", ".pyx", ".pxd", ".c", ".cc",
                                       ".cpp", ".cxx", ".h", ".hpp", ".o", ".obj"}:
                raise ReleaseError(f"source in a release bundle: {path.relative_to(bundle).as_posix()}")


def _load_private_key(path: Path):
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    info = path.lstat()
    if not path.is_file() or path.is_symlink() or info.st_mode & 0o077 or info.st_uid != os.geteuid():
        raise ReleaseError("the release key must be an owner-only regular file")
    key = serialization.load_pem_private_key(path.read_bytes(), password=None)
    if not isinstance(key, Ed25519PrivateKey):
        raise ReleaseError("the release key is not Ed25519")
    return key


def sign_release(directory: Path, *, version: str, source_revision: str, private_key: Path,
                 expected_public_key_b64: str = PINNED_RELEASE_PUBLIC_KEY_B64,
                 created_at: str | None = None) -> dict[str, Any]:
    """Write ``release.json`` for the packaged artifacts and sign it."""
    from cryptography.hazmat.primitives import serialization

    release_ids = set()
    artifacts = {}
    for platform in PLATFORMS:
        path = directory / artifact_name(version, platform)
        if not path.is_file():
            raise ReleaseError(f"missing packaged runtime for {platform}")
        with tarfile.open(path) as archive:
            release_ids.add(json.loads(archive.extractfile("runtime.json").read())["release_id"])
        artifacts[platform] = {"file": path.name, "size": path.stat().st_size, "sha256": sha256_file(path)}
    if len(release_ids) != 1:
        raise ReleaseError("the platform bundles were built from different sources")
    manifest = {
        "schema": MANIFEST_SCHEMA,
        "version": version,
        "release_id": release_ids.pop(),
        "source_revision": source_revision,
        "created_at": created_at or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "artifacts": artifacts,
    }
    raw = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
    try:
        parse_manifest(raw)
    except ReleaseHostError as error:
        raise ReleaseError(str(error)) from error
    key = _load_private_key(private_key)
    public = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    if base64.b64encode(public).decode() != expected_public_key_b64:
        raise ReleaseError("the release key does not match the pinned public key")
    digest = hashlib.sha256(raw).hexdigest()
    signature = {
        "schema": SIGNATURE_SCHEMA,
        "algorithm": "ed25519",
        "key_id": "sha256:" + hashlib.sha256(public).hexdigest(),
        "manifest_sha256": digest,
        "signature": base64.b64encode(key.sign(_message(digest))).decode("ascii"),
    }
    (directory / MANIFEST_NAME).write_bytes(raw)
    (directory / SIGNATURE_NAME).write_text(json.dumps(signature, sort_keys=True) + "\n", encoding="utf-8")
    verify_manifest(raw, (directory / SIGNATURE_NAME).read_bytes(), public_key_b64=expected_public_key_b64)
    return manifest


def verify_manifest(manifest: bytes, signature: bytes, *,
                    public_key_b64: str = PINNED_RELEASE_PUBLIC_KEY_B64) -> dict[str, Any]:
    """Return the manifest only when the pinned release key signed these bytes."""
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    try:
        document = json.loads(signature[:_MAX_METADATA_BYTES])
        public = base64.b64decode(public_key_b64)
        digest = hashlib.sha256(manifest).hexdigest()
        if (not isinstance(document, dict)
                or set(document) != {"schema", "algorithm", "key_id", "manifest_sha256", "signature"}
                or document["schema"] != SIGNATURE_SCHEMA or document["algorithm"] != "ed25519"
                or document["key_id"] != "sha256:" + hashlib.sha256(public).hexdigest()
                or document["manifest_sha256"] != digest):
            raise ReleaseError("the release signature does not describe this release")
        Ed25519PublicKey.from_public_bytes(public).verify(
            base64.b64decode(document["signature"], validate=True), _message(digest))
        return parse_manifest(manifest)
    except (ValueError, TypeError, KeyError, InvalidSignature, ReleaseHostError) as error:
        raise ReleaseError("the release is not signed by the OC release key") from error


# --------------------------------------------------------------------------
# Website inputs

_BOOTSTRAP = r'''#!/usr/bin/env bash
# OC private-cloud installer · @@VERSION@@
# Installs the same OC runtime the desktop application ships, as a systemd
# service on this Linux server.  No container engine, domain or certificate setup.
set -Eeuo pipefail
umask 022
die() { printf 'OC 安装：%s\n' "$*" >&2; exit 1; }
[[ "$(uname -s)" == Linux ]] || die "这个安装脚本用于 Linux 服务器。Windows 和 Mac 请下载桌面应用。"
(( EUID == 0 )) || die "请用 sudo 运行：curl -fsSL @@ORIGIN@@/install.sh | sudo bash"
case "$(uname -m)" in
  x86_64|amd64) file='@@FILE_X86_64@@'; sha='@@SHA_X86_64@@'; size='@@SIZE_X86_64@@' ;;
  aarch64|arm64) file='@@FILE_ARM64@@'; sha='@@SHA_ARM64@@'; size='@@SIZE_ARM64@@' ;;
  *) die "仅支持 x86_64 和 arm64 处理器。" ;;
esac
for command in curl sha256sum tar xz systemctl runuser useradd; do
  command -v "$command" >/dev/null 2>&1 || die "缺少系统命令 $command。"
done
root=/opt/contextoctopus
runtime="$root/runtime/@@RELEASE_ID@@"
if [[ ! -f "$runtime/runtime.json" ]]; then
  install -d -m 0755 "$root" "$root/runtime" "$root/downloads"
  archive="$root/downloads/$file"
  size_mb=$(( (size + 1048575) / 1048576 ))
  if [[ -f "$archive.partial" ]] && (( $(stat -c %s "$archive.partial") > size )); then
    rm -f -- "$archive.partial"
  fi
  printf 'OC 安装：正在下载运行组件（@@VERSION@@，约 %sMB）…\n' "$size_mb" >&2
  curl --fail --show-error --progress-bar --proto '=https' --tlsv1.2 --max-filesize "$size" \
    --retry 5 --retry-delay 2 --retry-connrefused --continue-at - \
    --output "$archive.partial" "@@BASE@@/$file" || \
    die "下载失败；已保留进度，请检查网络后重试。"
  if [[ "$(stat -c %s "$archive.partial")" != "$size" ]]; then
    rm -f -- "$archive.partial"
    die "下载的文件大小不对，请重试。"
  fi
  if ! printf '%s  %s\n' "$sha" "$archive.partial" | sha256sum --check --status -; then
    rm -f -- "$archive.partial"
    die "下载的文件校验失败，请重试。"
  fi
  rm -rf -- "$runtime.partial"
  mkdir -- "$runtime.partial"
  tar -xJf "$archive.partial" -C "$runtime.partial" --no-same-owner
  mv -- "$runtime.partial" "$runtime"
  rm -f -- "$archive.partial"
fi
export OC_NATIVE_RUNTIME="$runtime" PYTHONPATH="$runtime/product:$runtime/envs/core" \
  PYTHONNOUSERSITE=1 PYTHONSAFEPATH=1 PYTHONDONTWRITEBYTECODE=1 PYTHONUTF8=1
cd /
exec "$runtime/python/bin/python3" -s -m deployment.native.server install --runtime "$runtime" "$@"
'''


def render_bootstrap(receipt: dict[str, Any], origin: str) -> bytes:
    """Bind ``install.sh`` to the exact published bytes of one release."""
    if origin not in OFFICIAL_ORIGINS:
        raise ReleaseError("the installer must be served from an approved official origin")
    artifacts = receipt["artifacts"]
    base = receipt["manifest_url"].rsplit("/", 1)[0]
    substitutions = {"@@VERSION@@": receipt["version"], "@@RELEASE_ID@@": receipt["release_id"],
                     "@@ORIGIN@@": origin, "@@BASE@@": base}
    for platform, token in (("linux-x86_64", "X86_64"), ("linux-arm64", "ARM64")):
        row = artifacts[platform]
        if not row["url"].startswith(base + "/") or not re.fullmatch(r"[0-9a-f]{64}", row["sha256"]):
            raise ReleaseError("the publication receipt is inconsistent")
        substitutions.update({f"@@FILE_{token}@@": row["url"].rsplit("/", 1)[1],
                              f"@@SHA_{token}@@": row["sha256"], f"@@SIZE_{token}@@": str(row["size"])})
    script = _BOOTSTRAP
    for token, value in substitutions.items():
        if not re.fullmatch(r"[A-Za-z0-9:/._+-]+", value):
            raise ReleaseError("the publication receipt contains an unsafe value")
        script = script.replace(token, value)
    if "@@" in script:
        raise ReleaseError("the installer template has an unbound value")
    return script.encode("utf-8")


def prepare_website(receipt_path: Path, verification_path: Path, destination: Path, *,
                    origin: str = "https://oc.enjoyapier.cloud") -> dict[str, Any]:
    """Create the official site's Linux entry from a publicly verified release."""
    receipt = json.loads(receipt_path.read_bytes())
    verification = json.loads(verification_path.read_bytes())
    if (verification.get("ok") is not True or verification.get("release_id") != receipt.get("release_id")
            or verification.get("artifact_count") != 4):
        raise ReleaseError("the release has not passed public verification")
    if destination.exists() or destination.is_symlink() or not destination.is_absolute():
        raise ReleaseError("the website destination must be an absent absolute path")
    script = render_bootstrap(receipt, origin)
    catalog = {
        "schema": CATALOG_SCHEMA,
        "status": "available",
        "reason": None,
        "version": receipt["version"],
        "release_id": receipt["release_id"],
        "official_origin": origin,
        "command": f"curl -fsSL {origin}/install.sh | sudo bash",
        "manifest": {"url": receipt["manifest_url"], "sha256": receipt["manifest_sha256"]},
        "signature": {"url": receipt["signature_url"]},
        "runtime": receipt["artifacts"],
        "bootstrap": {"sha256": hashlib.sha256(script).hexdigest(), "size": len(script)},
    }
    staging = destination.with_name(f".{destination.name}.partial")
    shutil.rmtree(staging, ignore_errors=True)
    staging.mkdir(parents=True)
    (staging / "install.sh").write_bytes(script)
    (staging / "catalog.json").write_text(json.dumps(catalog, indent=2) + "\n", encoding="utf-8")
    (staging / "verification.json").write_text(json.dumps(verification, indent=2) + "\n", encoding="utf-8")
    os.rename(staging, destination)
    return catalog


# --------------------------------------------------------------------------
# Server side: update


def _download_bytes(url: str, limit: int, sink: Any) -> int:
    if not url.startswith("https://"):
        raise ReleaseError("release files are only retrieved over HTTPS")
    for attempt in range(3):
        try:
            with urllib.request.urlopen(url, timeout=120) as response:  # noqa: S310 - https only
                size = 0
                chunks: list[bytes] = []
                for chunk in iter(lambda: response.read(1024 * 1024), b""):
                    size += len(chunk)
                    if size > limit:
                        raise ReleaseError("a release file is larger than declared")
                    chunks.append(chunk)
                sink(b"".join(chunks))
                return size
        except (OSError, urllib.error.URLError) as error:
            if attempt == 2:
                raise ReleaseError("暂时无法从官方下载更新，请稍后重试。") from error
            time.sleep(2)
    raise AssertionError("download retry loop did not return")


def _download_with_curl(curl: str, url: str, expected_size: int, partial: Path,
                        progress: Any, retries: int, sleep: Any, notify: Any,
                        socket_timeout: float) -> int:
    """Use the installer-required curl for HTTP/2 and resumable archive delivery."""
    failures = 0
    current = partial.stat().st_size if partial.is_file() else 0
    while current < expected_size:
        started_at = current
        command = [
            curl,
            "--fail",
            "--silent",
            "--show-error",
            "--proto", "=https",
            "--tlsv1.2",
            "--connect-timeout", "30",
            "--speed-limit", "1",
            "--speed-time", str(max(1, int(socket_timeout))),
            "--max-filesize", str(expected_size),
            "--output", str(partial),
            "--write-out", "%{http_code}",
        ]
        if current:
            command.extend(("--continue-at", "-"))
        command.extend(("--", url))
        try:
            process = subprocess.Popen(command, stdout=subprocess.PIPE,
                                       stderr=subprocess.PIPE, text=True)
        except OSError:
            # A broken optional accelerator must not make updates less available.
            return -1
        while process.poll() is None:
            try:
                process.wait(timeout=0.25)
            except subprocess.TimeoutExpired:
                received = partial.stat().st_size if partial.is_file() else 0
                if received > expected_size:
                    process.terminate()
                    process.wait(timeout=5)
                    partial.unlink(missing_ok=True)
                    raise ReleaseError("a release file is larger than declared")
                if progress is not None and received != current:
                    current = received
                    progress(current, expected_size)
        output, _ = process.communicate()
        status = output.strip()
        received = partial.stat().st_size if partial.is_file() else 0
        if received > expected_size:
            partial.unlink(missing_ok=True)
            raise ReleaseError("a release file is larger than declared")
        expected_status = "206" if started_at else "200"
        if process.returncode == 0 and status == expected_status and received == expected_size:
            if progress is not None and received != current:
                progress(received, expected_size)
            return received
        if process.returncode == 0 and status != expected_status:
            # Do not retain a redirect or another unexpected HTTP response as
            # though it were immutable release bytes.
            with open(partial, "r+b") as stream:
                stream.truncate(started_at)
            received = started_at
        # curl uses exit 33 when a server ignores a requested range. Restarting
        # is safe; the signed size and digest still decide whether bytes are used.
        if process.returncode == 33 and current:
            partial.unlink(missing_ok=True)
            received = 0
            if progress is not None:
                progress(0, expected_size)
        failures += 1
        if failures > retries:
            raise ReleaseError("暂时无法从官方下载更新；已保留下载进度，请稍后重试。")
        current = received
        if notify is not None:
            notify("retry", current, expected_size, failures)
        sleep(2)
    return current


def _download(url: str, expected_size: int, partial: Path, progress: Any = None, *,
              open_url: Any = urllib.request.urlopen, retries: int = 5,
              sleep: Any = time.sleep, notify: Any = None,
              socket_timeout: float = 45.0) -> int:
    """Download immutable bytes into *partial*, resuming verified-size progress.

    A server that ignores ``Range`` is handled safely by restarting the local
    file.  Transient failures keep the bytes already written and the next
    attempt requests only the remainder.  Integrity is still decided by the
    signed size and SHA-256 in :func:`fetch_runtime`, never by transport state.
    """
    if not url.startswith("https://"):
        raise ReleaseError("release files are only retrieved over HTTPS")
    partial.parent.mkdir(parents=True, exist_ok=True)
    current = partial.stat().st_size if partial.is_file() and not partial.is_symlink() else 0
    if current > expected_size or partial.is_symlink():
        partial.unlink(missing_ok=True)
        current = 0
    if progress is not None:
        progress(current, expected_size)
    if current == expected_size:
        return current

    # The Linux installer already requires curl. Prefer it for the large archive:
    # unlike urllib it negotiates HTTP/2 on the official edge, while Range resume
    # and the signed size/SHA checks below preserve the same trust boundary.
    if open_url is urllib.request.urlopen and (curl := shutil.which("curl")) is not None:
        accelerated = _download_with_curl(curl, url, expected_size, partial, progress,
                                          retries, sleep, notify, socket_timeout)
        if accelerated >= 0:
            return accelerated
        current = partial.stat().st_size if partial.is_file() else 0

    failures = 0
    while current < expected_size:
        headers = {"Range": f"bytes={current}-"} if current else {}
        request = urllib.request.Request(url, headers=headers, method="GET")
        try:
            with open_url(request, timeout=socket_timeout) as response:  # noqa: S310 - https only
                status = getattr(response, "status", None) or response.getcode()
                if current and status == 200:
                    # The origin does not support ranges.  A complete restart
                    # is slower but safe and avoids appending duplicate bytes.
                    partial.unlink(missing_ok=True)
                    current = 0
                elif status == 206:
                    value = str(response.headers.get("Content-Range") or "")
                    match = re.fullmatch(r"bytes ([0-9]+)-([0-9]+)/([0-9]+)", value)
                    if (match is None or int(match.group(1)) != current
                            or int(match.group(2)) >= expected_size
                            or int(match.group(3)) != expected_size):
                        raise ReleaseError("the release server returned an invalid byte range")
                elif status != 200:
                    raise ReleaseError(f"the release server returned HTTP {status}")
                mode = "ab" if current else "wb"
                with open(partial, mode) as stream:
                    for chunk in iter(lambda: response.read(256 * 1024), b""):
                        current += len(chunk)
                        if current > expected_size:
                            stream.close()
                            partial.unlink(missing_ok=True)
                            raise ReleaseError("a release file is larger than declared")
                        stream.write(chunk)
                        if progress is not None:
                            progress(current, expected_size)
            if current == expected_size:
                return current
            raise OSError("the release response ended before its declared size")
        except ReleaseError:
            raise
        except urllib.error.HTTPError as error:
            if error.code not in {408, 425, 429, 500, 502, 503, 504}:
                raise ReleaseError(f"the release server returned HTTP {error.code}") from error
            failures += 1
            if failures > retries:
                raise ReleaseError("暂时无法从官方下载更新；已保留下载进度，请稍后重试。") from error
            current = partial.stat().st_size if partial.is_file() else 0
            if notify is not None:
                notify("retry", current, expected_size, failures)
            sleep(2)
        except (OSError, urllib.error.URLError) as error:
            failures += 1
            if failures > retries:
                raise ReleaseError("暂时无法从官方下载更新；已保留下载进度，请稍后重试。") from error
            current = partial.stat().st_size if partial.is_file() else 0
            if notify is not None:
                notify("retry", current, expected_size, failures)
            sleep(2)
    return current


def fetch_runtime(origin: str, runtimes: Path, *, current_release_id: str | None = None,
                  public_key_b64: str = PINNED_RELEASE_PUBLIC_KEY_B64,
                  download: Any = None, platform: str | None = None,
                  progress: Any = None, status: Any = None) -> dict[str, Any]:
    """Download and verify the current release; return where it was unpacked."""
    metadata_download = download or _download_bytes

    def _bytes(url: str) -> bytes:
        chunks: list[bytes] = []
        metadata_download(url, _MAX_METADATA_BYTES, chunks.append)
        return b"".join(chunks)

    try:
        catalog = json.loads(_bytes(origin.rstrip("/") + "/server/catalog.json"))
    except ValueError as error:
        raise ReleaseError("官方的更新信息格式不正确。") from error
    if not isinstance(catalog, dict) or catalog.get("schema") != CATALOG_SCHEMA \
            or catalog.get("status") != "available":
        raise ReleaseError("官方当前没有可用的版本。")
    manifest = verify_manifest(_bytes(catalog["manifest"]["url"]), _bytes(catalog["signature"]["url"]),
                               public_key_b64=public_key_b64)
    release_id = manifest["release_id"]
    current_version = _release_version(current_release_id)
    offered_version = _parse_semver(manifest["version"])
    # An immutable catalog may briefly lag a privately staged center, and an
    # operator may intentionally keep a newer version than the public offer.
    # Automatic updates are monotonic: an older or same-version publication
    # must never switch that center backwards (including to another build of
    # the same semantic version).
    if (current_version is not None and offered_version is not None
            and _compare_semver(manifest["version"], current_version) <= 0):
        current_target = runtimes / str(current_release_id)
        return {"release_id": current_release_id, "runtime": str(current_target), "current": True}
    target = runtimes / release_id
    if release_id == current_release_id or (target / "runtime.json").is_file():
        return {"release_id": release_id, "runtime": str(target),
                "current": release_id == current_release_id}
    row = manifest["artifacts"][platform or current_platform()]
    base = catalog["manifest"]["url"].rsplit("/", 1)[0]
    runtimes.mkdir(parents=True, exist_ok=True)
    archive = runtimes / f".{row['file']}.partial"
    if download is None:
        if status is None:
            size = _download(f"{base}/{row['file']}", row["size"], archive, progress)
        else:
            size = _download(f"{base}/{row['file']}", row["size"], archive, progress,
                             notify=status)
    else:
        with open(archive, "wb") as stream:
            size = download(f"{base}/{row['file']}", row["size"],
                            lambda chunk: stream.write(chunk))
    digest = hashlib.sha256()
    with open(archive, "rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    if size != row["size"] or digest.hexdigest() != row["sha256"]:
        archive.unlink(missing_ok=True)
        raise ReleaseError("下载的更新与官方签名的内容不一致，已放弃。")
    partial = runtimes / f".{release_id}.partial"
    try:
        shutil.rmtree(partial, ignore_errors=True)
        partial.mkdir()
        with tarfile.open(archive) as bundle:
            bundle.extractall(partial, filter="tar")
        os.rename(partial, target)
    except (OSError, tarfile.TarError) as error:
        shutil.rmtree(partial, ignore_errors=True)
        raise ReleaseError("下载的更新无法安全解包，已放弃。") from error
    else:
        archive.unlink(missing_ok=True)
    return {"release_id": release_id, "runtime": str(target), "current": False}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    package = commands.add_parser("package")
    package.add_argument("--bundle", type=Path, required=True)
    package.add_argument("--platform", choices=PLATFORMS, required=True)
    package.add_argument("--version", required=True)
    package.add_argument("--output", type=Path, required=True)
    sign = commands.add_parser("sign")
    sign.add_argument("--release-dir", type=Path, required=True)
    sign.add_argument("--version", required=True)
    sign.add_argument("--source-revision", required=True)
    sign.add_argument("--private-key", type=Path, required=True)
    website = commands.add_parser("website")
    website.add_argument("--receipt", type=Path, required=True)
    website.add_argument("--verification", type=Path, required=True)
    website.add_argument("--destination", type=Path, required=True)
    website.add_argument("--official-origin", default="https://oc.enjoyapier.cloud")
    args = parser.parse_args(argv)
    try:
        if args.command == "package":
            result: Any = {"artifact": str(package_runtime(args.bundle.resolve(), args.platform,
                                                           args.version, args.output.resolve()))}
        elif args.command == "sign":
            result = sign_release(args.release_dir.resolve(), version=args.version,
                                  source_revision=args.source_revision,
                                  private_key=args.private_key.resolve())
        else:
            result = prepare_website(args.receipt.resolve(), args.verification.resolve(),
                                     args.destination.resolve(), origin=args.official_origin)
    except (ReleaseError, ReleaseHostError, OSError, KeyError, ValueError) as error:
        print(json.dumps({"ok": False, "reason": str(error)}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
