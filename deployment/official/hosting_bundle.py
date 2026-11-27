#!/usr/bin/env python3
"""Build and inspect the self-contained, native-protected hosting component.

One component per platform (Windows x64, macOS arm64, Linux x64/arm64). The
desktop client carries it in ``resources/hosting`` (frontend/client/host/
scripts/stage-hosting.cjs); a computer without a desktop installs the same
component from the signed archive. It holds a relocatable CPython, the
``oc_hosting`` package compiled to one native library (the component is
standard-library only, so there is no dependency environment), the Agent
directory (``oc_hosting/catalog.json``) and the pinned ACP adapters under
``adapters/``. A customer artifact never contains wheels or product source.
"""

from __future__ import annotations

import hashlib
import json
import lzma
import os
from pathlib import Path, PurePosixPath
import shutil
import stat
import sys
import tarfile
import tempfile
from datetime import datetime, timezone
import zipfile

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from deployment.native import build_bundle, protect
from hosting.packaging.build import build_wheels, hosting_version

REPO = Path(__file__).resolve().parents[2]
BUNDLE_SCHEMA = "oc.hosting-native-bundle/1"
SUPPORTED_PLATFORMS = ("windows-x86_64", "macos-arm64", "linux-x86_64", "linux-arm64")
ADAPTER_SCHEMA = "oc.hosting-adapter/1"
ADAPTER_PINS = REPO / "hosting" / "adapters.json"
FORBIDDEN_PRODUCT_SUFFIXES = frozenset({
    ".py", ".pyi", ".pyx", ".pxd", ".c", ".cc", ".cpp", ".cxx", ".h", ".hpp",
    ".o", ".obj", ".whl", ".map", ".zip",
})
FORBIDDEN_PRODUCT_NAMES = frozenset({"setup.py", "setup.cfg", "MANIFEST.in"})
PROTECTION_RULES = {
    "interpreted_import_roots": [],
    "interpreted": [],
    # The whole component is proprietary and must be native.
    "require_native": ["oc_hosting/**"],
    "max_interpreted_line_share": 0.0,
    "stamps": [],
}


class HostingBundleError(RuntimeError):
    """The runtime cannot satisfy the protected customer-artifact contract."""


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _safe_wheel_member(info: zipfile.ZipInfo) -> PurePosixPath:
    name = PurePosixPath(info.filename)
    mode = info.external_attr >> 16
    kind = stat.S_IFMT(mode)
    if (not name.parts or name.is_absolute() or ".." in name.parts
            or stat.S_ISLNK(mode) or kind not in {0, stat.S_IFREG, stat.S_IFDIR}):
        raise HostingBundleError(f"unsafe internal wheel member: {info.filename}")
    return name


def stage_product(wheels: list[Path], destination: Path) -> dict[str, str]:
    """Safely expand controlled wheel inputs and retain no wheel/source metadata."""
    destination.mkdir(parents=True)
    receipts: dict[str, str] = {}
    for wheel in sorted(wheels):
        receipts[wheel.name] = _sha256(wheel)
        with zipfile.ZipFile(wheel) as archive:
            for info in archive.infolist():
                name = _safe_wheel_member(info)
                if info.is_dir():
                    continue
                target = destination.joinpath(*name.parts)
                if target.exists():
                    raise HostingBundleError(f"internal wheels overlap at {name.as_posix()}")
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(info) as source, target.open("wb") as output:
                    shutil.copyfileobj(source, output)

    # Type declarations are source-like and are not needed at runtime. RECORD
    # files enumerate former source paths but carry no source bytes.
    for path in list(destination.rglob("*")):
        if path.is_file() and (path.suffix == ".pyi" or path.name == "py.typed"):
            path.unlink()
    gitignore = destination / ".gitignore"
    if gitignore.exists():
        gitignore.unlink()
    return receipts


def _write_launcher(path: Path, body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")
    os.chmod(path, 0o755)


def write_launchers(runtime: Path, platform: str) -> None:
    """Unix launchers; on Windows the client starts ``python/python.exe -m oc_hosting``."""

    if platform.startswith("windows-"):
        return
    common = r'''#!/bin/sh
set -eu
SELF=$0
HOPS=0
while [ -L "$SELF" ]; do
  HOPS=$((HOPS + 1))
  [ "$HOPS" -le 16 ] || { echo 'oc-hosting launcher symlink loop' >&2; exit 1; }
  BASE=$(CDPATH= cd -- "$(dirname -- "$SELF")" && pwd)
  LINK=$(readlink "$SELF")
  case "$LINK" in /*) SELF=$LINK ;; *) SELF=$BASE/$LINK ;; esac
done
ROOT=$(CDPATH= cd -- "$(dirname -- "$SELF")/.." && pwd)
export PYTHONPATH="$ROOT/product"
export PYTHONNOUSERSITE=1 PYTHONSAFEPATH=1 PYTHONDONTWRITEBYTECODE=1 PYTHONUTF8=1
export OC_HOSTING_ROOT="$ROOT"
'''
    _write_launcher(
        runtime / "bin" / "python",
        common + 'exec "$ROOT/python/bin/python3" -s "$@"\n',
    )
    _write_launcher(
        runtime / "bin" / "oc-hosting",
        common + 'cd /\nexec "$ROOT/python/bin/python3" -s -m oc_hosting "$@"\n',
    )


def adapter_pins() -> dict[str, dict]:
    value = json.loads(ADAPTER_PINS.read_text(encoding="utf-8"))
    return {row["name"]: row for row in value["adapters"]}


def stage_adapters(source: Path, destination: Path, *, require_pins: bool = True) -> dict[str, str]:
    """Copy the pinned, pre-fetched adapters; nothing is downloaded here.

    ``source/<name>/adapter.json`` must name the adapter, its pinned version and
    the entry script inside that folder.
    """

    pins = adapter_pins()
    versions: dict[str, str] = {}
    for name, pin in sorted(pins.items()):
        folder = source / name
        try:
            manifest = json.loads((folder / "adapter.json").read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            raise HostingBundleError(f"adapter {name} is missing from {source}") from error
        entry = PurePosixPath(str(manifest.get("entry") or ""))
        if (manifest.get("schema") != ADAPTER_SCHEMA or manifest.get("name") != name
                or not entry.parts or entry.is_absolute() or ".." in entry.parts
                or not (folder / entry).is_file()):
            raise HostingBundleError(f"adapter {name} has an invalid adapter.json")
        if require_pins and not pin.get("version"):
            raise HostingBundleError(f"adapter {name} has no pinned version in hosting/adapters.json")
        if pin.get("version") and manifest.get("version") != pin["version"]:
            raise HostingBundleError(f"adapter {name} is not the pinned version {pin['version']}")
        shutil.copytree(folder, destination / name, symlinks=False)
        versions[name] = str(manifest.get("version") or "")
    return versions


def _check_product_tree(product: Path) -> None:
    for path in product.rglob("*"):
        if not path.is_file():
            continue
        relative = path.relative_to(product).as_posix()
        lower = path.name.lower()
        if (path.suffix.lower() in FORBIDDEN_PRODUCT_SUFFIXES
                or lower in {name.lower() for name in FORBIDDEN_PRODUCT_NAMES}
                or lower.endswith((".tar.gz", ".tar.xz", ".tgz"))):
            raise HostingBundleError(f"recoverable product source in runtime: {relative}")


def verify_bundle(runtime: Path, *, expected_platform: str | None = None,
                  expected_revision: str | None = None) -> dict:
    """Verify a staged or extracted runtime before it can become an archive."""
    try:
        manifest = json.loads((runtime / "runtime.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise HostingBundleError("hosting runtime manifest is missing or invalid") from error
    required = {
        "schema", "version", "source_revision", "platform", "built_at", "python",
        "adapters", "product_inputs", "protection",
    }
    if (not isinstance(manifest, dict) or set(manifest) != required
            or manifest.get("schema") != BUNDLE_SCHEMA
            or manifest.get("platform") not in SUPPORTED_PLATFORMS
            or expected_platform is not None and manifest.get("platform") != expected_platform
            or expected_revision is not None and manifest.get("source_revision") != expected_revision):
        raise HostingBundleError("hosting runtime identity is invalid")
    windows = str(manifest["platform"]).startswith("windows-")
    launchers = ("python/python.exe",) if windows else ("python/bin/python3", "bin/python", "bin/oc-hosting")
    if not all((runtime / name).exists() for name in (
        *launchers, "envs/core", "product/product-protection.json", "product/oc_hosting/catalog.json",
        *(f"adapters/{name}/adapter.json" for name in manifest.get("adapters") or {}),
    )) or set(manifest.get("adapters") or {}) != set(adapter_pins()):
        raise HostingBundleError("hosting runtime is incomplete")
    _check_product_tree(runtime / "product")
    try:
        receipt = protect.verify_receipt(runtime / "product")
    except protect.ProtectionError as error:
        raise HostingBundleError(str(error)) from error
    summary = manifest.get("protection")
    if (not isinstance(summary, dict) or summary.get("schema") != receipt.get("schema")
            or summary.get("library") != receipt.get("library")
            or summary.get("coverage") != receipt.get("coverage")):
        raise HostingBundleError("runtime protection summary differs from its receipt")
    modules = receipt.get("modules", {})
    proprietary = [row for name, row in modules.items() if name.startswith("oc_hosting/")]
    if not proprietary or any(row.get("tier") != "native" for row in proprietary):
        raise HostingBundleError("the hosting component is not entirely native")
    for path in runtime.rglob("*"):
        # Wheels are controlled-build interchange and never customer bytes.
        # Third-party dependencies may legitimately carry runtime data archives
        # (python-dateutil's zoneinfo tarball); product archives were rejected
        # by `_check_product_tree` above.
        if path.is_file() and path.suffix.lower() == ".whl":
            raise HostingBundleError(f"embedded build wheel: {path.relative_to(runtime)}")
    return manifest


def build_runtime(output: Path, platform: str, source_revision: str, *, cache: Path,
                  uv: str, adapters: Path, jobs: int | None = None) -> dict:
    """Assemble one platform runtime and atomically place it at ``output``."""
    if sys.version_info[:2] != (3, 12):
        raise HostingBundleError("native hosting builds require Python 3.12")
    if platform not in SUPPORTED_PLATFORMS:
        raise HostingBundleError(f"unsupported hosting platform: {platform}")
    if not __import__("re").fullmatch(r"[0-9a-f]{40}", source_revision):
        raise HostingBundleError("source revision must be one full Git commit")
    output = output.resolve()
    if output.exists() or output.is_symlink():
        raise HostingBundleError(f"runtime output already exists: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    partial = output.with_name(output.name + ".partial")
    if partial.exists() or partial.is_symlink():
        raise HostingBundleError(f"partial runtime already exists: {partial}")
    partial.mkdir()
    try:
        python_archive, python_digest = build_bundle.pinned_python(platform, cache)
        build_bundle.install_python(partial, python_archive, python_digest, platform)
        # Standard library only: the dependency environment stays empty.
        (partial / "envs" / "core").mkdir(parents=True)
        with tempfile.TemporaryDirectory(prefix="oc-hosting-product-") as scratch:
            wheels = build_wheels(Path(scratch) / "wheels", uv)
            inputs = stage_product(wheels, partial / "product")
        adapter_versions = stage_adapters(adapters, partial / "adapters")
        try:
            receipt = protect.protect(
                partial / "product", None, platform,
                python_archive=python_archive, python_sha256=python_digest,
                cache=cache, uv=uv, jobs=jobs, rules=PROTECTION_RULES,
            )
        except protect.ProtectionError as error:
            raise HostingBundleError(str(error)) from error
        write_launchers(partial, platform)
        verified = None
        if platform == build_bundle.host_platform_name():
            interpreter = partial / "python" / ("python.exe" if platform.startswith("windows-") else "bin/python3")
            try:
                verified = protect.smoke(partial, interpreter, ["oc_hosting.cli", "oc_hosting.engine.acp"])
            except protect.ProtectionError as error:
                raise HostingBundleError(str(error)) from error
        protection = {
            "schema": receipt["schema"],
            "library": receipt["library"],
            "coverage": receipt["coverage"],
            "toolchain": receipt["toolchain"],
            "verified": verified,
        }
        manifest = {
            "schema": BUNDLE_SCHEMA,
            "version": hosting_version(),
            "source_revision": source_revision,
            "platform": platform,
            "built_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "python": {"version": build_bundle.PYTHON_VERSION,
                       "archive_sha256": python_digest},
            "adapters": adapter_versions,
            "product_inputs": inputs,
            "protection": protection,
        }
        (partial / "runtime.json").write_text(
            json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8",
        )
        build_bundle.make_runtime_readable(partial)
        verify_bundle(partial, expected_platform=platform, expected_revision=source_revision)
        os.replace(partial, output)
        return manifest
    except BaseException:
        if partial.exists():
            shutil.rmtree(partial)
        raise


def artifact_name(version: str, platform: str) -> str:
    return f"oc-hosting-{version}-{platform}.tar.xz"


def package_runtime(runtime: Path, output: Path) -> Path:
    """Create one deterministic XZ archive after re-running all source gates."""
    manifest = verify_bundle(runtime)
    platform, version = manifest["platform"], manifest["version"]
    output.mkdir(parents=True, exist_ok=True)
    target = output / artifact_name(version, platform)
    if target.exists() or target.is_symlink():
        raise HostingBundleError(f"artifact already exists: {target}")
    partial = target.with_name(target.name + ".partial")
    root = runtime.resolve()
    regular_members: set[str] = set()
    with partial.open("wb") as raw, lzma.LZMAFile(
            raw, mode="wb", format=lzma.FORMAT_XZ, preset=6) as zipped, tarfile.open(
                fileobj=zipped, mode="w", format=tarfile.PAX_FORMAT) as archive:
        for path in sorted(root.rglob("*")):
            name = path.relative_to(root).as_posix()
            if path.is_symlink():
                link = os.readlink(path)
                resolved = (path.parent / link).resolve()
                if os.path.isabs(link) or root not in resolved.parents:
                    raise HostingBundleError(f"runtime link escapes the bundle: {name}")
            info = archive.gettarinfo(str(path), arcname=name)
            info.uid = info.gid = 0
            info.uname = info.gname = ""
            info.mtime = 0
            info.mode = 0o755 if info.isdir() or info.mode & 0o100 else 0o644
            if info.isreg():
                with path.open("rb") as stream:
                    archive.addfile(info, stream)
                regular_members.add(name)
            elif info.islnk():
                if info.linkname not in regular_members:
                    raise HostingBundleError(f"archive hard link has no target: {name}")
                archive.addfile(info)
            elif info.isdir() or info.issym():
                archive.addfile(info)
            else:
                raise HostingBundleError(f"unsupported runtime member: {name}")
    os.replace(partial, target)
    return target


def inspect_archive(path: Path) -> dict:
    """Validate archive safety, product-source absence and its protection receipt."""
    if not path.is_file() or path.is_symlink():
        raise HostingBundleError("hosting artifact is not one regular file")
    manifest = receipt = None
    native_libraries: dict[str, bytes] = {}
    seen: set[str] = set()
    with tarfile.open(path, "r:xz") as archive:
        for member in archive:
            name = PurePosixPath(member.name)
            if (not name.parts or name.is_absolute() or ".." in name.parts
                    or member.name in seen or not (member.isfile() or member.isdir()
                                                  or member.issym() or member.islnk())):
                raise HostingBundleError("hosting artifact inventory is unsafe")
            seen.add(member.name)
            if member.issym() or member.islnk():
                target = PurePosixPath(member.linkname)
                if target.is_absolute() or ".." in target.parts:
                    raise HostingBundleError("hosting artifact link is unsafe")
            lower = member.name.lower()
            if lower.startswith("product/") and (name.suffix.lower() in FORBIDDEN_PRODUCT_SUFFIXES
                    or name.name.lower() in {item.lower() for item in FORBIDDEN_PRODUCT_NAMES}
                    or lower.endswith((".tar.gz", ".tar.xz", ".tgz"))):
                raise HostingBundleError(f"recoverable product source in artifact: {member.name}")
            if name.suffix.lower() == ".whl":
                raise HostingBundleError(f"wheel embedded in customer artifact: {member.name}")
            if member.name in {"runtime.json", "product/product-protection.json"}:
                if member.size > 8 * 1024 * 1024:
                    raise HostingBundleError("hosting artifact metadata is too large")
                handle = archive.extractfile(member)
                value = json.load(handle) if handle is not None else None
                if member.name == "runtime.json":
                    manifest = value
                else:
                    receipt = value
            if member.isfile() and member.name in {"product/_oc_native.so", "product/_oc_native.pyd"}:
                handle = archive.extractfile(member)
                native_libraries[member.name] = handle.read() if handle is not None else b""
    if not isinstance(manifest, dict) or manifest.get("schema") != BUNDLE_SCHEMA:
        raise HostingBundleError("artifact has no native runtime manifest")
    if not isinstance(receipt, dict) or receipt.get("schema") != protect.SCHEMA:
        raise HostingBundleError("artifact has no protection receipt")
    library = receipt.get("library") or {}
    library_bytes = native_libraries.get("product/" + str(library.get("file")))
    if library_bytes is None or hashlib.sha256(library_bytes).hexdigest() != library.get("sha256"):
        raise HostingBundleError("artifact native library differs from its receipt")
    if (manifest.get("protection") or {}).get("library") != library:
        raise HostingBundleError("artifact runtime and protection receipts differ")
    if (manifest.get("protection") or {}).get("coverage") != receipt.get("coverage"):
        raise HostingBundleError("artifact runtime and protection coverage differ")
    modules = receipt.get("modules")
    if not isinstance(modules, dict):
        raise HostingBundleError("artifact protection module inventory is invalid")
    proprietary = [row for name, row in modules.items() if name.startswith("oc_hosting/")]
    if not proprietary or any(not isinstance(row, dict) or row.get("tier") != "native"
                              for row in proprietary):
        raise HostingBundleError("artifact hosting component is not entirely native")
    return manifest


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    build = commands.add_parser("build")
    build.add_argument("--output", type=Path, required=True)
    build.add_argument("--platform", choices=SUPPORTED_PLATFORMS, required=True)
    build.add_argument("--source-revision", required=True)
    build.add_argument("--cache", type=Path, default=REPO / ".gen/native-cache")
    build.add_argument("--uv", default=shutil.which("uv"))
    build.add_argument("--adapters", type=Path, default=os.environ.get("OC_HOSTING_ADAPTERS"),
                       help="pre-fetched pinned adapters (default: $OC_HOSTING_ADAPTERS)")
    build.add_argument("--jobs", type=int)
    package = commands.add_parser("package")
    package.add_argument("--runtime", type=Path, required=True)
    package.add_argument("--output", type=Path, required=True)
    verify = commands.add_parser("verify")
    verify.add_argument("--runtime", type=Path)
    verify.add_argument("--archive", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "build":
            if not args.uv:
                raise HostingBundleError("uv is required")
            if not args.adapters:
                raise HostingBundleError("--adapters (or OC_HOSTING_ADAPTERS) is required")
            value = build_runtime(args.output, args.platform, args.source_revision,
                                  cache=args.cache.resolve(), uv=args.uv,
                                  adapters=Path(args.adapters).resolve(), jobs=args.jobs)
        elif args.command == "package":
            artifact = package_runtime(args.runtime.resolve(), args.output.resolve())
            value = {"file": artifact.name, "size": artifact.stat().st_size,
                     "sha256": _sha256(artifact)}
        elif (args.runtime is None) == (args.archive is None):
            raise HostingBundleError("verify exactly one of --runtime or --archive")
        else:
            value = (verify_bundle(args.runtime.resolve()) if args.runtime
                     else inspect_archive(args.archive.resolve()))
    except (HostingBundleError, build_bundle.BuildError, OSError, ValueError,
            zipfile.BadZipFile, tarfile.TarError, KeyError) as error:
        print(json.dumps({"ok": False, "reason": str(error)}), file=sys.stderr)
        return 1
    print(json.dumps({"ok": True, "result": value}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
