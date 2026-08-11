#!/usr/bin/env python3
"""Inventory/copy/verify the legacy Memory + Work Unit cutover slice.

Normal pre-copy never deletes or overwrites.  An explicit ``--final-copy``
may atomically refresh pre-copied bytes only while this scope is still
unactivated; it is intended for the stopped-writer maintenance window.  The
tool splits the legacy mixed tree
``memory/<project>/{memory.md,wi_*}`` into the final Project Memory and Work
Unit stores, verifies byte hashes, rejects ambiguous directories and symlinks,
and can then write the activation evidence consumed by brain-mcp wiring.

It intentionally covers only the first production seam (Memory + Backlog).
DB/platform/provider migration remains a later scope and cannot be mistaken for
a whole-instance cutover by this command's reports.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import stat
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any


REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from storage.activation import (MEMORY_WORK_SCOPE, StorageActivationError,
                                activate_scope, read_activation,
                                require_activation)  # noqa: E402
from storage.api import StorageCatalog  # noqa: E402
from storage.model import StorageLocationError  # noqa: E402


@dataclass(frozen=True)
class FileMove:
    source: Path
    target: Path
    category: str
    project: str | None
    unit: str | None
    size: int
    sha256: str


@dataclass
class MigrationPlan:
    legacy_home: Path
    legacy_memory: Path
    storage_root: Path
    directories: list[tuple[Path, Path]]
    files: list[FileMove]
    errors: list[str]

    @property
    def projects(self) -> list[str]:
        return sorted({item.project for item in self.files if item.project})

    @property
    def units(self) -> list[str]:
        return sorted({"%s/%s" % (item.project, item.unit) for item in self.files
                       if item.project and item.unit})

    @property
    def cards(self) -> int:
        return sum(1 for item in self.files
                   if item.unit and "/backlog/" in item.source.as_posix()
                   and item.source.suffix == ".md"
                   and ("/tasks/" in item.source.as_posix()
                        or "/archive/tasks/" in item.source.as_posix()))

    @property
    def bytes(self) -> int:
        return sum(item.size for item in self.files)

    def digest(self) -> str:
        digest = hashlib.sha256()
        for source, _ in sorted(self.directories, key=lambda pair: str(pair[0])):
            relative = source.relative_to(self.legacy_home).as_posix()
            digest.update(("D\0%s\n" % relative).encode("utf-8"))
        for item in sorted(self.files, key=lambda move: str(move.source)):
            relative = item.source.relative_to(self.legacy_home).as_posix()
            digest.update(("F\0%s\0%d\0%s\n" %
                           (relative, item.size, item.sha256)).encode("utf-8"))
        return "sha256:" + digest.hexdigest()

    def inventory(self) -> dict[str, Any]:
        return {
            "scope": MEMORY_WORK_SCOPE,
            "legacy_memory": str(self.legacy_memory),
            "storage_root": str(self.storage_root),
            "projects": self.projects,
            "units": self.units,
            "files": len(self.files),
            "directories": len(self.directories),
            "cards": self.cards,
            "bytes": self.bytes,
            "source_digest": self.digest(),
            "errors": list(self.errors),
        }


def _hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while True:
            block = stream.read(1024 * 1024)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


def _regular_file(path: Path, errors: list[str]) -> bool:
    try:
        info = path.lstat()
    except OSError as exc:
        errors.append("cannot stat %s: %s" % (path, exc))
        return False
    if stat.S_ISLNK(info.st_mode):
        errors.append("symlink is forbidden in authority migration: %s" % path)
        return False
    if not stat.S_ISREG(info.st_mode):
        errors.append("non-regular file is forbidden: %s" % path)
        return False
    return True


def _add_tree(source: Path, target: Path, *, category: str,
              project: str | None, unit: str | None,
              directories: list[tuple[Path, Path]], files: list[FileMove],
              errors: list[str]) -> None:
    directories.append((source, target))
    for current, dirnames, filenames in os.walk(source, followlinks=False):
        base = Path(current)
        safe_dirs = []
        for name in sorted(dirnames):
            child = base / name
            if child.is_symlink():
                errors.append("symlink directory is forbidden: %s" % child)
            else:
                safe_dirs.append(name)
                directories.append((child, target / child.relative_to(source)))
        dirnames[:] = safe_dirs
        for name in sorted(filenames):
            child = base / name
            if not _regular_file(child, errors):
                continue
            destination = target / child.relative_to(source)
            files.append(FileMove(child, destination, category, project, unit,
                                  child.stat().st_size, _hash(child)))


def discover(legacy_home: Path, catalog: StorageCatalog) -> MigrationPlan:
    legacy_memory = legacy_home / "memory"
    directories: list[tuple[Path, Path]] = []
    files: list[FileMove] = []
    errors: list[str] = []
    if legacy_memory.exists() and (legacy_memory.is_symlink() or not legacy_memory.is_dir()):
        errors.append("legacy memory root must be a real directory: %s" % legacy_memory)
    entries = (sorted(legacy_memory.iterdir(), key=lambda path: path.name)
               if legacy_memory.is_dir() and not legacy_memory.is_symlink() else [])
    for entry in entries:
        if entry.is_symlink():
            errors.append("symlink is forbidden at legacy root: %s" % entry)
            continue
        if entry.is_file():
            errors.append("ambiguous file at legacy memory root: %s" % entry)
            continue
        if not entry.is_dir():
            errors.append("unsupported legacy entry: %s" % entry)
            continue
        if entry.name == "_global":
            _add_tree(entry, catalog.location("memory.global", purpose="admin").path,
                      category="global-memory", project=None, unit=None,
                      directories=directories, files=files, errors=errors)
            continue
        if entry.name == ".reflux":
            # OC core migration owns the reflection ledger.  It is adjacent to
            # project Memory in the legacy layout but is not a project.
            continue
        try:
            project_target = catalog.location(
                "project.memory", project=entry.name, purpose="admin").path
        except StorageLocationError:
            errors.append("invalid or ambiguous project directory: %s" % entry)
            continue
        directories.append((entry, project_target))
        for child in sorted(entry.iterdir(), key=lambda path: path.name):
            if child.is_symlink():
                errors.append("symlink is forbidden in project memory: %s" % child)
                continue
            if child.is_file():
                if _regular_file(child, errors):
                    files.append(FileMove(child, project_target / child.name,
                                          "project-memory", entry.name, None,
                                          child.stat().st_size, _hash(child)))
                continue
            if not child.is_dir():
                errors.append("unsupported project memory entry: %s" % child)
                continue
            if child.name == "_archive":
                archive_target = (catalog.collection_path(
                    "work.unit", project=entry.name, purpose="admin") / "_archive")
                directories.append((child, archive_target))
                for archived in sorted(child.iterdir(), key=lambda path: path.name):
                    if archived.is_symlink() or not archived.is_dir():
                        errors.append("archived Work Unit must be a real directory: %s" % archived)
                        continue
                    try:
                        # Validate the logical unit identity through the same
                        # Catalog contract used for live units.  Only its
                        # lifecycle position differs physically.
                        catalog.location("work.unit", project=entry.name,
                                         unit=archived.name, purpose="admin")
                    except StorageLocationError:
                        errors.append("invalid archived Work Unit: %s" % archived)
                        continue
                    _add_tree(archived, archive_target / archived.name,
                              category="archived-work-unit", project=entry.name,
                              unit=archived.name, directories=directories,
                              files=files, errors=errors)
                continue
            try:
                unit_target = catalog.location(
                    "work.unit", project=entry.name, unit=child.name,
                    purpose="admin").path
            except StorageLocationError:
                errors.append(
                    "ambiguous directory is neither a valid Work Unit nor a project file: %s" % child)
                continue
            _add_tree(child, unit_target, category="work-unit",
                      project=entry.name, unit=child.name,
                      directories=directories, files=files, errors=errors)

    # Hermes' native global memory predates OC's singular ``memory/`` tree.
    # Only these curated OC documents cross the custody boundary. Runlogs,
    # recovery records, locks and .reflux stay in their own provider/recovery
    # migration slices.
    native_global = legacy_home / "memories"
    if native_global.exists() and (native_global.is_symlink() or not native_global.is_dir()):
        errors.append("legacy native memories root must be a real directory: %s" % native_global)
    elif native_global.is_dir():
        global_target = catalog.location("memory.global", purpose="admin").path
        for name in ("MEMORY.md", "USER.md"):
            source = native_global / name
            if not source.exists() and not source.is_symlink():
                continue
            if not _regular_file(source, errors):
                continue
            target = global_target / name
            if any(item.target == target and item.source != source for item in files):
                errors.append("multiple legacy Memory files map to one target: %s" % target)
                continue
            files.append(FileMove(source, target, "global-memory", None, None,
                                  source.stat().st_size, _hash(source)))

    return MigrationPlan(legacy_home, legacy_memory, catalog.instance_root,
                         directories, files, errors)


def _safe_mkdir(root: Path, target: Path) -> None:
    relative = target.resolve(strict=False).relative_to(root.resolve())
    current = root.resolve()
    current.mkdir(mode=0o700, parents=True, exist_ok=True)
    for part in relative.parts:
        current = current / part
        try:
            info = current.lstat()
        except FileNotFoundError:
            current.mkdir(mode=0o700)
            continue
        if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode):
            raise RuntimeError("unsafe target directory component: %s" % current)


def _copy_one(plan: MigrationPlan, item: FileMove, *, replace: bool) -> str:
    _safe_mkdir(plan.storage_root, item.target.parent)
    if item.target.exists() or item.target.is_symlink():
        if item.target.is_symlink() or not item.target.is_file():
            raise RuntimeError("unsafe existing target: %s" % item.target)
        if _hash(item.target) == item.sha256:
            return "identical"
        if not replace:
            raise RuntimeError("target exists with different content: %s" % item.target)

    source_mode = stat.S_IMODE(item.source.stat().st_mode) & 0o766
    fd, temporary = tempfile.mkstemp(prefix=".oc-migrate-", dir=item.target.parent)
    try:
        os.fchmod(fd, source_mode or 0o600)
        digest = hashlib.sha256()
        with os.fdopen(fd, "wb") as output, item.source.open("rb") as source:
            fd = -1
            while True:
                block = source.read(1024 * 1024)
                if not block:
                    break
                digest.update(block)
                output.write(block)
            output.flush()
            os.fsync(output.fileno())
        if digest.hexdigest() != item.sha256:
            raise RuntimeError("source changed during copy: %s" % item.source)
        if replace:
            os.replace(temporary, item.target)
        else:
            try:
                os.link(temporary, item.target)
            except FileExistsError as exc:
                raise RuntimeError("target appeared during copy: %s" % item.target) from exc
            os.unlink(temporary)
        directory_fd = os.open(item.target.parent,
                               os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
        return "refreshed" if replace else "copied"
    finally:
        if fd >= 0:
            os.close(fd)
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass


def copy_plan(plan: MigrationPlan, *, final: bool = False) -> dict[str, int]:
    if plan.errors:
        raise RuntimeError("inventory has errors; refusing to copy")
    created_dirs = copied = refreshed = identical = 0
    for _, target in sorted(set(plan.directories), key=lambda pair: len(pair[1].parts)):
        existed = target.exists()
        _safe_mkdir(plan.storage_root, target)
        created_dirs += 0 if existed else 1
    for item in sorted(plan.files, key=lambda move: str(move.target)):
        outcome = _copy_one(plan, item, replace=final)
        if outcome == "identical":
            identical += 1
        elif outcome == "refreshed":
            refreshed += 1
        else:
            copied += 1
    return {"directories_created": created_dirs, "files_copied": copied,
            "files_refreshed": refreshed, "files_already_identical": identical}


def _target_authority_files(plan: MigrationPlan,
                            catalog: StorageCatalog) -> tuple[set[Path], list[str]]:
    found: set[Path] = set()
    unsafe: list[str] = []
    projects_root = catalog.collection_path("project.memory", purpose="admin")
    if projects_root.is_dir():
        for project in projects_root.iterdir():
            if project.is_symlink():
                unsafe.append("symlink is forbidden in target projects: %s" % project)
                continue
            if not project.is_dir():
                continue
            for leaf in (project / "memory", project / "work"):
                if not leaf.exists():
                    continue
                for current, dirnames, filenames in os.walk(leaf, followlinks=False):
                    base = Path(current)
                    safe_dirs = []
                    for name in dirnames:
                        child = base / name
                        if child.is_symlink():
                            unsafe.append("symlink directory is forbidden in target: %s" % child)
                        else:
                            safe_dirs.append(name)
                    dirnames[:] = safe_dirs
                    for name in filenames:
                        child = base / name
                        if child.is_symlink():
                            unsafe.append("symlink file is forbidden in target: %s" % child)
                        found.add(child)
    global_root = catalog.location("memory.global", purpose="admin").path
    if global_root.is_dir():
        for current, dirnames, filenames in os.walk(global_root, followlinks=False):
            base = Path(current)
            safe_dirs = []
            for name in dirnames:
                child = base / name
                if child.is_symlink():
                    unsafe.append("symlink directory is forbidden in target: %s" % child)
                else:
                    safe_dirs.append(name)
            dirnames[:] = safe_dirs
            for name in filenames:
                child = base / name
                if child.is_symlink():
                    unsafe.append("symlink file is forbidden in target: %s" % child)
                found.add(child)
    return found, unsafe


def verify_plan(plan: MigrationPlan, catalog: StorageCatalog) -> dict[str, Any]:
    errors = list(plan.errors)
    for _, target in sorted(set(plan.directories), key=lambda pair: str(pair[1])):
        if target.is_symlink() or not target.is_dir():
            errors.append("target directory missing or unsafe: %s" % target)
    expected = {item.target for item in plan.files}
    for item in plan.files:
        if item.target.is_symlink() or not item.target.is_file():
            errors.append("target missing or unsafe: %s" % item.target)
        elif _hash(item.target) != item.sha256:
            errors.append("hash mismatch: %s" % item.target)
    actual, unsafe = _target_authority_files(plan, catalog)
    errors.extend(unsafe)
    extras = sorted(actual - expected)
    errors.extend("target contains a file absent from legacy source: %s" % path
                  for path in extras)
    refreshed = discover(plan.legacy_home, catalog)
    if refreshed.digest() != plan.digest():
        errors.append("legacy source changed during inventory/copy/verify")
    return {"ok": not errors, "verified_files": len(plan.files),
            "verified_directories": len(set(plan.directories)),
            "source_digest": plan.digest(), "errors": errors}


def _absolute(value: str | None, *, label: str, fallback: Path | None = None) -> Path:
    selected = Path(value).expanduser() if value else fallback
    if selected is None:
        raise ValueError("%s is required" % label)
    if not selected.is_absolute():
        raise ValueError("%s must be an absolute path" % label)
    return selected.resolve()


def _render_human(report: dict[str, Any], *, dry_run: list[dict[str, str]] | None = None) -> None:
    inventory = report["inventory"]
    print("scope: %s" % inventory["scope"])
    print("source: %s" % inventory["legacy_memory"])
    print("target: %s" % inventory["storage_root"])
    print("projects=%d units=%d cards=%d files=%d bytes=%d" % (
        len(inventory["projects"]), len(inventory["units"]), inventory["cards"],
        inventory["files"], inventory["bytes"]))
    print("source_digest: %s" % inventory["source_digest"])
    for error in inventory["errors"]:
        print("ERROR inventory: %s" % error)
    if dry_run is not None:
        for row in dry_run:
            print("COPY %s -> %s" % (row["source"], row["target"]))
    for key in ("copy", "final_copy"):
        if key in report:
            print("%s: %s" % (key, report[key]))
    if "verify" in report:
        print("verify: %s" % ("PASS" if report["verify"]["ok"] else "FAIL"))
        for error in report["verify"]["errors"]:
            print("ERROR verify: %s" % error)
    if "activation" in report:
        print("activation: %s" % report["activation"])
    if "cutover_check" in report:
        print("cutover_check: %s" % ("PASS" if report["cutover_check"]["ok"] else "FAIL"))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--legacy-home", help="legacy Hermes home (default: env or repo/hermes-home)")
    parser.add_argument("--storage-root", help="target OC_STORAGE_ROOT (absolute)")
    parser.add_argument("--inventory", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--copy", action="store_true")
    parser.add_argument("--final-copy", action="store_true",
                        help="atomically refresh pre-copy; requires --verify and an unactivated scope")
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--activate", action="store_true",
                        help="write activation evidence; requires successful --verify")
    parser.add_argument("--fresh", action="store_true",
                        help="explicit fresh install; activation requires an empty legacy source")
    parser.add_argument("--cutover-check", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    try:
        legacy = _absolute(
            args.legacy_home or os.environ.get("OC_LEGACY_HERMES_HOME")
            or os.environ.get("HERMES_HOME"), label="legacy home",
            fallback=(REPO / "hermes-home").resolve())
        target_value = args.storage_root or os.environ.get("OC_STORAGE_ROOT")
        mutating = (args.copy or args.final_copy or args.verify
                    or args.activate or args.cutover_check)
        target = _absolute(target_value, label="storage root",
                           fallback=None if mutating else (REPO / "oc-storage").resolve())
    except ValueError as exc:
        parser.error(str(exc))
    catalog = StorageCatalog(storage_root=target)
    plan = discover(legacy, catalog)
    report: dict[str, Any] = {"inventory": plan.inventory()}

    dry_rows = None
    if args.dry_run:
        dry_rows = [{"source": str(item.source), "target": str(item.target)}
                    for item in sorted(plan.files, key=lambda move: str(move.source))]
        report["dry_run"] = dry_rows
    try:
        if args.copy and args.final_copy:
            raise RuntimeError("--copy and --final-copy are mutually exclusive")
        if args.final_copy and not args.verify:
            raise RuntimeError("--final-copy requires explicit --verify")
        if args.copy:
            report["copy"] = copy_plan(plan)
        if args.final_copy:
            active = ((read_activation(catalog).get("scopes") or {})
                      .get(MEMORY_WORK_SCOPE))
            if isinstance(active, dict) and active.get("status") == "verified":
                raise RuntimeError("activated memory-work scope cannot be final-copied")
            report["final_copy"] = copy_plan(plan, final=True)
        if args.verify or args.activate or args.cutover_check:
            report["verify"] = verify_plan(plan, catalog)
        if args.activate:
            if not args.verify:
                raise RuntimeError("--activate requires explicit --verify")
            if not report["verify"]["ok"]:
                raise RuntimeError("verification failed; refusing activation")
            if args.fresh and plan.files:
                raise RuntimeError("--fresh requires an empty legacy source")
            if not args.fresh and not plan.files:
                raise RuntimeError("empty source requires explicit --fresh")
            report["activation"] = activate_scope(
                MEMORY_WORK_SCOPE, mode="fresh" if args.fresh else "migrated",
                source_digest=plan.digest(),
                evidence={"files": len(plan.files), "bytes": plan.bytes,
                          "projects": len(plan.projects), "units": len(plan.units),
                          "cards": plan.cards}, value=catalog)
        if args.cutover_check:
            errors = list(report["verify"]["errors"])
            try:
                active = require_activation(MEMORY_WORK_SCOPE, catalog)
                if active.get("source_digest") != plan.digest():
                    errors.append("activation digest does not match current legacy source")
            except StorageActivationError as exc:
                errors.append(str(exc))
            report["cutover_check"] = {"ok": not errors, "errors": errors,
                                       "scope": MEMORY_WORK_SCOPE}
    except (OSError, RuntimeError, StorageActivationError) as exc:
        report["operation_error"] = str(exc)

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
    else:
        _render_human(report, dry_run=dry_rows)
        if report.get("operation_error"):
            print("ERROR operation: %s" % report["operation_error"])
    failed = bool(plan.errors or report.get("operation_error"))
    if "verify" in report:
        failed = failed or not report["verify"]["ok"]
    if "cutover_check" in report:
        failed = failed or not report["cutover_check"]["ok"]
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
