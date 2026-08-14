"""Verified migration primitives for OC-owned data outside Memory/Work Unit.

Provider-native Hermes data is deliberately absent from this inventory.  It
stays a separate authority and is moved as an opaque provider home during the
deployment cutover, not reclassified as OC domain data here.
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import stat
import tempfile
import urllib.parse
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .api import StorageCatalog
from .model import StorageLocationError


_PROJECT_FILES = {"project.yaml": "project.registry", "squad.yaml": "project.squad",
                  "about.yaml": "project.about"}
_PROJECT_TREES = {"docs": "project.docs", "notes": "project.notes",
                  "resources": "project.resources"}
_LEDGER_FILES = {
    "resource-usage.jsonl": "ledger.usage",
    "usage-sweep-state.json": "ledger.usage",
    "gateway-usage-state.json": "ledger.usage",
    "hermes-usage-state.json": "ledger.usage",
    ".oc-candidates.json": "ledger.reflux",
    ".oc-suggestions.json": "team.operations",
    ".oc-team-drafts.json": "team.operations",
}
_IGNORED_PROJECT_ENTRIES = {
    ".registry.lock", "workitems", "work-leases.json", "work-leases.json.lock",
    "resource-usage.jsonl.tmp",
}
_BUSINESS_DB_EXCLUDES = {"export_state"}


@dataclass(frozen=True)
class CoreFile:
    source: Path
    target: Path
    category: str
    size: int
    sha256: str


@dataclass(frozen=True)
class CoreDatabase:
    source: Path
    target: Path
    principal: str
    fingerprint: dict[str, Any]


@dataclass
class CorePlan:
    legacy_home: Path
    storage_root: Path
    default_principal: str
    directories: list[tuple[Path, Path]] = field(default_factory=list)
    files: list[CoreFile] = field(default_factory=list)
    databases: list[CoreDatabase] = field(default_factory=list)
    scan_roots: set[Path] = field(default_factory=set)
    ignored: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def digest(self) -> str:
        digest = hashlib.sha256()
        for source, _ in sorted(set(self.directories), key=lambda pair: str(pair[0])):
            digest.update(("D\0%s\n" % source.relative_to(self.legacy_home).as_posix()).encode())
        for item in sorted(self.files, key=lambda row: str(row.source)):
            relative = item.source.relative_to(self.legacy_home).as_posix()
            digest.update(("F\0%s\0%d\0%s\n" %
                           (relative, item.size, item.sha256)).encode())
        for item in sorted(self.databases, key=lambda row: row.principal):
            relative = item.source.relative_to(self.legacy_home).as_posix()
            digest.update(("S\0%s\0%s\0%s\n" % (
                item.principal, relative, item.fingerprint["business_digest"])).encode())
        return "sha256:" + digest.hexdigest()

    @property
    def bytes(self) -> int:
        return sum(item.size for item in self.files) + sum(
            item.source.stat().st_size for item in self.databases if item.source.exists())

    def inventory(self) -> dict[str, Any]:
        return {
            "scope": "oc-core", "legacy_home": str(self.legacy_home),
            "storage_root": str(self.storage_root),
            "default_principal": self.default_principal,
            "principals": sorted(item.principal for item in self.databases),
            "files": len(self.files), "databases": len(self.databases),
            "directories": len(set(self.directories)), "bytes": self.bytes,
            "source_digest": self.digest(), "ignored": sorted(self.ignored),
            "errors": list(self.errors),
            "database_fingerprints": {
                item.principal: item.fingerprint for item in self.databases},
        }


def _hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _quote_identifier(value: str) -> str:
    return '"%s"' % value.replace('"', '""')


def _encode_value(value: Any) -> dict[str, Any]:
    if value is None:
        return {"type": "null"}
    if isinstance(value, bytes):
        return {"type": "blob", "sha256": hashlib.sha256(value).hexdigest(),
                "bytes": len(value)}
    return {"type": type(value).__name__, "value": value}


def _fingerprint_connection(connection: sqlite3.Connection) -> dict[str, Any]:
    integrity = str(connection.execute("PRAGMA integrity_check").fetchone()[0])
    version = int(connection.execute("PRAGMA user_version").fetchone()[0])
    schemas = connection.execute(
        "SELECT name, sql FROM sqlite_master WHERE type='table' "
        "AND name NOT LIKE 'sqlite_%' ORDER BY name").fetchall()
    tables: dict[str, Any] = {}
    business: dict[str, Any] = {"user_version": version, "tables": {}}
    for name, sql in schemas:
        rows = connection.execute("SELECT * FROM %s" % _quote_identifier(name)).fetchall()
        encoded = [[_encode_value(value) for value in row] for row in rows]
        encoded.sort(key=lambda row: json.dumps(row, sort_keys=True, ensure_ascii=False))
        table = {"schema": sql or "", "rows": encoded, "count": len(encoded)}
        tables[name] = {"count": len(encoded)}
        if name not in _BUSINESS_DB_EXCLUDES:
            business["tables"][name] = table
    payload = json.dumps(business, sort_keys=True, ensure_ascii=False,
                         separators=(",", ":")).encode("utf-8")
    schema_payload = json.dumps(
        {name: sql or "" for name, sql in schemas}, sort_keys=True,
        separators=(",", ":")).encode("utf-8")
    return {"integrity": integrity, "user_version": version, "tables": tables,
            "business_digest": "sha256:" + hashlib.sha256(payload).hexdigest(),
            "schema_digest": "sha256:" + hashlib.sha256(schema_payload).hexdigest()}


def sqlite_fingerprint(path: Path) -> dict[str, Any]:
    uri = "file:%s?mode=ro" % urllib.parse.quote(os.fspath(path), safe="/")
    connection = sqlite3.connect(uri, uri=True, timeout=10)
    try:
        connection.execute("BEGIN")
        return _fingerprint_connection(connection)
    finally:
        connection.close()


def _regular(path: Path, errors: list[str]) -> bool:
    try:
        info = path.lstat()
    except OSError as exc:
        errors.append("cannot stat %s: %s" % (path, exc))
        return False
    if stat.S_ISLNK(info.st_mode):
        errors.append("symlink is forbidden in authority migration: %s" % path)
        return False
    if not stat.S_ISREG(info.st_mode):
        errors.append("non-regular authority file is forbidden: %s" % path)
        return False
    return True


def _add_file(plan: CorePlan, source: Path, target: Path, category: str) -> None:
    if not _regular(source, plan.errors):
        return
    if any(item.target == target and item.source != source for item in plan.files):
        plan.errors.append("multiple legacy files map to one target: %s" % target)
        return
    plan.files.append(CoreFile(source, target, category, source.stat().st_size, _hash(source)))


def _add_tree(plan: CorePlan, source: Path, target: Path, category: str) -> None:
    if source.is_symlink() or not source.is_dir():
        plan.errors.append("authority tree must be a real directory: %s" % source)
        return
    plan.directories.append((source, target))
    plan.scan_roots.add(target)
    for current, dirnames, filenames in os.walk(source, followlinks=False):
        base = Path(current)
        safe = []
        for name in sorted(dirnames):
            child = base / name
            if child.is_symlink():
                plan.errors.append("symlink directory is forbidden: %s" % child)
            else:
                safe.append(name)
                plan.directories.append((child, target / child.relative_to(source)))
        dirnames[:] = safe
        for name in sorted(filenames):
            child = base / name
            _add_file(plan, child, target / child.relative_to(source), category)


def _add_database(plan: CorePlan, source: Path, principal: str,
                  catalog: StorageCatalog) -> None:
    if not _regular(source, plan.errors):
        return
    try:
        target = catalog.location("recovery.legacy-runtime-db", principal=principal,
                                  purpose="recovery").path
    except StorageLocationError as exc:
        plan.errors.append("invalid database principal %r: %s" % (principal, exc))
        return
    if any(item.principal == principal for item in plan.databases):
        plan.errors.append("multiple legacy databases map to principal %s" % principal)
        return
    try:
        fingerprint = sqlite_fingerprint(source)
    except (OSError, sqlite3.DatabaseError) as exc:
        plan.errors.append("cannot fingerprint SQLite source %s: %s" % (source, exc))
        return
    if fingerprint["integrity"] != "ok":
        plan.errors.append("SQLite integrity_check failed for %s: %s" %
                           (source, fingerprint["integrity"]))
        return
    plan.databases.append(CoreDatabase(source, target, principal, fingerprint))


def discover_core(legacy_home: Path, catalog: StorageCatalog,
                  default_principal: str) -> CorePlan:
    legacy = legacy_home.resolve()
    plan = CorePlan(legacy, catalog.instance_root, default_principal)
    root_db = legacy / "oc.db"
    if root_db.exists() or root_db.is_symlink():
        _add_database(plan, root_db, default_principal, catalog)
    users = legacy / "users"
    if users.is_dir() and not users.is_symlink():
        for user in sorted(users.iterdir(), key=lambda path: path.name):
            candidate = user / "oc.db"
            if candidate.exists() or candidate.is_symlink():
                _add_database(plan, candidate, user.name, catalog)

    platform = legacy / "_platform"
    if platform.exists() or platform.is_symlink():
        if platform.is_symlink() or not platform.is_dir():
            plan.errors.append("platform authority must be a real directory: %s" % platform)
        else:
            target_root = catalog.container_path("platform.users", purpose="admin")
            plan.scan_roots.add(target_root)
            for entry in sorted(platform.iterdir(), key=lambda path: path.name):
                if entry.name in {".lock", ".ownership.lock"}:
                    plan.ignored.append(str(entry.relative_to(legacy)) + " (runtime lock)")
                elif entry.name == "users.json":
                    _add_file(plan, entry, catalog.location(
                        "platform.users", purpose="admin").path, "platform")
                elif entry.name == "ownership.json":
                    _add_file(plan, entry, catalog.location(
                        "platform.ownership", purpose="admin").path, "platform")
                elif entry.name.endswith(".initial-password") and entry.is_file():
                    plan.ignored.append(str(entry.relative_to(legacy)) +
                                        " (bootstrap secret excluded; secure disposal required)")
                else:
                    plan.errors.append("unclassified platform entry: %s" % entry)

    projects = legacy / "projects"
    if projects.exists() and (projects.is_symlink() or not projects.is_dir()):
        plan.errors.append("projects authority must be a real directory: %s" % projects)
    elif projects.is_dir():
        for project in sorted(projects.iterdir(), key=lambda path: path.name):
            if project.is_file() and project.name == "README.md":
                plan.ignored.append(str(project.relative_to(legacy)) +
                                    " (legacy registry documentation)")
                continue
            if project.is_symlink() or not project.is_dir():
                plan.errors.append("project entry must be a real directory: %s" % project)
                continue
            try:
                catalog.location("project.registry", project=project.name, purpose="admin")
            except StorageLocationError as exc:
                plan.errors.append("invalid project authority %s: %s" % (project, exc))
                continue
            for entry in sorted(project.iterdir(), key=lambda path: path.name):
                if entry.name in _PROJECT_FILES and entry.is_file():
                    _add_file(plan, entry, catalog.location(
                        _PROJECT_FILES[entry.name], project=project.name,
                        purpose="admin").path, "project")
                elif entry.name in _PROJECT_TREES and entry.is_dir():
                    _add_tree(plan, entry, catalog.location(
                        _PROJECT_TREES[entry.name], project=project.name,
                        purpose="admin").path, "project-resource")
                elif (entry.name in _LEDGER_FILES and entry.is_file()
                      and project.name == "one-creator"):
                    store_id = _LEDGER_FILES[entry.name]
                    _add_file(plan, entry, catalog.container_path(
                        store_id, purpose="admin") / entry.name, "ledger")
                    plan.scan_roots.add(catalog.container_path(store_id, purpose="admin"))
                elif entry.name == ".oc-suggestions.json" and entry.is_file():
                    _add_file(plan, entry, catalog.location(
                        "project.suggestions", project=project.name,
                        purpose="admin").path, "project-suggestions")
                elif entry.name == "memory.md" and entry.is_file():
                    canonical = legacy / "memory" / project.name / "memory.md"
                    if not canonical.is_file():
                        plan.errors.append("legacy project Memory has no canonical successor: %s" % entry)
                    else:
                        text = canonical.read_text(encoding="utf-8")
                        if text.startswith("---\n") and "\n---\n" in text:
                            text = text.split("\n---\n", 1)[1]
                        if entry.read_text(encoding="utf-8").rstrip() != text.rstrip():
                            plan.errors.append("legacy/canonical project Memory content diverges: %s" % entry)
                        else:
                            plan.ignored.append(str(entry.relative_to(legacy)) +
                                                " (superseded by canonical memory/ tree)")
                elif entry.name in _IGNORED_PROJECT_ENTRIES:
                    reason = {
                        "workitems": "re-generated recovery export",
                        "work-leases.json": "retired JSON lease projection; oc.db is authority",
                        "work-leases.json.lock": "retired runtime lock",
                        "resource-usage.jsonl.tmp": "runtime temporary file",
                    }.get(entry.name, "runtime lock")
                    plan.ignored.append(str(entry.relative_to(legacy)) + " (%s)" % reason)
                else:
                    plan.errors.append("unclassified OC project entry: %s" % entry)

    common = legacy / "resources"
    if common.exists() or common.is_symlink():
        _add_tree(plan, common, catalog.location(
            "resource.common", purpose="admin").path, "common-resource")
    audit = legacy / "audit"
    if audit.exists() or audit.is_symlink():
        _add_tree(plan, audit, catalog.location(
            "ledger.audit", purpose="admin").path, "audit")
    for reflux in (legacy / "memory/.reflux", legacy / "reflux"):
        if reflux.exists() or reflux.is_symlink():
            _add_tree(plan, reflux, catalog.location(
                "ledger.reflux", purpose="admin").path, "reflux")
    old_records = legacy / "memories/records/index.jsonl"
    if old_records.exists() or old_records.is_symlink():
        plan.ignored.append(str(old_records.relative_to(legacy)) +
                            " (re-generated recovery export)")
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
            raise RuntimeError("unsafe target directory component: %s" % current)


def _copy_file(root: Path, item: CoreFile, *, replace: bool = False) -> str:
    _safe_mkdir(root, item.target.parent)
    replacing = False
    if item.target.exists() or item.target.is_symlink():
        if item.target.is_symlink() or not item.target.is_file():
            raise RuntimeError("unsafe existing target: %s" % item.target)
        if _hash(item.target) == item.sha256:
            return "identical"
        if not replace:
            raise RuntimeError("target exists with different content: %s" % item.target)
        replacing = True
    mode = stat.S_IMODE(item.source.stat().st_mode) & 0o766
    fd, temporary = tempfile.mkstemp(prefix=".oc-migrate-", dir=item.target.parent)
    try:
        os.fchmod(fd, mode or 0o600)
        digest = hashlib.sha256()
        with os.fdopen(fd, "wb") as output, item.source.open("rb") as source:
            fd = -1
            for block in iter(lambda: source.read(1024 * 1024), b""):
                digest.update(block)
                output.write(block)
            output.flush()
            os.fsync(output.fileno())
        if digest.hexdigest() != item.sha256:
            raise RuntimeError("source changed during copy: %s" % item.source)
        if replacing:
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
        return "refreshed" if replacing else "copied"
    finally:
        if fd >= 0:
            os.close(fd)
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass


def _copy_database(plan: CorePlan, item: CoreDatabase, *, replace: bool = False) -> str:
    _safe_mkdir(plan.storage_root, item.target.parent)
    current = sqlite_fingerprint(item.source)
    if current["business_digest"] != item.fingerprint["business_digest"]:
        raise RuntimeError("SQLite source changed after inventory: %s" % item.source)
    replacing = False
    if item.target.exists() or item.target.is_symlink():
        if item.target.is_symlink() or not item.target.is_file():
            raise RuntimeError("unsafe existing SQLite target: %s" % item.target)
        target = sqlite_fingerprint(item.target)
        if target["business_digest"] == current["business_digest"]:
            return "identical"
        if not replace:
            raise RuntimeError("SQLite target exists with different business state: %s" % item.target)
        replacing = True
    fd, temporary = tempfile.mkstemp(prefix=".oc-db-migrate-", dir=item.target.parent)
    os.close(fd)
    source_uri = "file:%s?mode=ro" % urllib.parse.quote(os.fspath(item.source), safe="/")
    source = sqlite3.connect(source_uri, uri=True, timeout=10)
    destination = sqlite3.connect(temporary)
    try:
        source.execute("BEGIN")
        snapshot = _fingerprint_connection(source)
        if snapshot["business_digest"] != item.fingerprint["business_digest"]:
            raise RuntimeError("SQLite source changed during copy: %s" % item.source)
        source.backup(destination)
        destination.commit()
    finally:
        destination.close()
        source.close()
    with open(temporary, "rb") as stream:
        os.fsync(stream.fileno())
    if replacing:
        os.replace(temporary, item.target)
    else:
        try:
            os.link(temporary, item.target)
        except FileExistsError as exc:
            raise RuntimeError("SQLite target appeared during copy: %s" % item.target) from exc
        finally:
            os.unlink(temporary)
    directory_fd = os.open(item.target.parent,
                           os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try:
        os.fsync(directory_fd)
    finally:
        os.close(directory_fd)
    return "refreshed" if replacing else "copied"


def copy_core(plan: CorePlan, *, final: bool = False) -> dict[str, int]:
    if plan.errors:
        raise RuntimeError("inventory has errors; refusing to copy")
    result = {"directories_created": 0, "files_copied": 0,
              "files_refreshed": 0, "files_already_identical": 0,
              "databases_copied": 0, "databases_refreshed": 0,
              "databases_already_identical": 0}
    for _, target in sorted(set(plan.directories), key=lambda pair: len(pair[1].parts)):
        existed = target.exists()
        _safe_mkdir(plan.storage_root, target)
        result["directories_created"] += 0 if existed else 1
    for item in sorted(plan.files, key=lambda row: str(row.target)):
        outcome = _copy_file(plan.storage_root, item, replace=final)
        result[{"copied": "files_copied", "refreshed": "files_refreshed",
                "identical": "files_already_identical"}[outcome]] += 1
    for item in sorted(plan.databases, key=lambda row: row.principal):
        outcome = _copy_database(plan, item, replace=final)
        result[{"copied": "databases_copied", "refreshed": "databases_refreshed",
                "identical": "databases_already_identical"}[outcome]] += 1
    return result


def _files_under(root: Path, errors: list[str]) -> set[Path]:
    found: set[Path] = set()
    if not root.exists():
        return found
    if root.is_symlink() or not root.is_dir():
        errors.append("target authority root is unsafe: %s" % root)
        return found
    for current, dirnames, filenames in os.walk(root, followlinks=False):
        base = Path(current)
        safe = []
        for name in dirnames:
            child = base / name
            if child.is_symlink():
                errors.append("target symlink directory is forbidden: %s" % child)
            else:
                safe.append(name)
        dirnames[:] = safe
        for name in filenames:
            child = base / name
            if child.is_symlink():
                errors.append("target symlink file is forbidden: %s" % child)
            found.add(child)
    return found


def verify_core(plan: CorePlan, catalog: StorageCatalog) -> dict[str, Any]:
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
    scanned: set[Path] = set()
    for root in sorted(plan.scan_roots):
        scanned.update(_files_under(root, errors))
    errors.extend("target contains a file absent from legacy source: %s" % path
                  for path in sorted(scanned - expected))
    for item in plan.databases:
        if item.target.is_symlink() or not item.target.is_file():
            errors.append("SQLite target missing or unsafe: %s" % item.target)
            continue
        try:
            target = sqlite_fingerprint(item.target)
        except (OSError, sqlite3.DatabaseError) as exc:
            errors.append("cannot fingerprint SQLite target %s: %s" % (item.target, exc))
            continue
        if target["integrity"] != "ok":
            errors.append("SQLite target integrity_check failed: %s" % item.target)
        if target["user_version"] != item.fingerprint["user_version"]:
            errors.append("SQLite user_version mismatch: %s" % item.target)
        if target["business_digest"] != item.fingerprint["business_digest"]:
            errors.append("SQLite business state mismatch: %s" % item.target)
    refreshed = discover_core(plan.legacy_home, catalog, plan.default_principal)
    if refreshed.digest() != plan.digest():
        errors.append("legacy OC core changed during inventory/copy/verify")
    return {"ok": not errors, "verified_files": len(plan.files),
            "verified_directories": len(set(plan.directories)),
            "verified_databases": len(plan.databases),
            "source_digest": plan.digest(), "errors": errors}


def _brain_export_modules(catalog: StorageCatalog):
    repo = Path(__file__).resolve().parent.parent
    brain = repo / "brain-mcp"
    for path in (repo, brain):
        if str(path) not in sys.path:
            sys.path.insert(0, str(path))
    import _paths  # noqa: F401
    import oc_export
    import oc_store
    import storage_port
    if not storage_port.configured():
        storage_port.configure(catalog)
    return oc_export, oc_store


def export_recovery(plan: CorePlan, catalog: StorageCatalog) -> dict[str, Any]:
    """Regenerate text recovery material from each copied DB authority."""
    oc_export, oc_store = _brain_export_modules(catalog)
    saved = os.environ.get("OC_MCP_PRINCIPAL")
    results = {}
    try:
        for item in sorted(plan.databases, key=lambda row: row.principal):
            if not item.target.is_file():
                raise RuntimeError("cannot export missing SQLite target: %s" % item.target)
            os.environ["OC_MCP_PRINCIPAL"] = item.principal
            workitems = catalog.location(
                "recovery.workitem-export", principal=item.principal,
                purpose="recovery").path
            records = catalog.location(
                "recovery.record-export", principal=item.principal,
                purpose="recovery").path
            _safe_mkdir(plan.storage_root, workitems)
            _safe_mkdir(plan.storage_root, records)
            connection = sqlite3.connect(os.fspath(item.target))
            connection.row_factory = sqlite3.Row
            try:
                results[item.principal] = oc_export.export_all(connection)
            finally:
                connection.close()
    finally:
        if saved is None:
            os.environ.pop("OC_MCP_PRINCIPAL", None)
        else:
            os.environ["OC_MCP_PRINCIPAL"] = saved
    return results


def verify_recovery(plan: CorePlan, catalog: StorageCatalog) -> dict[str, Any]:
    """Replay the final recovery trees and compare WorkItem/Record state hashes."""
    oc_export, oc_store = _brain_export_modules(catalog)
    saved = os.environ.get("OC_MCP_PRINCIPAL")
    errors = []
    results = {}
    try:
        for item in sorted(plan.databases, key=lambda row: row.principal):
            os.environ["OC_MCP_PRINCIPAL"] = item.principal
            source = sqlite3.connect(os.fspath(item.target))
            source.row_factory = sqlite3.Row
            try:
                before = oc_export.state_hash(source)
            finally:
                source.close()
            with tempfile.TemporaryDirectory(prefix="oc-recovery-replay-") as temporary:
                replica_path = os.path.join(temporary, "replica.db")
                oc_store.reset_init_cache()
                with oc_store.connect_closing(replica_path) as replica:
                    workitems = oc_export.import_workitems(replica)
                    records = oc_export.import_records(replica)
                    after = oc_export.state_hash(replica)
                item_errors = list(workitems["errors"]) + list(records["errors"])
                if before != after:
                    item_errors.append({"error": "replayed business state hash mismatch"})
                if item_errors:
                    errors.append("recovery replay failed for %s: %s" %
                                  (item.principal, item_errors[:10]))
                results[item.principal] = {
                    "ok": not item_errors, "before": before, "after": after,
                    "workitems": workitems["imported"], "records": records["imported"],
                    "errors": item_errors[:10],
                }
    finally:
        oc_store.reset_init_cache()
        if saved is None:
            os.environ.pop("OC_MCP_PRINCIPAL", None)
        else:
            os.environ["OC_MCP_PRINCIPAL"] = saved
    return {"ok": not errors, "principals": results, "errors": errors}
