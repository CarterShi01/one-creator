#!/usr/bin/env python3
"""Build and inspect a self-contained, native-protected OC Autopilot runtime.

The controlled build may use wheels as an internal interchange format.  A
customer artifact never contains those wheels or product Python source: all
``oc_autopilot`` and patched Omnigent Python modules are passed through the
same native protection stage as the OC runtime.  The few upstream modules that
must remain interpreted for Pydantic compatibility ship as sourceless CPython
bytecode and are explicitly bounded in the protection receipt.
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

from autopilot.packaging.build import autopilot_version, build_wheels
from deployment.native import build_bundle, protect

REPO = Path(__file__).resolve().parents[2]
BUNDLE_SCHEMA = "oc.autopilot-native-bundle/1"
SUPPORTED_PLATFORMS = ("linux-x86_64", "linux-arm64")
FORBIDDEN_PRODUCT_SUFFIXES = frozenset({
    ".py", ".pyi", ".pyx", ".pxd", ".c", ".cc", ".cpp", ".cxx", ".h", ".hpp",
    ".o", ".obj", ".whl", ".map", ".zip",
})
FORBIDDEN_PRODUCT_NAMES = frozenset({"setup.py", "setup.cfg", "MANIFEST.in"})
PROTECTION_RULES = {
    "interpreted_import_roots": ["pydantic"],
    # Alembic discovers migration scripts from the filesystem. Its supported
    # sourceless mode loads checked-hash `.pyc` files, so these cannot live only
    # in the aggregate extension library without replacing Alembic itself.
    "interpreted": [
        "omnigent/db/migrations/**/*.py",
        # Cython 3.3 turns this ABC's abstract static method into a descriptor
        # whose `__isabstractmethod__` cannot be set during class creation.
        "omnigent/connections/__init__.py",
    ],
    # The proprietary layer and every locally patched upstream module must be
    # native even if a future edit introduces a normally interpreted import.
    "require_native": [
        "oc_autopilot/**",
        "omnigent/onboarding/secrets.py",
        "omnigent/runtime/compaction.py",
        "omnigent/server/server_config.py",
    ],
    # Omnigent is upstream open source.  Its Pydantic-heavy schema/routes are
    # the only bytecode tier; the proprietary Autopilot tier is 100% native.
    "max_interpreted_line_share": 0.17,
    "stamps": [],
}


class AutopilotBundleError(RuntimeError):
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
        raise AutopilotBundleError(f"unsafe internal wheel member: {info.filename}")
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
                    raise AutopilotBundleError(f"internal wheels overlap at {name.as_posix()}")
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(info) as source, target.open("wb") as output:
                    shutil.copyfileobj(source, output)

    # Type declarations are source-like and are not needed at runtime. RECORD
    # files enumerate former source paths but carry no source bytes and are
    # useful license/package metadata for the open-source engine.
    for path in list(destination.rglob("*")):
        if path.is_file() and (path.suffix == ".pyi" or path.name == "py.typed"):
            path.unlink()
    gitignore = destination / ".gitignore"
    if gitignore.exists():
        gitignore.unlink()
    # Alembic's sourceless mode scans `.pyc` revision files. Prefix every
    # revision filename so the general protection compiler can inventory it as
    # a valid Python module before emitting bytecode. Revision/down_revision
    # identities live inside each script and do not depend on the filename.
    versions = destination / "omnigent/db/migrations/versions"
    if versions.is_dir():
        for path in sorted(versions.glob("*.py")):
            path.rename(path.with_name("m_" + path.name))
    ini = destination / "omnigent/db/alembic.ini"
    if ini.is_file():
        text = ini.read_text(encoding="utf-8")
        if "\nsourceless = true\n" not in text:
            marker = "[alembic]\n"
            if text.count(marker) != 1:
                raise AutopilotBundleError("engine Alembic configuration has changed")
            ini.write_text(text.replace(marker, marker + "sourceless = true\n"), encoding="utf-8")
    # Runtime upgrades never create new migration revisions. The Mako template
    # is Python source-generation material and has no place in customer bytes.
    template = destination / "omnigent/db/migrations/script.py.mako"
    if template.exists():
        template.unlink()
    return receipts


def _write_launcher(path: Path, body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")
    os.chmod(path, 0o755)


def write_launchers(runtime: Path) -> None:
    common = r'''#!/bin/sh
set -eu
SELF=$0
HOPS=0
while [ -L "$SELF" ]; do
  HOPS=$((HOPS + 1))
  [ "$HOPS" -le 16 ] || { echo 'OC Autopilot launcher symlink loop' >&2; exit 1; }
  BASE=$(CDPATH= cd -- "$(dirname -- "$SELF")" && pwd)
  LINK=$(readlink "$SELF")
  case "$LINK" in /*) SELF=$LINK ;; *) SELF=$BASE/$LINK ;; esac
done
ROOT=$(CDPATH= cd -- "$(dirname -- "$SELF")/.." && pwd)
export PYTHONPATH="$ROOT/product:$ROOT/envs/core"
export PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1 PYTHONUTF8=1
'''
    _write_launcher(
        runtime / "bin" / "python",
        common + 'exec "$ROOT/python/bin/python3" -s "$@"\n',
    )
    _write_launcher(
        runtime / "bin" / "oc-autopilot",
        common + 'exec "$ROOT/python/bin/python3" -s -m oc_autopilot "$@"\n',
    )
    # OmnigentEngine deliberately looks next to sys.executable.  This launcher
    # keeps that lookup inside the immutable runtime and inherits no user Python.
    python_launcher = r'''#!/bin/sh
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
export PYTHONPATH="$ROOT/product:$ROOT/envs/core"
export PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1 PYTHONUTF8=1
export OMNIGENT_NO_UPDATE_CHECK=1
exec "$ROOT/python/bin/python3" -s -m omnigent.cli "$@"
'''
    _write_launcher(runtime / "python" / "bin" / "omnigent", python_launcher)
    _write_launcher(runtime / "python" / "bin" / "omni", python_launcher)


def _check_product_tree(product: Path) -> None:
    for path in product.rglob("*"):
        if not path.is_file():
            continue
        relative = path.relative_to(product).as_posix()
        lower = path.name.lower()
        if (path.suffix.lower() in FORBIDDEN_PRODUCT_SUFFIXES
                or lower in {name.lower() for name in FORBIDDEN_PRODUCT_NAMES}
                or lower.endswith((".tar.gz", ".tar.xz", ".tgz"))):
            raise AutopilotBundleError(f"recoverable product source in runtime: {relative}")


def verify_bundle(runtime: Path, *, expected_platform: str | None = None,
                  expected_revision: str | None = None) -> dict:
    """Verify a staged or extracted runtime before it can become an archive."""
    try:
        manifest = json.loads((runtime / "runtime.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise AutopilotBundleError("Autopilot runtime manifest is missing or invalid") from error
    required = {
        "schema", "version", "source_revision", "platform", "built_at", "python",
        "dependency_lock_sha256", "engine", "product_inputs", "protection",
    }
    if (not isinstance(manifest, dict) or set(manifest) != required
            or manifest.get("schema") != BUNDLE_SCHEMA
            or manifest.get("platform") not in SUPPORTED_PLATFORMS
            or expected_platform is not None and manifest.get("platform") != expected_platform
            or expected_revision is not None and manifest.get("source_revision") != expected_revision):
        raise AutopilotBundleError("Autopilot runtime identity is invalid")
    if not all((runtime / name).exists() for name in (
        "python/bin/python3", "bin/python", "bin/oc-autopilot", "python/bin/omnigent",
        "envs/core", "product/product-protection.json",
    )):
        raise AutopilotBundleError("Autopilot runtime is incomplete")
    _check_product_tree(runtime / "product")
    try:
        receipt = protect.verify_receipt(runtime / "product")
    except protect.ProtectionError as error:
        raise AutopilotBundleError(str(error)) from error
    summary = manifest.get("protection")
    if (not isinstance(summary, dict) or summary.get("schema") != receipt.get("schema")
            or summary.get("library") != receipt.get("library")
            or summary.get("coverage") != receipt.get("coverage")):
        raise AutopilotBundleError("runtime protection summary differs from its receipt")
    modules = receipt.get("modules", {})
    proprietary = [row for name, row in modules.items() if name.startswith("oc_autopilot/")]
    if not proprietary or any(row.get("tier") != "native" for row in proprietary):
        raise AutopilotBundleError("the proprietary Autopilot layer is not entirely native")
    for name in PROTECTION_RULES["require_native"][1:]:
        row = modules.get(name)
        if not isinstance(row, dict) or row.get("tier") != "native":
            raise AutopilotBundleError(f"patched engine module is not native: {name}")
    if float(receipt["coverage"].get("interpreted_line_share", 1)) > 0.17:
        raise AutopilotBundleError("the protected bytecode share exceeds the reviewed bound")
    for path in runtime.rglob("*"):
        # Wheels are controlled-build interchange and never customer bytes.
        # Third-party dependencies may legitimately carry runtime data archives
        # (python-dateutil's zoneinfo tarball); product archives were rejected
        # by `_check_product_tree` above.
        if path.is_file() and path.suffix.lower() == ".whl":
            raise AutopilotBundleError(f"embedded build wheel: {path.relative_to(runtime)}")
    return manifest


def build_runtime(output: Path, platform: str, source_revision: str, *, cache: Path,
                  uv: str, upstream_dir: Path | None = None, jobs: int | None = None) -> dict:
    """Assemble one platform runtime and atomically place it at ``output``."""
    if sys.version_info[:2] != (3, 12):
        raise AutopilotBundleError("native Autopilot builds require Python 3.12")
    if platform not in SUPPORTED_PLATFORMS:
        raise AutopilotBundleError(f"unsupported Autopilot platform: {platform}")
    if not __import__("re").fullmatch(r"[0-9a-f]{40}", source_revision):
        raise AutopilotBundleError("source revision must be one full Git commit")
    output = output.resolve()
    if output.exists() or output.is_symlink():
        raise AutopilotBundleError(f"runtime output already exists: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    partial = output.with_name(output.name + ".partial")
    if partial.exists() or partial.is_symlink():
        raise AutopilotBundleError(f"partial runtime already exists: {partial}")
    partial.mkdir()
    try:
        python_archive, python_digest = build_bundle.pinned_python(platform, cache)
        build_bundle.install_python(partial, python_archive, python_digest, platform)
        build_bundle.install_environment(
            partial / "envs" / "core", REPO / "autopilot/omnigent/requirements.lock",
            platform, uv=uv,
        )
        with tempfile.TemporaryDirectory(prefix="oc-autopilot-product-") as scratch:
            wheel_dir = Path(scratch) / "wheels"
            engine, wheels = build_wheels(wheel_dir, upstream_dir, uv)
            inputs = stage_product(wheels, partial / "product")
        try:
            receipt = protect.protect(
                partial / "product", None, platform,
                python_archive=python_archive, python_sha256=python_digest,
                cache=cache, uv=uv, jobs=jobs, rules=PROTECTION_RULES,
            )
        except protect.ProtectionError as error:
            raise AutopilotBundleError(str(error)) from error
        write_launchers(partial)
        verified = None
        if platform == build_bundle.host_platform_name():
            try:
                verified = protect.smoke(
                    partial, partial / "python/bin/python3", ["oc_autopilot.cli", "omnigent.cli"],
                )
            except protect.ProtectionError as error:
                raise AutopilotBundleError(str(error)) from error
        protection = {
            "schema": receipt["schema"],
            "library": receipt["library"],
            "coverage": receipt["coverage"],
            "toolchain": receipt["toolchain"],
            "verified": verified,
        }
        manifest = {
            "schema": BUNDLE_SCHEMA,
            "version": autopilot_version(),
            "source_revision": source_revision,
            "platform": platform,
            "built_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "python": {"version": build_bundle.PYTHON_VERSION,
                       "archive_sha256": python_digest},
            "dependency_lock_sha256": _sha256(REPO / "autopilot/omnigent/requirements.lock"),
            "engine": {"commit": engine["commit"], "version": engine["version"],
                       "patches": engine["patches"]},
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
    return f"oc-autopilot-{version}-{platform}.tar.xz"


def package_runtime(runtime: Path, output: Path) -> Path:
    """Create one deterministic XZ archive after re-running all source gates."""
    manifest = verify_bundle(runtime)
    platform, version = manifest["platform"], manifest["version"]
    output.mkdir(parents=True, exist_ok=True)
    target = output / artifact_name(version, platform)
    if target.exists() or target.is_symlink():
        raise AutopilotBundleError(f"artifact already exists: {target}")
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
                    raise AutopilotBundleError(f"runtime link escapes the bundle: {name}")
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
                    raise AutopilotBundleError(f"archive hard link has no target: {name}")
                archive.addfile(info)
            elif info.isdir() or info.issym():
                archive.addfile(info)
            else:
                raise AutopilotBundleError(f"unsupported runtime member: {name}")
    os.replace(partial, target)
    return target


def inspect_archive(path: Path) -> dict:
    """Validate archive safety, product-source absence and its protection receipt."""
    if not path.is_file() or path.is_symlink():
        raise AutopilotBundleError("Autopilot artifact is not one regular file")
    manifest = receipt = None
    native_libraries: dict[str, bytes] = {}
    seen: set[str] = set()
    with tarfile.open(path, "r:xz") as archive:
        for member in archive:
            name = PurePosixPath(member.name)
            if (not name.parts or name.is_absolute() or ".." in name.parts
                    or member.name in seen or not (member.isfile() or member.isdir()
                                                  or member.issym() or member.islnk())):
                raise AutopilotBundleError("Autopilot artifact inventory is unsafe")
            seen.add(member.name)
            if member.issym() or member.islnk():
                target = PurePosixPath(member.linkname)
                if target.is_absolute() or ".." in target.parts:
                    raise AutopilotBundleError("Autopilot artifact link is unsafe")
            lower = member.name.lower()
            if lower.startswith("product/") and (name.suffix.lower() in FORBIDDEN_PRODUCT_SUFFIXES
                    or name.name.lower() in {item.lower() for item in FORBIDDEN_PRODUCT_NAMES}
                    or lower.endswith((".tar.gz", ".tar.xz", ".tgz"))):
                raise AutopilotBundleError(f"recoverable product source in artifact: {member.name}")
            if name.suffix.lower() == ".whl":
                raise AutopilotBundleError(f"wheel embedded in customer artifact: {member.name}")
            if member.name in {"runtime.json", "product/product-protection.json"}:
                if member.size > 8 * 1024 * 1024:
                    raise AutopilotBundleError("Autopilot artifact metadata is too large")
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
        raise AutopilotBundleError("artifact has no native runtime manifest")
    if not isinstance(receipt, dict) or receipt.get("schema") != protect.SCHEMA:
        raise AutopilotBundleError("artifact has no protection receipt")
    library = receipt.get("library") or {}
    library_bytes = native_libraries.get("product/" + str(library.get("file")))
    if library_bytes is None or hashlib.sha256(library_bytes).hexdigest() != library.get("sha256"):
        raise AutopilotBundleError("artifact native library differs from its receipt")
    if (manifest.get("protection") or {}).get("library") != library:
        raise AutopilotBundleError("artifact runtime and protection receipts differ")
    if (manifest.get("protection") or {}).get("coverage") != receipt.get("coverage"):
        raise AutopilotBundleError("artifact runtime and protection coverage differ")
    modules = receipt.get("modules")
    if not isinstance(modules, dict):
        raise AutopilotBundleError("artifact protection module inventory is invalid")
    proprietary = [row for name, row in modules.items() if name.startswith("oc_autopilot/")]
    if not proprietary or any(not isinstance(row, dict) or row.get("tier") != "native"
                              for row in proprietary):
        raise AutopilotBundleError("artifact proprietary Autopilot layer is not entirely native")
    for name in PROTECTION_RULES["require_native"][1:]:
        row = modules.get(name)
        if not isinstance(row, dict) or row.get("tier") != "native":
            raise AutopilotBundleError(f"artifact patched engine module is not native: {name}")
    if float((receipt.get("coverage") or {}).get("interpreted_line_share", 1)) > 0.17:
        raise AutopilotBundleError("artifact bytecode share exceeds the reviewed bound")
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
    build.add_argument("--upstream-dir", type=Path)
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
                raise AutopilotBundleError("uv is required")
            value = build_runtime(args.output, args.platform, args.source_revision,
                                  cache=args.cache.resolve(), uv=args.uv,
                                  upstream_dir=args.upstream_dir, jobs=args.jobs)
        elif args.command == "package":
            artifact = package_runtime(args.runtime.resolve(), args.output.resolve())
            value = {"file": artifact.name, "size": artifact.stat().st_size,
                     "sha256": _sha256(artifact)}
        elif (args.runtime is None) == (args.archive is None):
            raise AutopilotBundleError("verify exactly one of --runtime or --archive")
        else:
            value = (verify_bundle(args.runtime.resolve()) if args.runtime
                     else inspect_archive(args.archive.resolve()))
    except (AutopilotBundleError, build_bundle.BuildError, OSError, ValueError,
            zipfile.BadZipFile, tarfile.TarError, KeyError) as error:
        print(json.dumps({"ok": False, "reason": str(error)}), file=sys.stderr)
        return 1
    print(json.dumps({"ok": True, "result": value}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
