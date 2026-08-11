"""Opaque, verified custody migration for the native Hermes provider home.

OC owns the provider home's location and lifecycle, not its internal schema.
The migration therefore preserves regular files, directories and symlink text
without interpreting provider-private content.  OC-owned legacy authorities,
retired Kanban state, old Git metadata and rebuildable caches are excluded at
the top-level boundary so they cannot silently re-enter through the provider.
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import stat
import tempfile
from datetime import datetime, timezone
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .api import StorageCatalog


_EXCLUDED_TOP_LEVEL = {
    # OC authority is migrated by memory-work / oc-core.
    "_platform": "OC platform authority",
    "audit": "OC audit authority",
    "cockpit": "retired OC cockpit state",
    "memory": "OC project Memory and Work Units",
    "projects": "OC project authority",
    "reflux": "OC learning ledger",
    "resources": "OC resource authority",
    # Kanban has moved to Backlog and must not hitch a ride back into Hermes.
    "kanban": "retired Hermes Kanban tree",
    "kanban.db": "retired Hermes Kanban database",
    "kanban.db-shm": "retired Hermes Kanban database sidecar",
    "kanban.db-wal": "retired Hermes Kanban database sidecar",
    "kanban.db.init.lock": "retired Hermes Kanban runtime lock",
    # Old transport/rebuildable material is not provider authority.
    ".git": "legacy provider-home Git transport",
    "audio_cache": "rebuildable provider cache",
    "cache": "rebuildable provider cache",
    "image_cache": "rebuildable provider cache",
    "logs": "rebuildable provider logs",
    "models_dev_cache.json": "rebuildable model catalog cache",
    "tmp": "ephemeral provider files",
}


def _excluded(name: str) -> str | None:
    if name in _EXCLUDED_TOP_LEVEL:
        return _EXCLUDED_TOP_LEVEL[name]
    if name == "oc.db" or name.startswith("oc.db-"):
        return "OC runtime database authority"
    if name.startswith("profiles.predeploy.") and name.endswith(".tgz"):
        return "legacy local profile archive"
    if name.endswith(".pid") or name.endswith(".lock") or ".lock.stale-" in name:
        return "ephemeral provider process marker"
    return None


def _hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


@dataclass(frozen=True)
class ProviderNode:
    source: Path
    target: Path
    kind: str
    mode: int
    size: int = 0
    sha256: str = ""
    link: str = ""


@dataclass
class ProviderPlan:
    source_home: Path
    target_home: Path
    storage_root: Path
    directories: list[tuple[Path, Path, int]] = field(default_factory=list)
    nodes: list[ProviderNode] = field(default_factory=list)
    excluded: list[str] = field(default_factory=list)
    excluded_entries: list[tuple[Path, str]] = field(default_factory=list,
                                                        repr=False)
    errors: list[str] = field(default_factory=list)

    @property
    def bytes(self) -> int:
        return sum(node.size for node in self.nodes if node.kind == "file")

    def digest(self) -> str:
        digest = hashlib.sha256()
        for source, _, mode in sorted(self.directories, key=lambda row: str(row[0])):
            relative = source.relative_to(self.source_home).as_posix()
            digest.update(("D\0%s\0%o\n" % (relative, mode)).encode())
        for node in sorted(self.nodes, key=lambda row: str(row.source)):
            relative = node.source.relative_to(self.source_home).as_posix()
            value = node.sha256 if node.kind == "file" else node.link
            digest.update(("%s\0%s\0%o\0%d\0%s\n" %
                           (node.kind, relative, node.mode, node.size, value)).encode())
        return "sha256:" + digest.hexdigest()

    def inventory(self) -> dict[str, Any]:
        return {
            "scope": "provider-hermes",
            "source_home": str(self.source_home),
            "target_home": str(self.target_home),
            "directories": len(self.directories),
            "files": sum(node.kind == "file" for node in self.nodes),
            "symlinks": sum(node.kind == "symlink" for node in self.nodes),
            "bytes": self.bytes,
            "source_digest": self.digest(),
            "excluded": sorted(self.excluded),
            "errors": list(self.errors),
        }


def _walk(plan: ProviderPlan, source: Path, target: Path) -> None:
    try:
        info = source.lstat()
    except OSError as exc:
        plan.errors.append("cannot stat provider entry %s: %s" % (source, exc))
        return
    mode = stat.S_IMODE(info.st_mode)
    if stat.S_ISLNK(info.st_mode):
        try:
            link = os.readlink(source)
        except OSError as exc:
            plan.errors.append("cannot read provider symlink %s: %s" % (source, exc))
            return
        plan.nodes.append(ProviderNode(source, target, "symlink", mode, link=link))
        return
    if stat.S_ISREG(info.st_mode):
        try:
            digest = _hash(source)
        except OSError as exc:
            plan.errors.append("cannot hash provider file %s: %s" % (source, exc))
            return
        plan.nodes.append(ProviderNode(source, target, "file", mode,
                                       size=info.st_size, sha256=digest))
        return
    if not stat.S_ISDIR(info.st_mode):
        plan.errors.append("unsupported provider entry type: %s" % source)
        return
    plan.directories.append((source, target, mode))
    try:
        children = sorted(source.iterdir(), key=lambda path: path.name)
    except OSError as exc:
        plan.errors.append("cannot list provider directory %s: %s" % (source, exc))
        return
    for child in children:
        _walk(plan, child, target / child.name)


def discover_provider(source_home: Path, catalog: StorageCatalog) -> ProviderPlan:
    source_input = Path(source_home).expanduser()
    source = source_input.resolve()
    target = catalog.provider_home("hermes").path
    plan = ProviderPlan(source, target, catalog.instance_root)
    if source_input.is_symlink() or not source.is_dir():
        plan.errors.append("Hermes source home must be a real directory: %s" % source)
        return plan
    try:
        entries = sorted(source.iterdir(), key=lambda path: path.name)
    except OSError as exc:
        plan.errors.append("cannot list Hermes source home: %s" % exc)
        return plan
    for entry in entries:
        reason = _excluded(entry.name)
        if reason:
            plan.excluded.append("%s (%s)" % (entry.name, reason))
            plan.excluded_entries.append((entry, reason))
            continue
        _walk(plan, entry, target / entry.name)
    return plan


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
            raise RuntimeError("unsafe provider target directory: %s" % current)


def _fsync_dir(path: Path) -> None:
    descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _copy_file(plan: ProviderPlan, node: ProviderNode, *, replace: bool) -> str:
    _safe_mkdir(plan.storage_root, node.target.parent)
    replacing = False
    if node.target.exists() or node.target.is_symlink():
        if node.target.is_symlink() or not node.target.is_file():
            raise RuntimeError("unsafe existing provider target: %s" % node.target)
        if _hash(node.target) == node.sha256:
            return "identical"
        if not replace:
            raise RuntimeError("provider target differs from pre-copy source: %s" % node.target)
        replacing = True
    descriptor, temporary = tempfile.mkstemp(prefix=".provider-migrate-",
                                              dir=node.target.parent)
    try:
        os.fchmod(descriptor, node.mode or 0o600)
        digest = hashlib.sha256()
        with os.fdopen(descriptor, "wb") as output, node.source.open("rb") as source:
            descriptor = -1
            for block in iter(lambda: source.read(1024 * 1024), b""):
                digest.update(block)
                output.write(block)
            output.flush()
            os.fsync(output.fileno())
        if digest.hexdigest() != node.sha256:
            raise RuntimeError("provider source changed during copy: %s" % node.source)
        if replacing:
            os.replace(temporary, node.target)
        else:
            try:
                os.link(temporary, node.target)
            except FileExistsError as exc:
                raise RuntimeError("provider target appeared during copy: %s" % node.target) from exc
            os.unlink(temporary)
        _fsync_dir(node.target.parent)
        return "refreshed" if replacing else "copied"
    finally:
        if descriptor >= 0:
            os.close(descriptor)
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass


def _copy_symlink(plan: ProviderPlan, node: ProviderNode, *, replace: bool) -> str:
    _safe_mkdir(plan.storage_root, node.target.parent)
    if node.target.is_symlink():
        if os.readlink(node.target) == node.link:
            return "identical"
        if not replace:
            raise RuntimeError("provider symlink target differs: %s" % node.target)
    elif node.target.exists():
        if not replace:
            raise RuntimeError("provider symlink collides with target: %s" % node.target)
    else:
        try:
            os.symlink(node.link, node.target)
        except FileExistsError as exc:
            raise RuntimeError("provider target appeared during copy: %s" % node.target) from exc
        _fsync_dir(node.target.parent)
        return "copied"

    descriptor, temporary = tempfile.mkstemp(prefix=".provider-link-",
                                              dir=node.target.parent)
    os.close(descriptor)
    os.unlink(temporary)
    try:
        os.symlink(node.link, temporary)
        os.replace(temporary, node.target)
        _fsync_dir(node.target.parent)
        return "refreshed"
    finally:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass


def copy_provider(plan: ProviderPlan, *, final: bool = False) -> dict[str, int]:
    if plan.errors:
        raise RuntimeError("provider inventory has errors; refusing to copy")
    result = {"directories_created": 0, "files_copied": 0,
              "files_refreshed": 0, "files_already_identical": 0,
              "symlinks_copied": 0, "symlinks_refreshed": 0,
              "symlinks_already_identical": 0}
    for source, target, _ in sorted(plan.directories, key=lambda row: len(row[1].parts)):
        existed = target.exists() and not target.is_symlink()
        _safe_mkdir(plan.storage_root, target)
        result["directories_created"] += 0 if existed else 1
    for node in sorted(plan.nodes, key=lambda row: str(row.target)):
        outcome = (_copy_file(plan, node, replace=final) if node.kind == "file"
                   else _copy_symlink(plan, node, replace=final))
        prefix = "files" if node.kind == "file" else "symlinks"
        result["%s_%s" % (prefix, {"copied": "copied", "refreshed": "refreshed",
                                      "identical": "already_identical"}[outcome])] += 1
    # Tighten modes only after children exist; read-only source directories can
    # otherwise prevent their own population.
    for _, target, mode in sorted(plan.directories,
                                  key=lambda row: len(row[1].parts), reverse=True):
        os.chmod(target, mode)
    return result


def _target_nodes(root: Path) -> tuple[dict[Path, tuple[str, str]], set[Path], list[str]]:
    nodes: dict[Path, tuple[str, str]] = {}
    directories: set[Path] = set()
    errors: list[str] = []
    if not root.exists():
        return nodes, directories, errors
    if root.is_symlink() or not root.is_dir():
        return nodes, directories, ["provider target home is unsafe: %s" % root]
    for current, dirnames, filenames in os.walk(root, followlinks=False):
        base = Path(current)
        directories.add(base)
        safe = []
        for name in sorted(dirnames):
            child = base / name
            if child.is_symlink():
                nodes[child] = ("symlink", os.readlink(child))
            else:
                safe.append(name)
        dirnames[:] = safe
        for name in sorted(filenames):
            child = base / name
            if child.is_symlink():
                nodes[child] = ("symlink", os.readlink(child))
            elif child.is_file():
                nodes[child] = ("file", "")
            else:
                errors.append("unsupported provider target entry: %s" % child)
    return nodes, directories, errors


def verify_provider(plan: ProviderPlan, catalog: StorageCatalog, *,
                    refresh_source: bool = True) -> dict[str, Any]:
    errors = list(plan.errors)
    expected_dirs = {target for _, target, _ in plan.directories}
    expected_nodes = {node.target: node for node in plan.nodes}
    actual_nodes, actual_dirs, unsafe = _target_nodes(plan.target_home)
    errors.extend(unsafe)
    for source, target, mode in plan.directories:
        if target.is_symlink() or not target.is_dir():
            errors.append("provider directory missing or unsafe: %s" % target)
        elif stat.S_IMODE(target.stat().st_mode) != mode:
            errors.append("provider directory mode mismatch: %s" % target)
    for target, node in expected_nodes.items():
        actual = actual_nodes.get(target)
        if actual is None or actual[0] != node.kind:
            errors.append("provider target missing or wrong type: %s" % target)
        elif node.kind == "symlink" and actual[1] != node.link:
            errors.append("provider symlink mismatch: %s" % target)
        elif node.kind == "file":
            if _hash(target) != node.sha256:
                errors.append("provider file hash mismatch: %s" % target)
            elif stat.S_IMODE(target.stat().st_mode) != node.mode:
                errors.append("provider file mode mismatch: %s" % target)
    errors.extend("provider target contains stale file: %s" % path
                  for path in sorted(set(actual_nodes) - set(expected_nodes)))
    # The provider-home root itself is the declared container, not a source
    # directory, so compare its descendants only.
    errors.extend("provider target contains stale directory: %s" % path
                  for path in sorted(actual_dirs - expected_dirs - {plan.target_home}, reverse=True))
    if refresh_source:
        refreshed = discover_provider(plan.source_home, catalog)
        if refreshed.errors or refreshed.digest() != plan.digest():
            errors.append("Hermes provider source changed during inventory/copy/verify")
    return {"ok": not errors, "verified_directories": len(expected_dirs),
            "verified_files": sum(node.kind == "file" for node in plan.nodes),
            "verified_symlinks": sum(node.kind == "symlink" for node in plan.nodes),
            "source_digest": plan.digest(), "errors": errors}


def _path_present(path: Path) -> bool:
    try:
        path.lstat()
        return True
    except FileNotFoundError:
        return False


def _write_adoption_manifest(path: Path, plan: ProviderPlan) -> None:
    payload = {
        "format": "oc-storage-provider-adoption-v1",
        "provider": "hermes",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "source_home": str(plan.source_home),
        "target_home": str(plan.target_home),
        "source_digest": plan.digest(),
        "directories": len(plan.directories),
        "files": sum(node.kind == "file" for node in plan.nodes),
        "symlinks": sum(node.kind == "symlink" for node in plan.nodes),
        "bytes": plan.bytes,
        "quarantined": [
            {"name": source.name, "reason": reason}
            for source, reason in sorted(plan.excluded_entries,
                                         key=lambda item: item[0].name)
        ],
    }
    descriptor, temporary = tempfile.mkstemp(prefix=".adoption-", dir=path.parent)
    try:
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            descriptor = -1
            json.dump(payload, stream, ensure_ascii=False, indent=2, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        _fsync_dir(path.parent)
    finally:
        if descriptor >= 0:
            os.close(descriptor)
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass


def adopt_provider(plan: ProviderPlan, catalog: StorageCatalog) -> dict[str, Any]:
    """Adopt a stopped provider home with same-filesystem renames only.

    The complete legacy home first moves to the Catalog-owned provider address.
    Excluded OC/retired/rebuildable top-level entries then move into the declared
    recovery quarantine.  No file payload is copied.  Failures after the root
    rename trigger a best-effort rollback to the original source location.
    """

    if plan.errors:
        raise RuntimeError("provider inventory has errors; refusing adoption")
    if not plan.nodes:
        raise RuntimeError("empty Hermes source cannot be adopted")
    if _path_present(plan.target_home):
        raise RuntimeError("provider adoption target must not exist: %s" %
                           plan.target_home)
    quarantine = catalog.location("recovery.legacy-provider",
                                  purpose="recovery").path
    if _path_present(quarantine):
        raise RuntimeError("provider recovery quarantine must not exist: %s" %
                           quarantine)
    try:
        plan.source_home.relative_to(plan.storage_root.resolve())
    except ValueError:
        pass
    else:
        raise RuntimeError("legacy provider source must be outside OC_STORAGE_ROOT")

    contract = verify_hermes_contract(plan.source_home)
    if not contract["ok"]:
        raise RuntimeError("legacy Hermes contract is incomplete: %s" %
                           "; ".join(contract["errors"]))
    refreshed = discover_provider(plan.source_home, catalog)
    if (refreshed.errors or refreshed.digest() != plan.digest()
            or refreshed.excluded != plan.excluded):
        raise RuntimeError("Hermes provider source changed before adoption")

    _safe_mkdir(plan.storage_root, plan.target_home.parent)
    _safe_mkdir(plan.storage_root, quarantine.parent)
    devices = {
        plan.source_home.stat().st_dev,
        plan.target_home.parent.stat().st_dev,
        quarantine.parent.stat().st_dev,
    }
    if len(devices) != 1:
        raise RuntimeError("provider adoption requires one filesystem; copying is forbidden")

    # Preflight every post-rename destination before changing custody.
    for source, _ in plan.excluded_entries:
        if source.parent != plan.source_home or not _path_present(source):
            raise RuntimeError("excluded provider entry changed before adoption: %s" % source)
        destination = quarantine / source.name
        if _path_present(destination):
            raise RuntimeError("provider quarantine collision: %s" % destination)

    quarantine.mkdir(mode=0o700)
    _fsync_dir(quarantine.parent)
    root_moved = False
    quarantined: list[str] = []
    try:
        os.rename(plan.source_home, plan.target_home)
        root_moved = True
        _fsync_dir(plan.source_home.parent)
        _fsync_dir(plan.target_home.parent)
        for source, _ in sorted(plan.excluded_entries, key=lambda item: item[0].name):
            name = source.name
            os.rename(plan.target_home / name, quarantine / name)
            quarantined.append(name)
        _write_adoption_manifest(quarantine / "adoption.json", plan)
        _fsync_dir(plan.target_home)
        _fsync_dir(quarantine)
        verified = verify_provider(plan, catalog, refresh_source=False)
        contract = verify_hermes_contract(plan.target_home)
        if not verified["ok"] or not contract["ok"]:
            errors = verified["errors"] + contract["errors"]
            raise RuntimeError("adopted provider verification failed: %s" %
                               "; ".join(errors))
    except Exception as exc:
        rollback_errors: list[str] = []
        try:
            manifest = quarantine / "adoption.json"
            if _path_present(manifest):
                manifest.unlink()
            if root_moved:
                for name in reversed(quarantined):
                    os.rename(quarantine / name, plan.target_home / name)
                os.rename(plan.target_home, plan.source_home)
            quarantine.rmdir()
        except OSError as rollback_exc:
            rollback_errors.append(str(rollback_exc))
        message = str(exc)
        if rollback_errors:
            message += "; automatic rollback also failed: " + "; ".join(rollback_errors)
        raise RuntimeError(message) from exc

    return {
        "mode": "same-filesystem-rename",
        "payload_bytes_copied": 0,
        "source_removed": not _path_present(plan.source_home),
        "target_home": str(plan.target_home),
        "quarantine": str(quarantine),
        "quarantined_entries": sorted(quarantined),
        "source_digest": plan.digest(),
        "verify": verified,
        "contract": contract,
    }


def verify_hermes_contract(home: Path) -> dict[str, Any]:
    errors: list[str] = []
    for name in ("config.yaml", "SOUL.md"):
        path = home / name
        if path.is_symlink() or not path.is_file():
            errors.append("Hermes contract file missing or unsafe: %s" % name)
    for name in ("cron", "memories", "profiles", "sessions"):
        path = home / name
        if path.is_symlink() or not path.is_dir():
            errors.append("Hermes contract directory missing or unsafe: %s" % name)
    jobs = home / "cron/jobs.json"
    if jobs.exists() and (jobs.is_symlink() or not jobs.is_file()):
        errors.append("Hermes cron/jobs.json is unsafe")
    state = home / "state.db"
    if state.is_file() and not state.is_symlink():
        try:
            with sqlite3.connect("file:%s?mode=ro" % state, uri=True) as connection:
                integrity = str(connection.execute("PRAGMA integrity_check").fetchone()[0])
            if integrity != "ok":
                errors.append("Hermes state.db integrity_check: %s" % integrity)
        except sqlite3.DatabaseError as exc:
            errors.append("Hermes state.db cannot be opened: %s" % exc)
    return {"ok": not errors, "errors": errors}
