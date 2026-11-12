#!/usr/bin/env python3
"""Seal and verify native OC Autopilot artifacts for official-site publication."""

from __future__ import annotations

import argparse
import base64
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tarfile
from typing import Any

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from deployment.official.autopilot_bundle import (
    SUPPORTED_PLATFORMS,
    AutopilotBundleError,
    artifact_name,
    inspect_archive,
)

SCHEMA = "oc.autopilot-native-publication/2"
SIGNATURE_NAME = "release.json.sig"
MANIFEST_NAME = "release.json"
INSTALLER_NAME = "install.sh"
PINNED_PUBLIC_KEY_B64 = "rpO/4qFr05C2WiIrf0uznnhW2jDxe2r2rEqXHGzrZVo="
VERSION = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+(?:-[0-9A-Za-z]+(?:\.[0-9A-Za-z]+)*)?")
REVISION = re.compile(r"[0-9a-f]{40}")
DIGEST = re.compile(r"[0-9a-f]{64}")
MAX_ARCHIVE = 768 * 1024 * 1024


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
    if (not path.is_file() or path.is_symlink() or info.st_nlink != 1
            or info.st_size <= 0 or info.st_size > maximum):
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


def _artifact_row(path: Path, version: str, platform: str, revision: str) -> tuple[dict, dict]:
    _regular(path, MAX_ARCHIVE)
    runtime = inspect_archive(path)
    if (runtime.get("version") != version or runtime.get("platform") != platform
            or runtime.get("source_revision") != revision):
        raise AutopilotReleaseError("native artifact identity differs from the publication")
    protection = runtime.get("protection") or {}
    coverage = protection.get("coverage") or {}
    library = protection.get("library") or {}
    python = runtime.get("python") or {}
    row = {
        "file": path.name,
        "size": path.stat().st_size,
        "sha256": sha256(path),
        "python_archive_sha256": python.get("archive_sha256"),
        "protection": {
            "library_sha256": library.get("sha256"),
            "native_modules": coverage.get("native_modules"),
            "interpreted_modules": coverage.get("interpreted_modules"),
            "interpreted_line_share": coverage.get("interpreted_line_share"),
            "proprietary_native": True,
        },
    }
    if (not DIGEST.fullmatch(str(row["python_archive_sha256"] or ""))
            or not DIGEST.fullmatch(str(row["protection"]["library_sha256"] or ""))
            or not isinstance(row["protection"]["native_modules"], int)
            or row["protection"]["native_modules"] <= 0
            or not isinstance(row["protection"]["interpreted_modules"], int)
            or not isinstance(row["protection"]["interpreted_line_share"], (float, int))
            or float(row["protection"]["interpreted_line_share"]) > 0.17):
        raise AutopilotReleaseError("native artifact protection summary is invalid")
    return row, runtime


def parse(raw: bytes) -> dict[str, Any]:
    if len(raw) > 128 * 1024:
        raise AutopilotReleaseError("Autopilot publication manifest is too large")
    try:
        value = json.loads(raw)
    except ValueError as error:
        raise AutopilotReleaseError("Autopilot publication manifest is not JSON") from error
    if (not isinstance(value, dict) or set(value) != {
            "schema", "version", "source_revision", "created_at", "artifacts", "engine",
    } or value.get("schema") != SCHEMA
            or not VERSION.fullmatch(str(value.get("version") or ""))
            or not REVISION.fullmatch(str(value.get("source_revision") or ""))):
        raise AutopilotReleaseError("Autopilot publication manifest shape is invalid")
    artifacts = value.get("artifacts")
    if not isinstance(artifacts, dict) or set(artifacts) != set(SUPPORTED_PLATFORMS):
        raise AutopilotReleaseError("Autopilot platform matrix is incomplete")
    for platform, row in artifacts.items():
        if (not isinstance(row, dict) or set(row) != {
                "file", "size", "sha256", "python_archive_sha256", "protection",
        } or row.get("file") != artifact_name(value["version"], platform)
                or not isinstance(row.get("size"), int) or not 0 < row["size"] <= MAX_ARCHIVE
                or not DIGEST.fullmatch(str(row.get("sha256") or ""))
                or not DIGEST.fullmatch(str(row.get("python_archive_sha256") or ""))):
            raise AutopilotReleaseError(f"Autopilot artifact descriptor is invalid: {platform}")
        protection = row.get("protection")
        if (not isinstance(protection, dict) or set(protection) != {
                "library_sha256", "native_modules", "interpreted_modules",
                "interpreted_line_share", "proprietary_native",
        } or not DIGEST.fullmatch(str(protection.get("library_sha256") or ""))
                or not isinstance(protection.get("native_modules"), int)
                or protection["native_modules"] <= 0
                or not isinstance(protection.get("interpreted_modules"), int)
                or not isinstance(protection.get("interpreted_line_share"), (float, int))
                or float(protection["interpreted_line_share"]) > 0.17
                or protection.get("proprietary_native") is not True):
            raise AutopilotReleaseError(f"Autopilot protection descriptor is invalid: {platform}")
    engine = value.get("engine")
    if (not isinstance(engine, dict) or set(engine) != {"commit", "version", "patches"}
            or not REVISION.fullmatch(str(engine.get("commit") or ""))
            or not isinstance(engine.get("version"), str)
            or not isinstance(engine.get("patches"), list)
            or not all(isinstance(item, str) for item in engine["patches"])):
        raise AutopilotReleaseError("Autopilot engine descriptor is invalid")
    return value


_INSTALLER = r'''#!/usr/bin/env bash
# OC Autopilot native installer · @@VERSION@@
# Self-contained user install: no Docker, system Python, PyPI, GitHub or GHCR.
set -Eeuo pipefail
umask 077
die() { printf 'OC 自动驾驶安装：%s\n' "$*" >&2; exit 1; }
[[ "$(uname -s)" == Linux ]] || die "当前发布仅支持 Linux；macOS 包尚未通过机器码验收。"
case "$(uname -m)" in
  x86_64|amd64) platform=linux-x86_64; file='@@FILE_X86_64@@'; sha='@@SHA_X86_64@@'; size='@@SIZE_X86_64@@' ;;
  aarch64|arm64) platform=linux-arm64; file='@@FILE_ARM64@@'; sha='@@SHA_ARM64@@'; size='@@SIZE_ARM64@@' ;;
  *) die "仅支持 Linux x86_64 和 arm64。" ;;
esac
service_was_running=0
if command -v systemctl >/dev/null 2>&1 && systemctl --user is-active --quiet oc-autopilot.service; then
  service_was_running=1
fi
base="${OC_AUTOPILOT_DOWNLOAD:-https://oc.enjoyapier.cloud/autopilot}"
home="${OC_AUTOPILOT_INSTALL_DIR:-$HOME/.local/share/oc-autopilot}"
bin="${OC_AUTOPILOT_BIN_DIR:-$HOME/.local/bin}"
from=''; oc_url=''; token=''
while (( $# )); do
  case "$1" in
    --from) [[ $# -ge 2 ]] || die "--from 缺少文件"; from=$2; shift 2 ;;
    --from=*) from=${1#--from=}; shift ;;
    --oc) [[ $# -ge 2 ]] || die "--oc 缺少地址"; oc_url=$2; shift 2 ;;
    --token) [[ $# -ge 2 ]] || die "--token 缺少一次性安装码"; token=$2; shift 2 ;;
    *) die "未知参数：$1" ;;
  esac
done
for command in sha256sum tar xz; do command -v "$command" >/dev/null || die "缺少系统命令 $command"; done
work=$(mktemp -d) || die "无法创建临时目录"
cleanup() { find "$work" -mindepth 1 -delete 2>/dev/null || true; rmdir "$work" 2>/dev/null || true; }
trap cleanup EXIT
if [[ -n "$from" ]]; then
  [[ -f "$from" && ! -L "$from" ]] || die "离线安装包不是普通文件：$from"
  archive=$from
else
  for command in curl openssl; do command -v "$command" >/dev/null || die "缺少系统命令 $command"; done
  cookie="$work/preview.cookies"
  if [[ -n "${OC_PREVIEW_ACCESS_CODE_FILE:-}" ]]; then
    [[ "$OC_PREVIEW_ACCESS_CODE_FILE" == /* && -f "$OC_PREVIEW_ACCESS_CODE_FILE" && ! -L "$OC_PREVIEW_ACCESS_CODE_FILE" ]] || \
      die "OC_PREVIEW_ACCESS_CODE_FILE 必须是绝对路径的普通文件"
    IFS= read -r preview_code < "$OC_PREVIEW_ACCESS_CODE_FILE" || true
  elif [[ -r /dev/tty ]]; then
    printf 'OC 自动驾驶：请输入官网内测码（输入不会显示）：' >/dev/tty
    IFS= read -r -s preview_code </dev/tty || die "未能读取内测码"
    printf '\n' >/dev/tty
  else
    die "当前内测需要内测码；请在交互式终端运行或设置 OC_PREVIEW_ACCESS_CODE_FILE"
  fi
  [[ "$preview_code" =~ ^[A-Za-z0-9-]{20,128}$ ]] || die "内测码格式不正确"
  printf '{"code":"%s"}' "$preview_code" | curl --fail --silent --show-error \
    --proto '=https' --tlsv1.2 --max-time 30 --cookie-jar "$cookie" \
    --header 'Content-Type: application/json' --data-binary @- \
    "${base%/autopilot}/api/preview/access" >/dev/null || die "官网内测码未通过验证"
  unset preview_code
  grep -Fq oc_preview_access "$cookie" || die "官网没有签发下载凭证"
  curl --fail --silent --show-error --proto '=https' --tlsv1.2 --cookie "$cookie" \
    -o "$work/release.json" "$base/release.json"
  curl --fail --silent --show-error --proto '=https' --tlsv1.2 --cookie "$cookie" \
    -o "$work/release.json.sig" "$base/release.json.sig"
  [[ "$(sha256sum "$work/release.json" | cut -d' ' -f1)" == '@@MANIFEST_SHA@@' ]] || \
    die "官方发布清单不是安装脚本绑定的版本"
  cat >"$work/release-public.pem" <<'PUBLIC_KEY'
-----BEGIN PUBLIC KEY-----
MCowBQYDK2VwAyEArpO/4qFr05C2WiIrf0uznnhW2jDxe2r2rEqXHGzrZVo=
-----END PUBLIC KEY-----
PUBLIC_KEY
  openssl pkeyutl -verify -pubin -inkey "$work/release-public.pem" -rawin \
    -in "$work/release.json" -sigfile "$work/release.json.sig" >/dev/null 2>&1 || \
    die "官方发布签名校验失败"
  archive="$work/$file"
  printf 'OC 自动驾驶：下载机器码运行包（@@VERSION@@，约 %sMB）…\n' "$(( (size + 1048575) / 1048576 ))" >&2
  curl --fail --show-error --progress-bar --proto '=https' --tlsv1.2 \
    --max-filesize "$size" --retry 5 --retry-delay 2 --retry-connrefused \
    --cookie "$cookie" -o "$archive" "$base/$file" || die "下载失败"
fi
[[ "$(stat -c %s "$archive")" == "$size" ]] || die "安装包大小不正确"
[[ "$(sha256sum "$archive" | cut -d' ' -f1)" == "$sha" ]] || die "安装包校验失败"
runtime="$home/runtime-@@VERSION@@-@@REVISION12@@-$platform"
partial="$runtime.partial"
[[ ! -e "$partial" && ! -L "$partial" ]] || { find "$partial" -mindepth 1 -delete; rmdir "$partial"; }
mkdir -p "$partial"
tar -xJf "$archive" -C "$partial" --no-same-owner || die "安装包无法解压"
"$partial/python/bin/python3" -s - "$partial" "$platform" '@@REVISION@@' <<'PY' || exit 1
import hashlib, json, pathlib, sys
root=pathlib.Path(sys.argv[1]); platform=sys.argv[2]; revision=sys.argv[3]
try:
    runtime=json.loads((root/'runtime.json').read_text())
    receipt=json.loads((root/'product/product-protection.json').read_text())
    library=root/'product'/receipt['library']['file']
except Exception as error:
    raise SystemExit(f'OC 自动驾驶安装：机器码收据不完整：{error}')
if runtime.get('schema')!='oc.autopilot-native-bundle/1' or runtime.get('platform')!=platform or runtime.get('source_revision')!=revision:
    raise SystemExit('OC 自动驾驶安装：运行包身份不正确')
digest=hashlib.sha256(library.read_bytes()).hexdigest()
if digest!=receipt.get('library',{}).get('sha256') or runtime.get('protection',{}).get('library')!=receipt.get('library'):
    raise SystemExit('OC 自动驾驶安装：机器码库与签名收据不一致')
bad={'.py','.pyi','.pyx','.pxd','.c','.cc','.cpp','.cxx','.h','.hpp','.o','.obj','.whl','.map'}
for path in (root/'product').rglob('*'):
    if path.is_file() and (path.suffix.lower() in bad or path.name.lower().endswith(('.tar.gz','.tar.xz','.tgz'))):
        raise SystemExit(f'OC 自动驾驶安装：产品源码泄漏：{path.relative_to(root)}')
modules=receipt.get('modules',{})
owned=[row for name,row in modules.items() if name.startswith('oc_autopilot/')]
if not owned or any(row.get('tier')!='native' for row in owned):
    raise SystemExit('OC 自动驾驶安装：产品层不是完整机器码')
PY
[[ ! -e "$runtime" && ! -L "$runtime" ]] || { find "$runtime" -mindepth 1 -delete; rmdir "$runtime"; }
mv "$partial" "$runtime"
mkdir -p "$home" "$bin"
ln -sfn "$runtime" "$home/current.next"
mv -Tf "$home/current.next" "$home/current"
ln -sfn "$home/current/bin/oc-autopilot" "$bin/oc-autopilot"
printf 'OC 自动驾驶 @@VERSION@@ 已安装（%s）：%s\n' "$platform" "$bin/oc-autopilot"
if [[ -n "$oc_url" || -n "$token" ]]; then
  [[ -n "$oc_url" && -n "$token" ]] || die "--oc 与 --token 必须一起提供"
  "$bin/oc-autopilot" connect "$oc_url" --token "$token" || die "机器注册失败；请获取新的单次安装码"
elif [[ "$service_was_running" == 1 ]]; then
  "$bin/oc-autopilot" service install >/dev/null || die "新版本已安装，但后台服务重启失败"
  printf '原有 OC 自动驾驶后台服务已切换到 @@VERSION@@。\n'
else
  printf '下一步：在中心 OC 的「自动驾驶」页面添加机器，再运行 oc-autopilot connect。\n'
fi
'''


def render_installer(manifest: dict, manifest_sha256: str) -> bytes:
    values = {
        "@@VERSION@@": manifest["version"],
        "@@REVISION@@": manifest["source_revision"],
        "@@REVISION12@@": manifest["source_revision"][:12],
        "@@MANIFEST_SHA@@": manifest_sha256,
    }
    for platform, token in (("linux-x86_64", "X86_64"), ("linux-arm64", "ARM64")):
        row = manifest["artifacts"][platform]
        values.update({f"@@FILE_{token}@@": row["file"], f"@@SHA_{token}@@": row["sha256"],
                       f"@@SIZE_{token}@@": str(row["size"])})
    script = _INSTALLER
    for token, value in values.items():
        if not re.fullmatch(r"[A-Za-z0-9._+-]+", value):
            raise AutopilotReleaseError("unsafe value in installer template")
        script = script.replace(token, value)
    if "@@" in script:
        raise AutopilotReleaseError("Autopilot installer has an unbound value")
    return script.encode("utf-8")


def _signed_manifest(directory: Path, public_key_b64: str) -> tuple[bytes, dict]:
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
    return raw, parse(raw)


def verify(directory: Path, *, public_key_b64: str = PINNED_PUBLIC_KEY_B64) -> dict[str, Any]:
    raw, value = _signed_manifest(directory, public_key_b64)
    expected = {MANIFEST_NAME, SIGNATURE_NAME, INSTALLER_NAME, "LATEST"}
    expected.update(row["file"] for row in value["artifacts"].values())
    actual = set()
    for path in directory.iterdir():
        if path.is_symlink() or not path.is_file() or path.stat().st_nlink != 1:
            raise AutopilotReleaseError(f"unsafe or extra publication entry: {path.name}")
        actual.add(path.name)
    if actual != expected:
        raise AutopilotReleaseError("Autopilot publication inventory is not exact")
    if (directory / "LATEST").read_text(encoding="utf-8") != value["version"] + "\n":
        raise AutopilotReleaseError("LATEST differs from the signed version")
    engines = []
    for platform, row in value["artifacts"].items():
        path = directory / row["file"]
        _regular(path, MAX_ARCHIVE)
        if path.stat().st_size != row["size"] or sha256(path) != row["sha256"]:
            raise AutopilotReleaseError(f"Autopilot artifact bytes differ: {platform}")
        rebuilt, runtime = _artifact_row(path, value["version"], platform, value["source_revision"])
        if rebuilt != row:
            raise AutopilotReleaseError(f"Autopilot artifact receipt differs: {platform}")
        engines.append(runtime["engine"])
    if any(engine != value["engine"] for engine in engines):
        raise AutopilotReleaseError("Autopilot engine pin differs between platforms")
    installer = directory / INSTALLER_NAME
    _regular(installer, 128 * 1024)
    expected_installer = render_installer(value, hashlib.sha256(raw).hexdigest())
    if installer.read_bytes() != expected_installer:
        raise AutopilotReleaseError("Autopilot installer is not derived from the signed artifacts")
    return value


def seal(directory: Path, source_revision: str, private_key: Path, *,
         public_key_b64: str = PINNED_PUBLIC_KEY_B64, created_at: str | None = None) -> dict[str, Any]:
    if not REVISION.fullmatch(source_revision):
        raise AutopilotReleaseError("source revision must be one full Git commit")
    version = None
    artifacts: dict[str, dict] = {}
    engines = []
    for platform in SUPPORTED_PLATFORMS:
        candidates = list(directory.glob(f"oc-autopilot-*-{platform}.tar.xz"))
        if len(candidates) != 1:
            raise AutopilotReleaseError(f"expected one native artifact for {platform}")
        runtime = inspect_archive(candidates[0])
        current = runtime.get("version")
        if version is None:
            version = current
        if current != version or not VERSION.fullmatch(str(current or "")):
            raise AutopilotReleaseError("platform artifacts have different versions")
        expected = artifact_name(version, platform)
        if candidates[0].name != expected:
            raise AutopilotReleaseError(f"native artifact filename is invalid: {platform}")
        row, runtime = _artifact_row(candidates[0], version, platform, source_revision)
        artifacts[platform] = row
        engines.append(runtime["engine"])
    if not engines or any(engine != engines[0] for engine in engines):
        raise AutopilotReleaseError("platform artifacts have different engine inputs")
    manifest = {
        "schema": SCHEMA,
        "version": version,
        "source_revision": source_revision,
        "created_at": created_at or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "artifacts": artifacts,
        "engine": engines[0],
    }
    raw = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
    parse(raw)
    key = _key(private_key, public_key_b64)
    (directory / MANIFEST_NAME).write_bytes(raw)
    (directory / SIGNATURE_NAME).write_bytes(key.sign(raw))
    (directory / "LATEST").write_text(version + "\n", encoding="utf-8")
    (directory / INSTALLER_NAME).write_bytes(render_installer(manifest, hashlib.sha256(raw).hexdigest()))
    os.chmod(directory / INSTALLER_NAME, 0o755)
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
    except (AutopilotReleaseError, AutopilotBundleError, OSError, tarfile.TarError, KeyError) as error:
        print(json.dumps({"ok": False, "reason": str(error)}))
        return 1
    print(json.dumps({"ok": True, "version": value["version"],
                      "source_revision": value["source_revision"]}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
