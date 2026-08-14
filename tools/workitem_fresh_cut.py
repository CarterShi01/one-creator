#!/usr/bin/env python3
"""Fail-closed P13 inventory, freeze, dry-run, and destructive fresh cut.

The central ``state/oc.db`` is always protected.  Legacy principal databases
remain in place: destructive mode removes only the manifest-bound WorkItem and
runtime rows from them.  Work Units and recovery exports are quarantined on the
same filesystem before database mutation and are only finalized after every
postcondition is verified.

Production manifests and receipts belong outside the business Git repository.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sqlite3
import stat
import subprocess
import sys
import tempfile
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path


REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))


SCHEMA = 2
KIND = "workitem-destructive-fresh-cut-deletion-manifest"
DRY_RUN_KIND = "workitem-fresh-cut-dry-run-receipt"
FREEZE_KIND = "workitem-fresh-cut-writer-freeze-receipt"
EXECUTION_KIND = "workitem-fresh-cut-execution-receipt"

_PROJECT = re.compile(r"^[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$")
_UNIT = re.compile(r"^wi_[a-z0-9][a-z0-9._-]{0,126}$")
_PRINCIPAL = re.compile(r"^[a-z][a-z0-9-]{0,30}[a-z0-9]$")
_WORK_REF = re.compile(r"^work://([^/]+)/([^/]+)$")

_LEGACY_TABLES = frozenset({
    "workitem", "record", "work_lease", "session", "run_event",
    "runner_execution", "runner_node", "runner_kick", "export_state",
})
_DELETE_KEYS = {
    "workitem": ("ref",),
    "work_lease": ("board", "card_id"),
    "run_event": ("id",),
    "runner_execution": ("execution_id",),
    "export_state": ("entity", "ref"),
}


class FreshCutError(RuntimeError):
    """A P13 precondition or verification failed."""


class InventoryError(FreshCutError):
    """Compatibility name retained for callers of the schema-1 tool."""


def _utcnow():
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _json_sha256(document):
    payload = json.dumps(document, ensure_ascii=False, sort_keys=True,
                         separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _safe_resolve(path, *, must_exist=False):
    value = Path(path).expanduser()
    if not value.is_absolute():
        raise FreshCutError("path must be absolute")
    return value.resolve(strict=must_exist)


def _is_within(path, root):
    try:
        Path(path).resolve(strict=False).relative_to(Path(root).resolve(strict=False))
        return True
    except ValueError:
        return False


def _quote(name):
    return '"%s"' % str(name).replace('"', '""')


def _tables(connection):
    return {row[0] for row in connection.execute(
        "SELECT name FROM sqlite_master WHERE type='table'").fetchall()}


def _columns(connection, table):
    return [row[1] for row in connection.execute(
        "PRAGMA table_info(%s)" % _quote(table)).fetchall()]


def _count(connection, table):
    if table not in _tables(connection):
        return 0
    return int(connection.execute("SELECT COUNT(*) FROM %s" % _quote(table)).fetchone()[0])


def _sqlite_content_sha256(connection):
    """Hash schema and row values without exposing database content."""
    digest = hashlib.sha256()
    tables = sorted(name for name in _tables(connection) if not name.startswith("sqlite_"))
    for table in tables:
        columns = _columns(connection, table)
        digest.update(json.dumps([table, columns], separators=(",", ":")).encode())
        query = "SELECT %s FROM %s ORDER BY rowid" % (
            ",".join(_quote(column) for column in columns), _quote(table))
        try:
            rows = connection.execute(query)
        except sqlite3.OperationalError:
            rows = connection.execute("SELECT %s FROM %s" % (
                ",".join(_quote(column) for column in columns), _quote(table)))
        for row in rows:
            values = []
            for value in row:
                if isinstance(value, bytes):
                    values.append({"blob_sha256": hashlib.sha256(value).hexdigest(),
                                   "bytes": len(value)})
                else:
                    values.append(value)
            digest.update(json.dumps(values, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":"), default=str).encode())
    return digest.hexdigest()


def _database_metadata(path):
    path = _safe_resolve(path, must_exist=True)
    if not path.is_file() or path.is_symlink():
        raise InventoryError("database is missing or unsafe")
    uri = "file:%s?mode=ro" % path.as_posix()
    try:
        with sqlite3.connect(uri, uri=True) as connection:
            connection.row_factory = sqlite3.Row
            integrity = str(connection.execute("PRAGMA integrity_check").fetchone()[0])
            if integrity != "ok":
                raise InventoryError("database integrity check failed")
            tables = _tables(connection)
            return {
                "path": str(path),
                "bytes": path.stat().st_size,
                "sha256": _sha256(path),
                "sqlite_content_sha256": _sqlite_content_sha256(connection),
                "sqlite_user_version": int(connection.execute(
                    "PRAGMA user_version").fetchone()[0]),
                "table_counts": {name: _count(connection, name) for name in sorted(tables)
                                 if not name.startswith("sqlite_")},
            }
    except sqlite3.DatabaseError as error:
        raise InventoryError("database cannot be read: %s" % error) from error


def _path_metadata(path, *, role=None, ref=None):
    path = _safe_resolve(path, must_exist=True)
    if path.is_symlink():
        raise InventoryError("symlink deletion target is forbidden")
    if path.is_file():
        result = {"kind": "file", "path": str(path), "bytes": path.stat().st_size,
                  "files": 1, "sha256": _sha256(path)}
    elif path.is_dir():
        digest = hashlib.sha256()
        total = files = 0
        directory_paths = []
        for current, directories, filenames in os.walk(path):
            current_path = Path(current)
            directories.sort()
            filenames.sort()
            for name in list(directories) + list(filenames):
                candidate = current_path / name
                if candidate.is_symlink():
                    raise InventoryError("symlink inside deletion target is forbidden")
            relative_dir = current_path.relative_to(path).as_posix()
            directory_paths.append(relative_dir)
            digest.update(("D\0%s\0" % relative_dir).encode())
            for name in filenames:
                candidate = current_path / name
                relative = candidate.relative_to(path).as_posix()
                size = candidate.stat().st_size
                file_digest = _sha256(candidate)
                digest.update(("F\0%s\0%d\0%s\0" %
                               (relative, size, file_digest)).encode())
                total += size
                files += 1
        result = {"kind": "directory", "path": str(path), "bytes": total,
                  "files": files, "directories": directory_paths,
                  "sha256": digest.hexdigest()}
    else:
        raise InventoryError("deletion target must be a regular file or directory")
    if role:
        result["role"] = role
    if ref:
        result["ref"] = ref
    return result


def _metadata_matches(expected, actual):
    keys = ("kind", "bytes", "files", "sha256") if "kind" in expected else (
        "bytes", "sha256", "sqlite_content_sha256", "sqlite_user_version", "table_counts")
    return all(expected.get(key) == actual.get(key) for key in keys)


def _work_unit_ref(document):
    context = document.get("context") or {}
    rows = [row for row in context.get("sources") or []
            if isinstance(row, dict) and row.get("id") == "work-unit"
            and row.get("kind") == "work-unit" and row.get("required") is True
            and not row.get("disabled") and row.get("ref")]
    return str(rows[0]["ref"]) if len(rows) == 1 else None


def _work_unit_parts(ref):
    match = _WORK_REF.fullmatch(str(ref or ""))
    if not match or not _PROJECT.fullmatch(match.group(1)) or not _UNIT.fullmatch(match.group(2)):
        return None
    return match.group(1), match.group(2)


def _unit_locations(projects_root, ref):
    parts = _work_unit_parts(ref)
    if not parts:
        return []
    project, unit = parts
    base = Path(projects_root, project, "work")
    candidates = [base / unit, base / "_archive" / unit]
    return [str(path.resolve()) for path in candidates if path.is_dir() and not path.is_symlink()]


def _artifact_refs(document):
    refs = set()
    direct = document.get("artifact_index_ref")
    if isinstance(direct, str) and direct:
        refs.add(direct)
    for source in (document.get("context") or {}).get("sources") or []:
        if not isinstance(source, dict):
            continue
        ref = source.get("ref")
        if isinstance(ref, str) and ref and "artifact" in str(
                source.get("kind") or source.get("id") or "").lower():
            refs.add(ref)
    return sorted(refs)


def _board_name(board_ref):
    value = str(board_ref or "")
    return value[len("kanban://"):] if value.startswith("kanban://") else ""


def _legacy_unit_ref_from_board(workitem_ref, board_ref):
    """Recover the pre-ContextProtocol Work Unit relation for cleanup only.

    Older principal DB rows predate the required ``context.sources`` binding,
    but their canonical Board identity was already exactly
    ``kanban://<project>/<unit>``.  Accept that relation only when both sides
    are canonical and the WorkItem project agrees; callers still require one
    and only one live/archive filesystem match.  This is deliberately local to
    P13 inventory and is never a business read fallback.
    """
    board = _board_name(board_ref)
    parts = board.split("/")
    item = str(workitem_ref or "").split("/")
    if (len(parts) != 2 or len(item) != 4 or item[:2] != ["workitem:", ""]
            or not _PROJECT.fullmatch(parts[0]) or not _UNIT.fullmatch(parts[1])
            or item[2] != parts[0] or not _UNIT.fullmatch(item[3])):
        return None
    return "work://%s/%s" % (parts[0], parts[1])


def _authority_aliases(authority_root, aliases):
    authority = Path(authority_root).resolve()
    result = []
    for raw in aliases or ():
        alias = _safe_resolve(raw, must_exist=False)
        if (alias == Path("/") or alias == authority
                or _is_within(alias, authority) or _is_within(authority, alias)):
            raise InventoryError("authority alias is too broad or overlaps OC_STORAGE_ROOT")
        if alias not in result:
            result.append(alias)
    return result


def _authority_path(stored_path, authority_root, aliases):
    """Map one explicitly declared container authority alias to the host root."""
    raw = _safe_resolve(stored_path, must_exist=False)
    authority = Path(authority_root).resolve()
    if _is_within(raw, authority):
        return raw
    matches = []
    for alias in aliases:
        try:
            relative = raw.relative_to(alias)
        except ValueError:
            continue
        candidate = (authority / relative).resolve(strict=False)
        if not _is_within(candidate, authority):
            raise InventoryError("authority alias mapping escapes OC_STORAGE_ROOT")
        matches.append(candidate)
    if len(matches) > 1 and len(set(matches)) != 1:
        raise InventoryError("stored path matches multiple authority aliases")
    return matches[0] if matches else raw


def _card_inventory(unit_path, root_card_ref):
    live = Path(unit_path, "backlog", "tasks")
    archived = Path(unit_path, "backlog", "archive", "tasks")
    cards = []
    malformed = []
    for root in (live, archived):
        if not root.is_dir():
            continue
        for path in sorted(root.glob("*.md")):
            try:
                text = path.read_text(encoding="utf-8")
            except (OSError, UnicodeError):
                malformed.append(str(path.resolve()))
                continue
            match = re.search(r"(?m)^id:\s*['\"]?([^'\"\s]+)", text)
            if not match:
                malformed.append(str(path.resolve()))
            else:
                cards.append({"id": match.group(1), "path": str(path.resolve()),
                              "archived": root == archived})
    root_id = str(root_card_ref or "").rsplit("/", 1)[-1] if root_card_ref else None
    return {
        "backlog_path": str(Path(unit_path, "backlog").resolve()),
        "live_tasks_path": str(live.resolve()),
        "archive_tasks_path": str(archived.resolve()),
        "card_count": len(cards),
        "root_card_id": root_id,
        "root_card_present": (sum(1 for card in cards if card["id"] == root_id) == 1
                              if root_id else None),
        "malformed_card_paths": malformed,
    }


def _read_workitems(connection):
    if "workitem" not in _tables(connection):
        return []
    columns = set(_columns(connection, "workitem"))
    if not {"ref", "doc"}.issubset(columns):
        raise InventoryError("workitem table has an unsupported shape")
    revision = "revision" if "revision" in columns else "0 AS revision"
    context = "context_json" if "context_json" in columns else "NULL AS context_json"
    return connection.execute(
        "SELECT ref,%s,doc,%s FROM workitem ORDER BY ref" %
        (revision, context)).fetchall()


def _protected_inventory(database, projects_root):
    metadata = _database_metadata(database)
    uri = "file:%s?mode=ro" % Path(database).resolve().as_posix()
    refs = []
    unresolved = []
    with sqlite3.connect(uri, uri=True) as connection:
        connection.row_factory = sqlite3.Row
        for row in _read_workitems(connection):
            try:
                document = json.loads(row["doc"])
            except (TypeError, json.JSONDecodeError) as error:
                raise InventoryError("central WorkItem document is invalid") from error
            # The central typed table keeps ContextProtocol in context_json;
            # legacy principal rows embedded it inside doc. Inventory must
            # reconstruct the business document before resolving Work Units.
            if document.get("context") is None and row["context_json"]:
                try:
                    document["context"] = json.loads(row["context_json"])
                except (TypeError, json.JSONDecodeError) as error:
                    raise InventoryError("central WorkItem context_json is invalid") from error
            unit_ref = _work_unit_ref(document)
            unit_paths = _unit_locations(projects_root, unit_ref)
            if unit_ref is None:
                unresolved.append({"kind": "protected-required-work-unit-ref",
                                   "ref": str(row["ref"])})
            elif len(unit_paths) != 1:
                unresolved.append({"kind": "protected-work-unit-path",
                                   "ref": str(row["ref"]),
                                   "work_unit_ref": unit_ref, "matches": len(unit_paths)})
            refs.append({"ref": str(row["ref"]), "work_unit_ref": unit_ref,
                         "work_unit_paths": unit_paths})
    return {"role": "central-object-db", "deletion_allowed": False,
            **metadata, "workitems": refs, "unresolved": unresolved}


def _principal_from_database(database, authority_root):
    path = Path(database).resolve()
    try:
        relative = path.relative_to(Path(authority_root).resolve())
    except ValueError as error:
        raise InventoryError("legacy database is outside OC_STORAGE_ROOT") from error
    parts = relative.parts
    if len(parts) != 4 or parts[:2] != ("state", "tenants") or parts[3] != "oc.db":
        raise InventoryError("legacy database must be state/tenants/<principal>/oc.db")
    if not _PRINCIPAL.fullmatch(parts[2]):
        raise InventoryError("legacy database principal path is invalid")
    return parts[2]


def _row_dicts(connection, table, columns=None, where="", params=()):
    if table not in _tables(connection):
        return []
    available = _columns(connection, table)
    selected = list(columns or available)
    if not set(selected).issubset(available):
        return []
    sql = "SELECT %s FROM %s" % (
        ",".join(_quote(column) for column in selected), _quote(table))
    if where:
        sql += " WHERE " + where
    sql += " ORDER BY rowid"
    return [dict(row) for row in connection.execute(sql, params).fetchall()]


def _legacy_inventory(database, authority_root, projects_root, authority_aliases=()):
    principal = _principal_from_database(database, authority_root)
    metadata = _database_metadata(database)
    uri = "file:%s?mode=ro" % Path(database).resolve().as_posix()
    unknown = []
    unresolved = []
    workitems = []
    deletion_rows = {table: [] for table in _DELETE_KEYS}
    with sqlite3.connect(uri, uri=True) as connection:
        connection.row_factory = sqlite3.Row
        tables = _tables(connection)
        for table in sorted(tables - _LEGACY_TABLES - {"sqlite_sequence"}):
            if _count(connection, table):
                unknown.append({"kind": "unknown-nonempty-table", "table": table,
                                "count": _count(connection, table)})
        rows = _read_workitems(connection)
        board_refs = set()
        workitem_refs = set()
        for row in rows:
            ref = str(row["ref"])
            workitem_refs.add(ref)
            try:
                document = json.loads(row["doc"])
            except (TypeError, json.JSONDecodeError):
                unknown.append({"kind": "invalid-workitem-document", "ref": ref})
                continue
            runtime = document.get("runtime") or {}
            board_ref = str(runtime.get("board_ref") or "") or None
            unit_ref = _work_unit_ref(document)
            unit_ref_source = "required-context-binding"
            if unit_ref is None:
                unit_ref = _legacy_unit_ref_from_board(ref, board_ref)
                unit_ref_source = "exact-legacy-board-ref" if unit_ref else None
            unit_paths = _unit_locations(projects_root, unit_ref)
            if unit_ref is None:
                unresolved.append({"kind": "required-work-unit-ref", "ref": ref})
            elif len(unit_paths) != 1:
                unresolved.append({"kind": "work-unit-path", "ref": ref,
                                   "work_unit_ref": unit_ref, "matches": len(unit_paths)})
            board = _board_name(board_ref)
            if board:
                board_refs.add(board)
                if _work_unit_parts(unit_ref) and board != "/".join(_work_unit_parts(unit_ref)):
                    unresolved.append({"kind": "board-work-unit-mismatch", "ref": ref})
            cards = (_card_inventory(unit_paths[0], runtime.get("root_card_ref"))
                     if len(unit_paths) == 1 else None)
            if cards and cards["malformed_card_paths"]:
                unknown.append({"kind": "malformed-card", "ref": ref,
                                "count": len(cards["malformed_card_paths"])})
            if cards and runtime.get("root_card_ref") and not cards["root_card_present"]:
                unresolved.append({"kind": "root-card", "ref": ref})
            workitems.append({
                "ref": ref,
                "revision": int(row["revision"]),
                "work_unit_ref": unit_ref,
                "work_unit_ref_source": unit_ref_source,
                "live_path": next((path for path in unit_paths
                                   if "/_archive/" not in path), None),
                "archive_path": next((path for path in unit_paths
                                      if "/_archive/" in path), None),
                "work_unit_paths": unit_paths,
                "board_ref": board_ref,
                "root_card_ref": runtime.get("root_card_ref"),
                "board": cards,
                "artifact_refs": _artifact_refs(document),
            })
            deletion_rows["workitem"].append({"ref": ref})

        for table, keys in (("work_lease", ("board", "card_id")),
                            ("run_event", ("id", "board", "card_id")),
                            ("runner_execution", ("execution_id", "board", "card_id"))):
            for item in _row_dicts(connection, table, keys):
                if str(item.get("board") or "") not in board_refs:
                    unknown.append({"kind": "unassociated-runtime-row", "table": table,
                                    "key": str(item.get(keys[0]))})
                    continue
                deletion_rows[table].append(
                    {key: item[key] for key in _DELETE_KEYS[table]})

        export_rows = _row_dicts(connection, "export_state",
                                 ("entity", "ref", "path"))
        export_paths = []
        for item in export_rows:
            if item["entity"] == "workitem" and item["ref"] in workitem_refs:
                deletion_rows["export_state"].append(
                    {"entity": item["entity"], "ref": item["ref"]})
                if item.get("path"):
                    export_paths.append(str(_authority_path(
                        item["path"], authority_root, authority_aliases)))
            elif item["entity"] == "workitem":
                unknown.append({"kind": "unassociated-workitem-export-state",
                                "ref": item["ref"]})

        records = []
        for item in _row_dicts(connection, "record", ("id", "target_ref")):
            if item.get("target_ref") in workitem_refs:
                records.append({"id": item["id"], "target_ref": item["target_ref"],
                                "policy": "retain-historical-ref"})
        sessions = []
        for item in _row_dicts(connection, "session", ("id", "doc")):
            try:
                document = json.loads(item["doc"])
            except (TypeError, json.JSONDecodeError):
                unknown.append({"kind": "invalid-session-document", "id": item["id"]})
                continue
            anchor = document.get("anchor") or {}
            if anchor.get("kind") == "workitem":
                sessions.append({"id": item["id"], "anchor": {
                    "kind": "workitem", "slug": anchor.get("slug")},
                    "policy": "retain-historical-anchor"})
        pending = []
        for item in _row_dicts(connection, "runner_execution",
                               ("execution_id", "pending_request_id")):
            if item.get("pending_request_id"):
                pending.append({"execution_id": item["execution_id"],
                                "pending_request_id": item["pending_request_id"]})

    for table in deletion_rows:
        deletion_rows[table].sort(key=lambda row: json.dumps(row, sort_keys=True, default=str))
    return {
        "role": "legacy-principal-db",
        "principal": principal,
        **metadata,
        "workitems": workitems,
        "row_deletions": deletion_rows,
        "recovery_export_paths": sorted(set(export_paths)),
        "preserved": {
            "record_refs": records,
            "session_anchors": sessions,
            "runner_presence": {
                "policy": "retain-rebuildable-live-infrastructure-state",
                "runner_nodes": metadata["table_counts"].get("runner_node", 0),
                "runner_kicks": metadata["table_counts"].get("runner_kick", 0),
            },
        },
        "pending_anchors": pending,
        "unknown": unknown,
        "unresolved": unresolved,
    }


def _discover_work_units(projects_root):
    root = Path(projects_root)
    found = []
    if not root.is_dir():
        return found
    for project in sorted(root.iterdir()):
        if not project.is_dir() or project.is_symlink() or not _PROJECT.fullmatch(project.name):
            continue
        work = project / "work"
        for base, archived in ((work, False), (work / "_archive", True)):
            if not base.is_dir() or base.is_symlink():
                continue
            for unit in sorted(base.iterdir()):
                if unit.is_dir() and not unit.is_symlink() and _UNIT.fullmatch(unit.name):
                    found.append({"ref": "work://%s/%s" % (project.name, unit.name),
                                  "path": str(unit.resolve()), "archived": archived})
    return found


def _discover_exports(authority_root, principals):
    found = []
    tenants = Path(authority_root, "durable", "git", "exports", "tenants")
    discovered_principals = {
        path.name for path in tenants.iterdir()
        if path.is_dir() and not path.is_symlink()
    } if tenants.is_dir() else set()
    for principal in sorted(set(principals) | discovered_principals):
        root = Path(authority_root, "durable", "git", "exports", "tenants",
                    principal, "workitems")
        if not root.is_dir() or root.is_symlink():
            continue
        for path in sorted(root.rglob("*")):
            if path.is_symlink():
                found.append({"principal": principal,
                              "path": str(path.resolve(strict=False)), "kind": "symlink"})
            elif path.is_file():
                found.append({"principal": principal,
                              "path": str(path.resolve()), "kind": "file"})
    return found


def _add_target(targets, path, role, ref=None):
    path = _safe_resolve(path, must_exist=True)
    metadata = _path_metadata(path, role=role, ref=ref)
    existing = next((item for item in targets if item["path"] == str(path)), None)
    if existing:
        if existing["sha256"] != metadata["sha256"]:
            raise InventoryError("duplicate target metadata drift")
        return
    for item in targets:
        other = Path(item["path"])
        if _is_within(path, other) or _is_within(other, path):
            raise InventoryError("overlapping deletion targets are forbidden")
    targets.append(metadata)


def build_manifest(databases, storage_root=None, *, protected_db=None,
                   authority_root=None, extra_paths=(), authority_aliases=()):
    authority = authority_root or os.environ.get("OC_STORAGE_ROOT")
    if not authority:
        raise InventoryError("OC_STORAGE_ROOT/authority_root is required")
    authority = _safe_resolve(authority, must_exist=True)
    projects = _safe_resolve(storage_root or authority / "durable/git/projects",
                             must_exist=False)
    if not _is_within(projects, authority):
        raise InventoryError("projects root must be inside OC_STORAGE_ROOT")
    aliases = _authority_aliases(authority, authority_aliases)
    central = _safe_resolve(protected_db or authority / "state/oc.db", must_exist=True)
    expected_central = (authority / "state/oc.db").resolve()
    if central != expected_central:
        raise InventoryError("protected database must be OC_STORAGE_ROOT/state/oc.db")

    resolved_databases = []
    for database in databases:
        path = _safe_resolve(database, must_exist=True)
        if path == central:
            raise InventoryError("central database cannot be a legacy database")
        if path not in resolved_databases:
            resolved_databases.append(path)
    protected = _protected_inventory(central, projects)
    legacy = [_legacy_inventory(path, authority, projects, aliases)
              for path in resolved_databases]

    unknown = []
    unresolved = list(protected.get("unresolved") or [])
    legacy_refs = {}
    central_refs = {item["ref"] for item in protected["workitems"]}
    legacy_units = set()
    central_units = {item["work_unit_ref"] for item in protected["workitems"]
                     if item.get("work_unit_ref")}
    for source in legacy:
        unknown.extend({"database": source["path"], **item} for item in source["unknown"])
        unresolved.extend({"database": source["path"], **item} for item in source["unresolved"])
        for item in source["workitems"]:
            if item["ref"] in legacy_refs:
                unknown.append({"kind": "duplicate-legacy-workitem", "ref": item["ref"]})
            legacy_refs[item["ref"]] = source["path"]
            if item["ref"] in central_refs:
                unknown.append({"kind": "dual-workitem-authority", "ref": item["ref"]})
            if item.get("work_unit_ref"):
                legacy_units.add(item["work_unit_ref"])
    if legacy_units & central_units:
        for ref in sorted(legacy_units & central_units):
            unknown.append({"kind": "dual-work-unit-authority", "ref": ref})

    discovered_units = _discover_work_units(projects)
    explained_units = legacy_units | central_units
    for item in discovered_units:
        if item["ref"] not in explained_units:
            unknown.append({"kind": "unassociated-work-unit", "ref": item["ref"]})

    targets = []
    for source in legacy:
        for item in source["workitems"]:
            for path in item["work_unit_paths"]:
                _add_target(targets, path, "legacy-work-unit", item.get("work_unit_ref"))
        for path in source["recovery_export_paths"]:
            if not _is_within(path, authority):
                unknown.append({"kind": "export-outside-authority", "path": path})
            elif Path(path).is_file() and not Path(path).is_symlink():
                _add_target(targets, path, "legacy-workitem-recovery-export")
            else:
                unresolved.append({"kind": "recovery-export-path", "path": path})

    discovered_exports = _discover_exports(authority, [source["principal"] for source in legacy])
    targeted_paths = {item["path"] for item in targets}
    for item in discovered_exports:
        if item["kind"] != "file" or item["path"] not in targeted_paths:
            unknown.append({"kind": "unassociated-recovery-export", "path": item["path"]})

    forbidden = {str(authority), str(projects), str(central), str(central.parent)}
    for raw in extra_paths:
        path = _safe_resolve(raw, must_exist=True)
        if str(path) in forbidden or path == Path("/"):
            raise InventoryError("explicit legacy path is too broad or protected")
        _add_target(targets, path, "explicit-manifest-associated-legacy-path")

    targets.sort(key=lambda item: item["path"])
    summary = {
        "legacy_databases": len(legacy),
        "legacy_workitems": sum(len(source["workitems"]) for source in legacy),
        "boards": sum(1 for source in legacy for item in source["workitems"]
                      if item.get("board_ref")),
        "cards": sum((item.get("board") or {}).get("card_count", 0)
                     for source in legacy for item in source["workitems"]),
        "leases": sum(len(source["row_deletions"].get("work_lease", []))
                      for source in legacy),
        "run_events": sum(len(source["row_deletions"].get("run_event", []))
                          for source in legacy),
        "runner_executions": sum(len(source["row_deletions"].get(
            "runner_execution", [])) for source in legacy),
        "pending_anchors": sum(len(source.get("pending_anchors") or [])
                               for source in legacy),
        "historical_record_refs": sum(len(source["preserved"]["record_refs"])
                                      for source in legacy),
        "historical_session_anchors": sum(len(source["preserved"]["session_anchors"])
                                          for source in legacy),
        "work_units": sum(1 for target in targets if target["role"] == "legacy-work-unit"),
        "exports": sum(1 for target in targets
                       if target["role"] == "legacy-workitem-recovery-export"),
        "deletion_paths": len(targets),
        "unknown": len(unknown),
        "unresolved": len(unresolved),
    }
    return {
        "schema": SCHEMA,
        "kind": KIND,
        "created_at": _utcnow(),
        "mode": "confirmation-required",
        "requires_human_confirmation": True,
        "authority_root": str(authority),
        "authority_aliases": [str(path) for path in aliases],
        "projects_root": str(projects),
        "protected_inventory": [protected],
        "legacy_databases": legacy,
        "deletion_targets": targets,
        "discovery": {"work_units": discovered_units, "recovery_exports": discovered_exports},
        "unknown_objects": unknown,
        "unresolved_objects": unresolved,
        "summary": summary,
    }


def write_document(document, output, *, mode=0o444):
    output = _safe_resolve(output, must_exist=False)
    if output.exists():
        raise FreshCutError("destination already exists")
    output.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=".fresh-cut-", dir=output.parent)
    try:
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            descriptor = -1
            json.dump(document, stream, ensure_ascii=False, indent=2, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, output)
        output.chmod(mode)
    finally:
        if descriptor >= 0:
            os.close(descriptor)
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
    return {"path": str(output), "sha256": _sha256(output)}


def write_manifest(document, output):
    return write_document(document, output)


def _load_json(path, label):
    try:
        document = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise FreshCutError("%s is invalid" % label) from error
    if not isinstance(document, dict):
        raise FreshCutError("%s must be a JSON object" % label)
    return document


def _checked_manifest(path, expected_digest):
    actual = _sha256(path)
    if not expected_digest or actual != str(expected_digest).lower():
        raise FreshCutError("manifest digest mismatch")
    document = _load_json(path, "manifest")
    if document.get("schema") != SCHEMA or document.get("kind") != KIND:
        raise FreshCutError("unsupported manifest")
    protected = document.get("protected_inventory") or []
    if len(protected) != 1 or protected[0].get("role") != "central-object-db":
        raise FreshCutError("manifest must contain one protected central database")
    central = protected[0].get("path")
    if any(item.get("path") == central for item in document.get("deletion_targets") or []):
        raise FreshCutError("central database appears in deletion targets")
    if any(item.get("path") == central for item in document.get("legacy_databases") or []):
        raise FreshCutError("central database appears as legacy")
    return document, actual


def _fingerprint(document):
    databases = []
    for item in (document["protected_inventory"] + document.get("legacy_databases", [])):
        current = _database_metadata(item["path"])
        databases.append({"path": item["path"], "sha256": current["sha256"],
                          "sqlite_content_sha256": current["sqlite_content_sha256"]})
    targets = []
    for item in document.get("deletion_targets") or []:
        current = _path_metadata(item["path"])
        targets.append({"path": item["path"], "sha256": current["sha256"]})
    discovery = {
        "work_units": _discover_work_units(document["projects_root"]),
        "recovery_exports": _discover_exports(
            document["authority_root"],
            [item["principal"] for item in document.get("legacy_databases") or []]),
    }
    return _json_sha256({"databases": databases, "targets": targets,
                         "discovery": discovery})


def _validate_service_state(path):
    document = _load_json(path, "writer service-state receipt")
    if document.get("kind") != "writer-service-state-receipt" or document.get("status") != "green":
        raise FreshCutError("writer service-state receipt is not green")
    writers = document.get("writers")
    if not isinstance(writers, list) or not writers:
        raise FreshCutError("writer service-state receipt has no writer inventory")
    if any(item.get("stopped") is not True or int(item.get("exit_code", 1)) != 0
           for item in writers if isinstance(item, dict)):
        raise FreshCutError("a writer is not proven stopped")
    if any(not isinstance(item, dict) for item in writers):
        raise FreshCutError("writer service-state receipt is malformed")
    return document


def create_freeze_receipt(manifest_path, manifest_digest, service_state_path,
                          output, interval=1.0):
    manifest, digest = _checked_manifest(manifest_path, manifest_digest)
    _validate_service_state(service_state_path)
    first = _fingerprint(manifest)
    time.sleep(max(0.0, float(interval)))
    second = _fingerprint(manifest)
    if first != second:
        raise FreshCutError("writer freeze hash changed between samples")
    receipt = {
        "schema": 1, "kind": FREEZE_KIND, "status": "green", "checked_at": _utcnow(),
        "manifest_sha256": digest,
        "service_state_receipt_sha256": _sha256(service_state_path),
        "samples_equal": True, "inventory_fingerprint": second,
    }
    return write_document(receipt, output)


def _validate_freeze_receipt(path, expected_digest, manifest):
    document = _load_json(path, "writer-freeze receipt")
    if (document.get("kind") != FREEZE_KIND or document.get("status") != "green"
            or document.get("manifest_sha256") != expected_digest
            or document.get("samples_equal") is not True):
        raise FreshCutError("writer-freeze receipt is not bound and green")
    if document.get("inventory_fingerprint") != _fingerprint(manifest):
        raise FreshCutError("writer-freeze inventory drifted")
    return _sha256(path)


def audit_manifest(manifest_path, manifest_digest, *, freeze_receipt=None):
    document, digest = _checked_manifest(manifest_path, manifest_digest)
    if document.get("unknown_objects") or int(document.get("summary", {}).get("unknown", 0)):
        raise FreshCutError("manifest contains unknown objects")
    if document.get("unresolved_objects") or int(document.get("summary", {}).get("unresolved", 0)):
        raise FreshCutError("manifest contains unresolved objects")
    for expected in document["protected_inventory"] + document.get("legacy_databases", []):
        actual = _database_metadata(expected["path"])
        if not _metadata_matches(expected, actual):
            raise FreshCutError("database drift detected")
    for expected in document.get("deletion_targets") or []:
        actual = _path_metadata(expected["path"])
        if not _metadata_matches(expected, actual):
            raise FreshCutError("deletion target drift detected")
    current_discovery = {
        "work_units": _discover_work_units(document["projects_root"]),
        "recovery_exports": _discover_exports(
            document["authority_root"],
            [item["principal"] for item in document.get("legacy_databases") or []]),
    }
    if current_discovery != document.get("discovery"):
        raise FreshCutError("new, missing, or changed discovery object detected")
    freeze_digest = None
    if freeze_receipt:
        freeze_digest = _validate_freeze_receipt(freeze_receipt, digest, document)
    return {"manifest": document, "manifest_sha256": digest,
            "inventory_fingerprint": _fingerprint(document),
            "writer_freeze_receipt_sha256": freeze_digest}


def run_dry_run(manifest_path, manifest_digest, freeze_receipt, output):
    audited = audit_manifest(manifest_path, manifest_digest, freeze_receipt=freeze_receipt)
    receipt = {
        "schema": 1, "kind": DRY_RUN_KIND, "status": "green", "checked_at": _utcnow(),
        "manifest_sha256": audited["manifest_sha256"],
        "writer_freeze_receipt_sha256": audited["writer_freeze_receipt_sha256"],
        "inventory_fingerprint": audited["inventory_fingerprint"],
        "unknown": 0, "unresolved": 0, "drift": 0,
    }
    return write_document(receipt, output)


def _git(root, *arguments):
    environment = dict(os.environ)
    environment["GIT_TERMINAL_PROMPT"] = "0"
    result = subprocess.run(["git", "-C", str(root), *arguments],
                            capture_output=True, text=True, env=environment)
    if result.returncode:
        raise FreshCutError("durable Git verification failed")
    return result.stdout.strip()


def _validate_durable_git_receipt(path, manifest):
    document = _load_json(path, "durable Git backup receipt")
    pushed = document.get("push") or {}
    after = document.get("after") or {}
    head = str(pushed.get("head") or "")
    if (pushed.get("remote_verified") is not True or not head
            or after.get("head") != head or after.get("dirty") is not False):
        raise FreshCutError("durable Git backup receipt is not remotely verified and clean")
    repository = Path(manifest["authority_root"], "durable", "git")
    if Path(document.get("repository") or "").resolve(strict=False) != repository.resolve():
        raise FreshCutError("durable Git receipt names the wrong repository")
    if _git(repository, "rev-parse", "HEAD") != head:
        raise FreshCutError("durable Git HEAD drifted after backup")
    if _git(repository, "status", "--porcelain"):
        raise FreshCutError("durable Git authority is dirty after backup")
    return {"receipt_sha256": _sha256(path), "head": head,
            "branch": str((document.get("receipt") or {}).get("branch") or
                          (document.get("before") or {}).get("branch") or "")}


def create_backup_receipt(manifest_path, manifest_digest, freeze_receipt,
                          backup_root, durable_git_receipt, desk_snapshots,
                          provider_snapshot, output):
    audited = audit_manifest(manifest_path, manifest_digest,
                             freeze_receipt=freeze_receipt)
    manifest = audited["manifest"]
    root = _safe_resolve(backup_root, must_exist=False)
    if _is_within(root, manifest["authority_root"]):
        raise FreshCutError("backup root must be outside OC_STORAGE_ROOT")
    if root.exists() and any(root.iterdir()):
        raise FreshCutError("backup root must be absent or empty")
    root.mkdir(parents=True, mode=0o700, exist_ok=True)

    from storage.sqlite_backup import create_backup, verify_backup
    from storage.snapshot import verify_snapshot

    sqlite_entries = []
    for source in manifest["protected_inventory"] + manifest.get("legacy_databases", []):
        name = "%s-%s.db" % (source["role"], hashlib.sha256(
            source["path"].encode()).hexdigest()[:16])
        destination = root / "sqlite" / name
        created = create_backup(source["path"], destination)
        verified = verify_backup(destination, created["manifest"])
        with sqlite3.connect("file:%s?mode=ro" % destination.as_posix(), uri=True) as connection:
            content_digest = _sqlite_content_sha256(connection)
        if content_digest != source["sqlite_content_sha256"]:
            raise FreshCutError("SQLite backup semantic inventory mismatch")
        sqlite_entries.append({
            "source": source["path"], "source_content_sha256": content_digest,
            "backup": str(destination), "backup_manifest": created["manifest"],
            "backup_sha256": verified["sha256"], "verified": verified["ok"],
        })

    git = _validate_durable_git_receipt(durable_git_receipt, manifest)
    desks_root = Path(manifest["authority_root"], "durable", "desks")
    desk_principals = sorted(path.name for path in desks_root.iterdir()
                             if path.is_dir() and not path.is_symlink()) if desks_root.is_dir() else []
    bound_desks = {}
    for binding in desk_snapshots:
        principal, separator, raw = str(binding).partition("=")
        if (not separator or not _PRINCIPAL.fullmatch(principal)
                or principal in bound_desks or not raw):
            raise FreshCutError("Desk snapshot binding must be unique <principal>=<path>")
        bound_desks[principal] = raw
    if sorted(bound_desks) != desk_principals:
        raise FreshCutError("Desk snapshot bindings do not match principal inventory")
    bindings = [("desk", principal, raw) for principal, raw in sorted(bound_desks.items())]
    bindings.append(("provider", None, provider_snapshot))
    snapshot_entries = []
    seen_snapshots = set()
    for expected_channel, principal, raw in bindings:
        path = _safe_resolve(raw, must_exist=True)
        if path in seen_snapshots:
            raise FreshCutError("filesystem snapshot path is duplicated")
        seen_snapshots.add(path)
        if _is_within(path, manifest["authority_root"]):
            raise FreshCutError("filesystem snapshot is inside OC_STORAGE_ROOT")
        verified = verify_snapshot(path)
        if not verified["ok"] or verified["channel"] != expected_channel:
            raise FreshCutError("filesystem snapshot verification failed")
        entry = {"path": str(path), "channel": verified["channel"],
                                 "payload_digest": verified["payload_digest"],
                                 "verified": True}
        if principal:
            entry["principal"] = principal
        snapshot_entries.append(entry)
    desk_snapshots = [item for item in snapshot_entries if item["channel"] == "desk"]
    provider_snapshots = [item for item in snapshot_entries if item["channel"] == "provider"]
    if len(desk_snapshots) != len(desk_principals):
        raise FreshCutError("Desk snapshot coverage does not match principal inventory")
    if len(provider_snapshots) != 1:
        raise FreshCutError("exactly one stopped-source Hermes provider snapshot is required")

    receipt = {
        "schema": 1, "kind": "workitem-fresh-cut-backup-receipt", "status": "green",
        "created_at": _utcnow(), "manifest_sha256": audited["manifest_sha256"],
        "writer_freeze_receipt_sha256": audited["writer_freeze_receipt_sha256"],
        "coverage_complete": True, "sqlite_backups": sqlite_entries,
        "durable_git": {**git, "remote_verified": True,
                        "source_receipt_sha256": _sha256(durable_git_receipt)},
        "snapshots": snapshot_entries,
        "snapshot_coverage": {"desk_principals": desk_principals,
                              "provider_required": True},
    }
    return write_document(receipt, output)


def create_restore_receipt(manifest_path, manifest_digest, backup_receipt,
                           restore_root, output):
    manifest, digest = _checked_manifest(manifest_path, manifest_digest)
    _verify_backup_receipts([backup_receipt], manifest, digest)
    backup, _backup_digest = _receipt_digest(
        backup_receipt, kind="workitem-fresh-cut-backup-receipt",
        manifest_digest=digest)
    root = _safe_resolve(restore_root, must_exist=False)
    if _is_within(root, manifest["authority_root"]):
        raise FreshCutError("restore root must be outside OC_STORAGE_ROOT")
    if root.exists():
        raise FreshCutError("restore root must be brand new")
    root.mkdir(parents=True, mode=0o700)

    from storage.sqlite_backup import restore_backup
    from storage.snapshot import restore_snapshot, verify_snapshot

    source_inventory = {item["path"]: item for item in
                        manifest["protected_inventory"] + manifest.get("legacy_databases", [])}
    sqlite_restores = []
    for index, entry in enumerate(backup.get("sqlite_backups") or []):
        source = source_inventory.get(entry.get("source"))
        if source is None:
            raise FreshCutError("backup receipt contains an unknown SQLite source")
        target = root / "sqlite" / ("%03d.db" % index)
        restore_backup(entry["backup"], target, entry.get("backup_manifest"))
        with sqlite3.connect("file:%s?mode=ro" % target.as_posix(), uri=True) as connection:
            integrity = str(connection.execute("PRAGMA integrity_check").fetchone()[0])
            content_digest = _sqlite_content_sha256(connection)
            counts = {name: _count(connection, name) for name in _tables(connection)
                      if not name.startswith("sqlite_")}
        semantic = (content_digest == source["sqlite_content_sha256"]
                    and counts == source["table_counts"])
        if integrity != "ok" or not semantic:
            raise FreshCutError("restored SQLite semantic inventory mismatch")
        sqlite_restores.append({
            "source": source["path"], "restore_root": str(root),
            "integrity_check": integrity, "semantic_verified": semantic,
            "restored_content_sha256": content_digest, "table_counts": counts,
        })
    if set(item["source"] for item in sqlite_restores) != set(source_inventory):
        raise FreshCutError("restore drill did not cover every SQLite source")

    repository = Path(manifest["authority_root"], "durable", "git")
    remote = _git(repository, "config", "--get", "remote.origin.url")
    branch = str((backup.get("durable_git") or {}).get("branch") or "")
    expected_head = str((backup.get("durable_git") or {}).get("head") or "")
    if not branch or not expected_head:
        raise FreshCutError("backup receipt lacks durable Git branch/HEAD")
    git_target = root / "durable-git"
    environment = dict(os.environ)
    environment["GIT_TERMINAL_PROMPT"] = "0"
    cloned = subprocess.run(["git", "clone", "--quiet", "--single-branch",
                             "--branch", branch, remote, str(git_target)],
                            capture_output=True, text=True, env=environment)
    if cloned.returncode:
        raise FreshCutError("empty-root durable Git clone failed")
    try:
        # A backup receipt binds an immutable commit, not a branch tip forever.
        # Later legitimate backups advance the remote branch; recovery must
        # still reproduce the receipt's exact commit if it remains reachable.
        present = subprocess.run(
            ["git", "-C", str(git_target), "cat-file", "-e",
             "%s^{commit}" % expected_head],
            capture_output=True, text=True, env=environment)
        checkout = subprocess.run(
            ["git", "-C", str(git_target), "checkout", "--quiet", "--detach",
             expected_head], capture_output=True, text=True, env=environment)
        if (present.returncode or checkout.returncode
                or _git(git_target, "rev-parse", "HEAD") != expected_head):
            raise FreshCutError(
                "empty-root durable Git restore cannot resolve receipt-bound HEAD")
    finally:
        # A credential-bearing HTTPS URL may be required for the checkout, but
        # it is not recovery evidence and must not remain even after failure.
        scrubbed = subprocess.run(
            ["git", "-C", str(git_target), "remote", "remove", "origin"],
            capture_output=True, text=True, env=environment)
        if scrubbed.returncode:
            raise FreshCutError("empty-root durable Git credentials were not scrubbed")
    for target in manifest.get("deletion_targets") or []:
        original = Path(target["path"])
        try:
            relative = original.relative_to(repository)
        except ValueError:
            continue
        restored = git_target / relative
        if target.get("kind") == "directory":
            restored.mkdir(parents=True, mode=0o700, exist_ok=True)
            for raw in target.get("directories") or []:
                child = Path(raw)
                if child.is_absolute() or any(part in ("", "..") for part in child.parts):
                    raise FreshCutError("manifest contains an unsafe directory shape")
                if raw != ".":
                    (restored / child).mkdir(parents=True, mode=0o700, exist_ok=True)
        if not restored.exists() or not _metadata_matches(target, _path_metadata(restored)):
            raise FreshCutError("restored durable Git target does not match manifest")

    snapshot_restores = []
    for index, entry in enumerate(backup.get("snapshots") or []):
        snapshot = Path(entry["path"])
        verified = verify_snapshot(snapshot)
        target = root / "snapshots" / ("%03d-%s" % (index, entry["channel"]))
        restored = restore_snapshot(snapshot, target)
        if (not verified["ok"] or restored["payload_digest"] != entry["payload_digest"]):
            raise FreshCutError("filesystem snapshot restore drill mismatch")
        restored_entry = {"channel": entry["channel"],
                                  "payload_digest": restored["payload_digest"],
                                  "verified": True}
        if entry.get("principal"):
            restored_entry["principal"] = entry["principal"]
        snapshot_restores.append(restored_entry)

    receipt = {
        "schema": 1, "kind": "workitem-fresh-cut-restore-receipt", "status": "green",
        "created_at": _utcnow(), "manifest_sha256": digest,
        "backup_receipt_sha256": _sha256(backup_receipt), "coverage_complete": True,
        "restore_root": str(root), "sqlite_restores": sqlite_restores,
        "durable_git": {"head": expected_head, "empty_checkout_verified": True,
                        "remote_credentials_retained": False},
        "snapshot_restores": snapshot_restores,
    }
    return write_document(receipt, output)


def _receipt_digest(path, *, kind, manifest_digest):
    document = _load_json(path, kind)
    if (document.get("kind") != kind or document.get("status") != "green"
            or document.get("manifest_sha256") != manifest_digest):
        raise FreshCutError("%s is not bound and green" % kind)
    return document, _sha256(path)


def _verify_backup_receipts(paths, manifest, manifest_digest):
    if not paths:
        raise FreshCutError("at least one backup receipt is required")
    documents = []
    digests = []
    entries = {}
    remote_green = False
    snapshots = []
    coverage = None
    for path in paths:
        document, digest = _receipt_digest(
            path, kind="workitem-fresh-cut-backup-receipt",
            manifest_digest=manifest_digest)
        documents.append(document)
        digests.append(digest)
        if document.get("coverage_complete") is not True:
            raise FreshCutError("backup coverage is not complete")
        remote_green = remote_green or bool((document.get("durable_git") or {}).get(
            "remote_verified"))
        snapshots.extend(document.get("snapshots") or [])
        current_coverage = document.get("snapshot_coverage")
        if current_coverage:
            if coverage is not None and coverage != current_coverage:
                raise FreshCutError("backup snapshot coverage receipts disagree")
            coverage = current_coverage
        for entry in document.get("sqlite_backups") or []:
            entries[entry.get("source")] = entry
    expected_sources = {item["path"]: item for item in
                        manifest["protected_inventory"] + manifest.get("legacy_databases", [])}
    if set(entries) != set(expected_sources):
        raise FreshCutError("SQLite backup coverage does not match database inventory")
    authority = manifest["authority_root"]
    from storage.sqlite_backup import verify_backup
    for source, expected in expected_sources.items():
        entry = entries[source]
        backup = _safe_resolve(entry.get("backup"), must_exist=True)
        if _is_within(backup, authority):
            raise FreshCutError("SQLite backup is inside OC_STORAGE_ROOT")
        backup_manifest = entry.get("backup_manifest")
        if not backup_manifest:
            raise FreshCutError("SQLite backup checksum manifest is missing")
        verified = verify_backup(backup, backup_manifest)
        if (entry.get("verified") is not True or entry.get("source_content_sha256") !=
                expected["sqlite_content_sha256"] or entry.get("backup_sha256") != _sha256(backup)
                or verified.get("sha256") != entry.get("backup_sha256")):
            raise FreshCutError("SQLite backup entry does not verify")
        uri = "file:%s?mode=ro" % backup.as_posix()
        with sqlite3.connect(uri, uri=True) as connection:
            if str(connection.execute("PRAGMA integrity_check").fetchone()[0]) != "ok":
                raise FreshCutError("SQLite backup integrity failed")
    if not remote_green:
        raise FreshCutError("durable Git remote verification is missing")
    if not coverage or coverage.get("provider_required") is not True:
        raise FreshCutError("provider snapshot coverage is missing")
    actual_desks = sorted(path.name for path in Path(
        manifest["authority_root"], "durable", "desks").iterdir()
                          if path.is_dir() and not path.is_symlink()) if Path(
                              manifest["authority_root"], "durable", "desks").is_dir() else []
    if sorted(coverage.get("desk_principals") or []) != actual_desks:
        raise FreshCutError("Desk snapshot coverage drifted")
    from storage.snapshot import verify_snapshot
    channels = []
    snapshot_paths = set()
    snapshot_principals = []
    for entry in snapshots:
        snapshot = _safe_resolve(entry.get("path"), must_exist=True)
        if snapshot in snapshot_paths:
            raise FreshCutError("filesystem snapshot path is duplicated")
        snapshot_paths.add(snapshot)
        if _is_within(snapshot, manifest["authority_root"]):
            raise FreshCutError("filesystem snapshot is inside OC_STORAGE_ROOT")
        verified = verify_snapshot(snapshot)
        if (not verified["ok"] or entry.get("verified") is not True
                or entry.get("channel") != verified["channel"]
                or entry.get("payload_digest") != verified["payload_digest"]):
            raise FreshCutError("filesystem snapshot entry does not verify")
        channels.append(entry["channel"])
        if entry["channel"] == "desk":
            snapshot_principals.append(entry.get("principal"))
    if (channels.count("desk") != len(actual_desks) or channels.count("provider") != 1
            or sorted(snapshot_principals) != actual_desks):
        raise FreshCutError("filesystem snapshot channel coverage is incomplete")
    return sorted(digests)


def _verify_restore_receipt(path, manifest, manifest_digest):
    document, digest = _receipt_digest(
        path, kind="workitem-fresh-cut-restore-receipt", manifest_digest=manifest_digest)
    if document.get("coverage_complete") is not True:
        raise FreshCutError("restore coverage is not complete")
    entries = {entry.get("source"): entry for entry in document.get("sqlite_restores") or []}
    expected = {item["path"]: item for item in
                manifest["protected_inventory"] + manifest.get("legacy_databases", [])}
    if set(entries) != set(expected):
        raise FreshCutError("restore coverage does not match database inventory")
    for source, inventory in expected.items():
        entry = entries[source]
        restore_root = entry.get("restore_root")
        if (not restore_root or not Path(restore_root).expanduser().is_absolute()
                or entry.get("integrity_check") != "ok" or entry.get("semantic_verified") is not True
                or entry.get("restored_content_sha256") != inventory["sqlite_content_sha256"]
                or _is_within(restore_root, manifest["authority_root"])):
            raise FreshCutError("restore drill entry does not verify")
    durable = document.get("durable_git") or {}
    if durable.get("empty_checkout_verified") is not True or not durable.get("head"):
        raise FreshCutError("durable Git empty-root restore is missing")
    restored_snapshots = [entry for entry in document.get("snapshot_restores") or []
                          if entry.get("verified") is True and entry.get("payload_digest")]
    channels = [entry.get("channel") for entry in restored_snapshots]
    principals = [entry.get("principal") for entry in restored_snapshots
                  if entry.get("channel") == "desk"]
    desks_root = Path(manifest["authority_root"], "durable", "desks")
    desk_count = sum(path.is_dir() and not path.is_symlink()
                     for path in desks_root.iterdir()) if desks_root.is_dir() else 0
    actual_desks = sorted(path.name for path in desks_root.iterdir()
                          if path.is_dir() and not path.is_symlink()) if desks_root.is_dir() else []
    if (channels.count("desk") != desk_count or channels.count("provider") != 1
            or sorted(principals) != actual_desks):
        raise FreshCutError("snapshot restore coverage is incomplete")
    return digest


def _verify_dry_run_receipt(path, manifest_digest, freeze_digest, fingerprint):
    document, digest = _receipt_digest(
        path, kind=DRY_RUN_KIND, manifest_digest=manifest_digest)
    if (document.get("writer_freeze_receipt_sha256") != freeze_digest
            or document.get("inventory_fingerprint") != fingerprint
            or any(int(document.get(key, 1)) != 0 for key in ("unknown", "unresolved", "drift"))):
        raise FreshCutError("dry-run receipt is stale or not green")
    return digest


def _verify_confirmation(path, expected_digest, manifest_digest, backup_digests,
                         restore_digest, dry_run_digest, freeze_digest):
    if _sha256(path) != str(expected_digest or "").lower():
        raise FreshCutError("confirmation receipt digest mismatch")
    document = _load_json(path, "human confirmation receipt")
    expected_statement = "CONFIRM DESTRUCTIVE CLEANUP %s" % manifest_digest
    if (document.get("kind") != "workitem-fresh-cut-human-confirmation-receipt"
            or document.get("confirmed") is not True
            or document.get("manifest_sha256") != manifest_digest
            or sorted(document.get("backup_receipt_sha256") or []) != sorted(backup_digests)
            or document.get("restore_receipt_sha256") != restore_digest
            or document.get("dry_run_receipt_sha256") != dry_run_digest
            or document.get("writer_freeze_receipt_sha256") != freeze_digest
            or document.get("statement") != expected_statement
            or not str(document.get("signer") or "").strip()
            or not str(document.get("confirmed_at") or "").strip()):
        raise FreshCutError("human confirmation is not exactly bound to this cut")
    return _sha256(path)


def _write_journal(path, document, *, final=False):
    path = _safe_resolve(path, must_exist=False)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(".%s.tmp-%s" % (path.name, uuid.uuid4().hex))
    temporary.write_text(json.dumps(document, ensure_ascii=False, indent=2,
                                    sort_keys=True) + "\n", encoding="utf-8")
    temporary.chmod(0o600)
    os.replace(temporary, path)
    path.chmod(0o444 if final else 0o600)


def _row_exists(connection, table, key):
    columns = _DELETE_KEYS[table]
    where = " AND ".join("%s=?" % _quote(column) for column in columns)
    params = tuple(key[column] for column in columns)
    return connection.execute("SELECT 1 FROM %s WHERE %s" %
                              (_quote(table), where), params).fetchone() is not None


def _delete_database_rows(source):
    path = source["path"]
    with sqlite3.connect(path) as connection:
        connection.execute("PRAGMA busy_timeout=10000")
        try:
            connection.execute("BEGIN IMMEDIATE")
            for table, rows in source["row_deletions"].items():
                if not rows:
                    continue
                if table not in _DELETE_KEYS or table not in _tables(connection):
                    raise FreshCutError("manifest names an unsupported deletion table")
                columns = _DELETE_KEYS[table]
                where = " AND ".join("%s=?" % _quote(column) for column in columns)
                for key in rows:
                    params = tuple(key[column] for column in columns)
                    connection.execute("DELETE FROM %s WHERE %s" %
                                       (_quote(table), where), params)
            connection.commit()
        except Exception:
            connection.rollback()
            raise


def _database_rows_state(source):
    with sqlite3.connect(source["path"]) as connection:
        remaining = sum(_row_exists(connection, table, key)
                        for table, rows in source["row_deletions"].items()
                        if table in _DELETE_KEYS and table in _tables(connection)
                        for key in rows)
        preserved = {table: _count(connection, table) for table in ("record", "session")}
    expected_preserved = {table: source["table_counts"].get(table, 0)
                          for table in ("record", "session")}
    return remaining, preserved == expected_preserved


def _quarantine_destination(root, target, authority_root):
    target = Path(target).resolve()
    authority = Path(authority_root).resolve()
    try:
        relative = target.relative_to(authority)
        prefix = "authority"
    except ValueError:
        relative = Path(*target.parts[1:])
        prefix = "external"
    return Path(root, prefix, relative)


def _remove_final(path):
    path = Path(path)
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    else:
        path.unlink()


def execute_destructive(manifest_path, manifest_digest, *, freeze_receipt,
                        backup_receipts, restore_receipt, dry_run_receipt,
                        confirmation_receipt, confirmation_receipt_digest,
                        quarantine_root, execution_receipt, failpoint=None):
    manifest, digest = _checked_manifest(manifest_path, manifest_digest)
    receipt_path = _safe_resolve(execution_receipt, must_exist=False)
    journal = _load_json(receipt_path, "execution journal") if receipt_path.exists() else None
    if journal and (journal.get("kind") != EXECUTION_KIND or
                    journal.get("manifest_sha256") != digest):
        raise FreshCutError("execution journal is not bound to this manifest")

    if journal is None:
        audited = audit_manifest(manifest_path, digest, freeze_receipt=freeze_receipt)
        freeze_digest = audited["writer_freeze_receipt_sha256"]
        backup_digests = _verify_backup_receipts(backup_receipts, manifest, digest)
        restore_digest = _verify_restore_receipt(restore_receipt, manifest, digest)
        dry_digest = _verify_dry_run_receipt(
            dry_run_receipt, digest, freeze_digest, audited["inventory_fingerprint"])
        confirmation_digest = _verify_confirmation(
            confirmation_receipt, confirmation_receipt_digest, digest, backup_digests,
            restore_digest, dry_digest, freeze_digest)
        quarantine = _safe_resolve(quarantine_root, must_exist=False)
        if quarantine.exists() and any(quarantine.iterdir()):
            raise FreshCutError("quarantine root must be absent or empty")
        quarantine.mkdir(parents=True, mode=0o700, exist_ok=True)
        for target in manifest.get("deletion_targets") or []:
            if os.stat(target["path"]).st_dev != os.stat(quarantine).st_dev:
                raise FreshCutError("quarantine must share a filesystem with every target")
        journal = {
            "schema": 1, "kind": EXECUTION_KIND, "status": "in-progress",
            "manifest_sha256": digest, "started_at": _utcnow(),
            "bindings": {"writer_freeze_receipt_sha256": freeze_digest,
                         "backup_receipt_sha256": backup_digests,
                         "restore_receipt_sha256": restore_digest,
                         "dry_run_receipt_sha256": dry_digest,
                         "confirmation_receipt_sha256": confirmation_digest},
            "quarantine_root": str(quarantine), "quarantined": {},
            "databases_completed": [], "phase": "prepared",
        }
        _write_journal(receipt_path, journal)
    else:
        quarantine = Path(journal["quarantine_root"])
        if quarantine.resolve(strict=False) != _safe_resolve(
                quarantine_root, must_exist=False):
            raise FreshCutError("retry quarantine root does not match execution journal")
        freeze_document, freeze_digest = _receipt_digest(
            freeze_receipt, kind=FREEZE_KIND, manifest_digest=digest)
        if (freeze_document.get("samples_equal") is not True
                or not freeze_document.get("inventory_fingerprint")):
            raise FreshCutError("writer-freeze receipt is malformed")
        backup_digests = _verify_backup_receipts(backup_receipts, manifest, digest)
        restore_digest = _verify_restore_receipt(restore_receipt, manifest, digest)
        dry_digest = _verify_dry_run_receipt(
            dry_run_receipt, digest, freeze_digest,
            freeze_document["inventory_fingerprint"])
        confirmation_digest = _verify_confirmation(
            confirmation_receipt, confirmation_receipt_digest, digest, backup_digests,
            restore_digest, dry_digest, freeze_digest)
        expected_bindings = {
            "writer_freeze_receipt_sha256": freeze_digest,
            "backup_receipt_sha256": backup_digests,
            "restore_receipt_sha256": restore_digest,
            "dry_run_receipt_sha256": dry_digest,
            "confirmation_receipt_sha256": confirmation_digest,
        }
        if journal.get("bindings") != expected_bindings:
            raise FreshCutError("execution journal receipt bindings do not match")
        if journal.get("status") == "green":
            return {"path": str(receipt_path), "sha256": _sha256(receipt_path),
                    "already_complete": True}

    expected_originals = {item["path"] for item in manifest.get("deletion_targets") or []}
    if not set(journal.get("quarantined") or {}).issubset(expected_originals):
        raise FreshCutError("execution journal contains an unknown quarantine target")
    for original, destination in journal.get("quarantined", {}).items():
        expected_destination = _quarantine_destination(
            quarantine, original, manifest["authority_root"])
        if Path(destination).resolve(strict=False) != expected_destination.resolve(strict=False):
            raise FreshCutError("execution journal quarantine destination is invalid")

    for index, target in enumerate(manifest.get("deletion_targets") or []):
        original = target["path"]
        destination = _quarantine_destination(quarantine, original,
                                              manifest["authority_root"])
        recorded = journal["quarantined"].get(original)
        if recorded:
            actual = _path_metadata(recorded)
            if not _metadata_matches(target, actual):
                raise FreshCutError("quarantined target drift detected")
            continue
        if not Path(original).exists():
            raise FreshCutError("deletion target disappeared before quarantine")
        destination.parent.mkdir(parents=True, exist_ok=True)
        if destination.exists():
            raise FreshCutError("quarantine destination collision")
        os.replace(original, destination)
        actual = _path_metadata(destination)
        if not _metadata_matches(target, actual):
            raise FreshCutError("quarantine verification failed")
        journal["quarantined"][original] = str(destination)
        journal["phase"] = "quarantining"
        _write_journal(receipt_path, journal)
        if failpoint == "after-first-quarantine" and index == 0:
            raise FreshCutError("injected crash after first quarantine")
    journal["phase"] = "quarantined"
    _write_journal(receipt_path, journal)

    central_before = manifest["protected_inventory"][0]
    central_now = _database_metadata(central_before["path"])
    if not _metadata_matches(central_before, central_now):
        raise FreshCutError("protected central database drifted")
    for source in manifest.get("legacy_databases") or []:
        if source["path"] in journal["databases_completed"]:
            remaining, preserved = _database_rows_state(source)
            if remaining or not preserved:
                raise FreshCutError("completed legacy database postcondition drifted")
            continue
        remaining, preserved = _database_rows_state(source)
        if not preserved:
            raise FreshCutError("preserved legacy rows changed before cleanup")
        if remaining:
            _delete_database_rows(source)
        remaining, preserved = _database_rows_state(source)
        if remaining or not preserved:
            raise FreshCutError("legacy database transaction postcondition failed")
        journal["databases_completed"].append(source["path"])
        journal["phase"] = "database-cleanup"
        _write_journal(receipt_path, journal)

    central_after = _database_metadata(central_before["path"])
    if not _metadata_matches(central_before, central_after):
        raise FreshCutError("protected central database changed during cleanup")
    for original, quarantined in journal["quarantined"].items():
        target = next(item for item in manifest["deletion_targets"]
                      if item["path"] == original)
        if Path(original).exists() or not _metadata_matches(
                target, _path_metadata(quarantined)):
            raise FreshCutError("filesystem cleanup postcondition failed")
    journal["phase"] = "verified"
    _write_journal(receipt_path, journal)

    for quarantined in sorted(journal["quarantined"].values(),
                              key=lambda value: len(Path(value).parts), reverse=True):
        if Path(quarantined).exists():
            _remove_final(quarantined)
    for current, directories, files in os.walk(quarantine, topdown=False):
        if not directories and not files:
            try:
                Path(current).rmdir()
            except OSError:
                pass
    journal.update({"status": "green", "phase": "complete",
                    "completed_at": _utcnow(),
                    "summary": {"databases": len(manifest.get("legacy_databases") or []),
                                "paths": len(manifest.get("deletion_targets") or [])}})
    _write_journal(receipt_path, journal, final=True)
    return {"path": str(receipt_path), "sha256": _sha256(receipt_path)}


def _create_fixture_database(path, document=None):
    with sqlite3.connect(path) as connection:
        connection.executescript("""
            CREATE TABLE workitem(ref TEXT PRIMARY KEY, revision INTEGER, doc TEXT);
            CREATE TABLE work_lease(board TEXT, card_id TEXT, PRIMARY KEY(board,card_id));
            CREATE TABLE run_event(id INTEGER PRIMARY KEY, board TEXT, card_id TEXT);
            CREATE TABLE runner_execution(execution_id TEXT PRIMARY KEY, board TEXT, card_id TEXT,
                                          pending_request_id TEXT);
            CREATE TABLE runner_node(owner TEXT, runner_id TEXT, PRIMARY KEY(owner,runner_id));
            CREATE TABLE runner_kick(owner TEXT, project TEXT, PRIMARY KEY(owner,project));
            CREATE TABLE session(id TEXT PRIMARY KEY, doc TEXT);
            CREATE TABLE record(id TEXT PRIMARY KEY, target_ref TEXT);
            CREATE TABLE export_state(entity TEXT, ref TEXT, path TEXT,
                                      PRIMARY KEY(entity,ref));
        """)
        if document:
            ref = "workitem://%s/%s" % (
                document["project_ref"].removeprefix("project://"), document["id"])
            board = _board_name(document["runtime"]["board_ref"])
            connection.execute("INSERT INTO workitem VALUES(?,?,?)",
                               (ref, document["revision"], json.dumps(document)))
            connection.execute("INSERT INTO work_lease VALUES(?,?)", (board, "task-1"))
            connection.execute("INSERT INTO run_event VALUES(?,?,?)", (1, board, "task-1"))
            connection.execute("INSERT INTO runner_execution VALUES(?,?,?,?)",
                               ("exec-1", board, "task-1", "request-1"))
            connection.execute("INSERT INTO runner_node VALUES(?,?)", ("owner", "runner"))
            connection.execute("INSERT INTO runner_kick VALUES(?,?)",
                               ("owner", document["project_ref"].removeprefix("project://")))
            connection.execute("INSERT INTO record VALUES(?,?)", ("record-1", ref))
            connection.execute("INSERT INTO session VALUES(?,?)", (
                "session-1", json.dumps({"anchor": {"kind": "workitem",
                                                       "slug": document["id"]}})))
        connection.commit()


def _write_card(unit):
    tasks = Path(unit, "backlog", "tasks")
    tasks.mkdir(parents=True)
    Path(tasks, "task-1.md").write_text(
        "---\nid: task-1\ntitle: Fixture\nstatus: To Do\n---\n", encoding="utf-8")


def _selftest():
    with tempfile.TemporaryDirectory() as temporary:
        base = Path(temporary)
        authority = base / "authority"
        snapshots = base / "snapshots"
        authority.mkdir()
        snapshots.mkdir()
        central = authority / "state" / "oc.db"
        central.parent.mkdir()
        _create_fixture_database(central)
        projects = authority / "durable" / "git" / "projects"
        projects.mkdir(parents=True)

        legacy = []
        documents = []
        container_alias = Path("/var/lib/one-creator/storage")
        for ordinal in (1, 2):
            principal = "p%s" % uuid.uuid4().hex[:8]
            project = "fixture-%d" % ordinal
            item_id = "wi_%s" % uuid.uuid4().hex[:8]
            unit_id = "%s-cut" % item_id
            unit_ref = "work://%s/%s" % (project, unit_id)
            document = {
                "id": item_id, "project_ref": "project://%s" % project, "revision": ordinal,
                "context": {"sources": [{"id": "work-unit", "kind": "work-unit",
                                           "ref": unit_ref, "required": True}]},
                "runtime": {"board_ref": "kanban://%s/%s" % (project, unit_id),
                            "root_card_ref": "kanban://%s/%s/task-1" % (project, unit_id)},
                "artifact_index_ref": "%s/artifact-index.yaml" % unit_ref,
            }
            if ordinal == 2:
                # Production rows created before ContextProtocol have only the
                # exact canonical Board relation, and export_state was written
                # from the container namespace.
                document["context"] = {"sources": []}
            database = authority / "state" / "tenants" / principal / "oc.db"
            database.parent.mkdir(parents=True)
            _create_fixture_database(database, document)
            unit = projects / project / "work" / unit_id
            _write_card(unit)
            (unit / "context").mkdir()
            (unit / "outputs" / "empty").mkdir(parents=True)
            export = (authority / "durable" / "git" / "exports" / "tenants" /
                      principal / "workitems" / project / (item_id + ".yaml"))
            export.parent.mkdir(parents=True)
            export.write_text("fixture: true\n", encoding="utf-8")
            ref = "workitem://%s/%s" % (project, item_id)
            stored_export = (container_alias / export.relative_to(authority)
                             if ordinal == 2 else export)
            with sqlite3.connect(database) as connection:
                connection.execute("INSERT INTO export_state VALUES(?,?,?)",
                                   ("workitem", ref, str(stored_export)))
                connection.commit()
            legacy.append(database)
            documents.append((document, unit, export))

        manifest_document = build_manifest(legacy, projects, protected_db=central,
                                           authority_root=authority,
                                           authority_aliases=[container_alias])
        assert manifest_document["summary"]["legacy_databases"] == 2
        assert manifest_document["summary"]["unknown"] == 0
        assert manifest_document["summary"]["unresolved"] == 0
        assert manifest_document["protected_inventory"][0]["path"] == str(central.resolve())
        assert all(target["path"] != str(central.resolve())
                   for target in manifest_document["deletion_targets"])
        assert all(row["policy"] == "retain-historical-ref"
                   for source in manifest_document["legacy_databases"]
                   for row in source["preserved"]["record_refs"])
        inferred = manifest_document["legacy_databases"][1]["workitems"][0]
        assert inferred["work_unit_ref_source"] == "exact-legacy-board-ref"
        assert inferred["work_unit_ref"].startswith("work://fixture-2/")

        unknown_unit = projects / "fixture-unknown" / "work" / "wi_unknown-cut"
        _write_card(unknown_unit)
        unknown_manifest = build_manifest(legacy, projects, protected_db=central,
                                          authority_root=authority,
                                          authority_aliases=[container_alias])
        assert unknown_manifest["summary"]["unknown"] > 0
        shutil.rmtree(unknown_unit.parent.parent)

        missing_unit = documents[0][1]
        parked_unit = base / "parked-unit"
        os.replace(missing_unit, parked_unit)
        unresolved_manifest = build_manifest(legacy, projects, protected_db=central,
                                             authority_root=authority,
                                             authority_aliases=[container_alias])
        assert unresolved_manifest["summary"]["unresolved"] > 0
        os.replace(parked_unit, missing_unit)

        manifest = snapshots / "manifest.json"
        info = write_manifest(manifest_document, manifest)
        digest = info["sha256"]
        try:
            audit_manifest(manifest, "0" * 64)
            raise AssertionError("wrong manifest digest was accepted")
        except FreshCutError:
            pass

        central_target_document = json.loads(json.dumps(manifest_document))
        central_target_document["deletion_targets"].append({
            "kind": "file", "path": str(central.resolve()), "role": "forged-target",
            "bytes": central.stat().st_size, "files": 1, "sha256": _sha256(central)})
        central_target_manifest = snapshots / "central-target-manifest.json"
        central_target_info = write_manifest(central_target_document, central_target_manifest)
        try:
            audit_manifest(central_target_manifest, central_target_info["sha256"])
            raise AssertionError("central database deletion target was accepted")
        except FreshCutError:
            pass

        service_state = snapshots / "service-state.json"
        write_document({"kind": "writer-service-state-receipt", "status": "green",
                        "writers": [{"name": "fixture-writer", "stopped": True,
                                     "exit_code": 0}]}, service_state)
        freeze = snapshots / "freeze.json"
        freeze_info = create_freeze_receipt(manifest, digest, service_state, freeze, 0.01)
        dry = snapshots / "dry-run.json"
        dry_info = run_dry_run(manifest, digest, freeze, dry)
        assert dry_info["sha256"]

        card_path = documents[0][1] / "backlog" / "tasks" / "task-1.md"
        original_card = card_path.read_text(encoding="utf-8")
        card_path.write_text(original_card + "writer drift\n", encoding="utf-8")
        try:
            run_dry_run(manifest, digest, freeze, snapshots / "drift-dry-run.json")
            raise AssertionError("writer drift was accepted")
        except FreshCutError:
            pass
        card_path.write_text(original_card, encoding="utf-8")

        # Writer/drift and non-green service-state counterexamples fail closed.
        bad_state = snapshots / "bad-state.json"
        write_document({"kind": "writer-service-state-receipt", "status": "green",
                        "writers": [{"name": "fixture-writer", "stopped": False,
                                     "exit_code": 1}]}, bad_state)
        try:
            create_freeze_receipt(manifest, digest, bad_state,
                                  snapshots / "bad-freeze.json", 0)
            raise AssertionError("live writer was accepted")
        except FreshCutError:
            pass

        # Build a real off-authority provider snapshot and a remotely verified
        # durable Git fixture, then exercise the production backup/restore helpers.
        from storage.snapshot import create_snapshot

        provider_source = authority / "providers" / "hermes" / "home"
        provider_source.mkdir(parents=True)
        (provider_source / "config.yaml").write_text("schema: 1\n", encoding="utf-8")
        provider_snapshot = snapshots / "provider-snapshot"
        create_snapshot(provider_source, provider_snapshot, channel="provider")

        repository = authority / "durable" / "git"
        remote = base / "durable-remote.git"
        subprocess.run(["git", "init", "--bare", "-q", str(remote)], check=True)
        subprocess.run(["git", "-C", str(repository), "init", "-q", "-b", "master"], check=True)
        subprocess.run(["git", "-C", str(repository), "config", "user.name", "Fixture"], check=True)
        subprocess.run(["git", "-C", str(repository), "config", "user.email",
                        "fixture@example.invalid"], check=True)
        subprocess.run(["git", "-C", str(repository), "add", "-A"], check=True)
        subprocess.run(["git", "-C", str(repository), "commit", "-q", "-m", "fixture"],
                       check=True)
        subprocess.run(["git", "-C", str(repository), "remote", "add", "origin", str(remote)],
                       check=True)
        subprocess.run(["git", "-C", str(repository), "push", "-q", "-u", "origin", "master"],
                       check=True)
        head = _git(repository, "rev-parse", "HEAD")
        durable_git_receipt = snapshots / "durable-git.json"
        write_document({
            "repository": str(repository),
            "before": {"branch": "master"},
            "push": {"remote_verified": True, "head": head},
            "after": {"head": head, "dirty": False},
            "receipt": {"branch": "master", "head": head}}, durable_git_receipt)

        backup_receipt = snapshots / "backup.json"
        backup_info = create_backup_receipt(
            manifest, digest, freeze, snapshots / "backup-artifacts",
            durable_git_receipt, [], provider_snapshot, backup_receipt)
        # Advancing the branch after a verified backup must not invalidate that
        # immutable recovery point.  The drill checks out the receipt-bound HEAD.
        (repository / "after-backup.txt").write_text("later\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(repository), "add", "after-backup.txt"],
                       check=True)
        subprocess.run(["git", "-C", str(repository), "commit", "-q", "-m", "later"],
                       check=True)
        subprocess.run(["git", "-C", str(repository), "push", "-q", "origin", "master"],
                       check=True)
        restore_receipt = snapshots / "restore.json"
        restore_info = create_restore_receipt(
            manifest, digest, backup_receipt, snapshots / "empty-restore", restore_receipt)
        confirmation = snapshots / "confirmation.json"
        confirmation_info = write_document({
            "kind": "workitem-fresh-cut-human-confirmation-receipt", "confirmed": True,
            "manifest_sha256": digest,
            "backup_receipt_sha256": [backup_info["sha256"]],
            "restore_receipt_sha256": restore_info["sha256"],
            "dry_run_receipt_sha256": dry_info["sha256"],
            "writer_freeze_receipt_sha256": freeze_info["sha256"],
            "statement": "CONFIRM DESTRUCTIVE CLEANUP %s" % digest,
            "signer": "fixture-human", "confirmed_at": _utcnow()}, confirmation)

        try:
            execute_destructive(
                manifest, digest, freeze_receipt=freeze,
                backup_receipts=[backup_receipt], restore_receipt=restore_receipt,
                dry_run_receipt=dry, confirmation_receipt=confirmation,
                confirmation_receipt_digest="0" * 64,
                quarantine_root=authority / ".wrong-confirmation-quarantine",
                execution_receipt=snapshots / "wrong-confirmation-execution.json")
            raise AssertionError("wrong confirmation receipt digest was accepted")
        except FreshCutError:
            pass
        assert all(unit.exists() and export.exists() for _doc, unit, export in documents)

        bad_backup_receipt = snapshots / "bad-backup.json"
        bad_backup = _load_json(backup_receipt, "backup receipt")
        bad_backup["coverage_complete"] = False
        write_document(bad_backup, bad_backup_receipt)

        execution = snapshots / "execution.json"
        quarantine = authority / ".fresh-cut-quarantine" / digest
        try:
            execute_destructive(
                manifest, digest, freeze_receipt=freeze,
                backup_receipts=[backup_receipt], restore_receipt=restore_receipt,
                dry_run_receipt=dry, confirmation_receipt=confirmation,
                confirmation_receipt_digest=confirmation_info["sha256"],
                quarantine_root=quarantine, execution_receipt=execution,
                failpoint="after-first-quarantine")
            raise AssertionError("injected crash did not interrupt")
        except FreshCutError as error:
            assert "injected crash" in str(error)
        try:
            execute_destructive(
                manifest, digest, freeze_receipt=freeze,
                backup_receipts=[bad_backup_receipt], restore_receipt=restore_receipt,
                dry_run_receipt=dry, confirmation_receipt=confirmation,
                confirmation_receipt_digest=confirmation_info["sha256"],
                quarantine_root=quarantine, execution_receipt=execution)
            raise AssertionError("retry accepted a substituted backup receipt")
        except FreshCutError:
            pass
        result = execute_destructive(
            manifest, digest, freeze_receipt=freeze,
            backup_receipts=[backup_receipt], restore_receipt=restore_receipt,
            dry_run_receipt=dry, confirmation_receipt=confirmation,
            confirmation_receipt_digest=confirmation_info["sha256"],
            quarantine_root=quarantine, execution_receipt=execution)
        assert result["sha256"]
        assert central.is_file()
        for _document, unit, export in documents:
            assert not unit.exists() and not export.exists()
        for database in legacy:
            with sqlite3.connect(database) as connection:
                assert connection.execute("SELECT COUNT(*) FROM workitem").fetchone()[0] == 0
                assert connection.execute("SELECT COUNT(*) FROM record").fetchone()[0] == 1
                assert connection.execute("SELECT COUNT(*) FROM session").fetchone()[0] == 1
                assert connection.execute("SELECT COUNT(*) FROM runner_node").fetchone()[0] == 1
                assert connection.execute("SELECT COUNT(*) FROM runner_kick").fetchone()[0] == 1

        # Central-as-target and unknown/unresolved fixture counterexamples.
        try:
            build_manifest([central], projects, protected_db=central,
                           authority_root=authority)
            raise AssertionError("central database was accepted as legacy")
        except FreshCutError:
            pass

    with tempfile.TemporaryDirectory() as temporary:
        empty_authority = Path(temporary, "authority")
        empty_central = empty_authority / "state" / "oc.db"
        empty_central.parent.mkdir(parents=True)
        _create_fixture_database(empty_central)
        empty_projects = empty_authority / "durable" / "git" / "projects"
        empty_projects.mkdir(parents=True)
        zero = build_manifest([], empty_projects, protected_db=empty_central,
                              authority_root=empty_authority)
        assert zero["summary"]["legacy_databases"] == 0
        assert zero["summary"]["deletion_paths"] == 0
        assert zero["summary"]["unknown"] == zero["summary"]["unresolved"] == 0

    print("PASS WorkItem fresh-cut safety: protected central DB, multi-DB inventory, "
          "freeze/dry-run bindings, crash-safe retry, and exact confirmation")


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", action="append", default=[])
    parser.add_argument("--storage-root", help="durable Git projects root")
    parser.add_argument("--authority-root", help="absolute OC_STORAGE_ROOT")
    parser.add_argument("--authority-alias", action="append", default=[],
                        help="explicit container-visible alias for OC_STORAGE_ROOT")
    parser.add_argument("--protected-db", help="must be OC_STORAGE_ROOT/state/oc.db")
    parser.add_argument("--legacy-path", action="append", default=[])
    parser.add_argument("--output")
    parser.add_argument("--manifest")
    parser.add_argument("--manifest-sha256")
    parser.add_argument("--service-state-receipt")
    parser.add_argument("--writer-freeze-receipt")
    parser.add_argument("--freeze-check", action="store_true")
    parser.add_argument("--freeze-interval", type=float, default=1.0)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--backup", action="store_true")
    parser.add_argument("--backup-root")
    parser.add_argument("--durable-git-receipt")
    parser.add_argument("--desk-snapshot", action="append", default=[],
                        help="repeat as <principal>=<snapshot-path>")
    parser.add_argument("--provider-snapshot")
    parser.add_argument("--restore-drill", action="store_true")
    parser.add_argument("--restore-root")
    parser.add_argument("--destructive", action="store_true")
    parser.add_argument("--backup-receipt", action="append", default=[])
    parser.add_argument("--restore-receipt")
    parser.add_argument("--dry-run-receipt")
    parser.add_argument("--confirmation-receipt")
    parser.add_argument("--confirmation-receipt-sha256")
    parser.add_argument("--quarantine-root")
    parser.add_argument("--execution-receipt")
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args(argv)
    if args.selftest:
        _selftest()
        return 0
    actions = sum((bool(args.db or (not args.manifest and args.output)),
                   args.freeze_check, args.dry_run, args.backup,
                   args.restore_drill, args.destructive))
    if actions != 1:
        parser.error("select exactly one inventory/freeze-check/dry-run/destructive action")
    try:
        if args.freeze_check:
            if not all((args.manifest, args.manifest_sha256,
                        args.service_state_receipt, args.output)):
                parser.error("freeze-check requires manifest, digest, service-state receipt, output")
            result = create_freeze_receipt(
                args.manifest, args.manifest_sha256, args.service_state_receipt,
                args.output, args.freeze_interval)
        elif args.dry_run:
            if not all((args.manifest, args.manifest_sha256,
                        args.writer_freeze_receipt, args.output)):
                parser.error("dry-run requires manifest, digest, writer-freeze receipt, output")
            result = run_dry_run(args.manifest, args.manifest_sha256,
                                 args.writer_freeze_receipt, args.output)
        elif args.backup:
            if not all((args.manifest, args.manifest_sha256,
                        args.writer_freeze_receipt, args.backup_root,
                        args.durable_git_receipt, args.provider_snapshot, args.output)):
                parser.error("backup requires manifest/digest/freeze, backup root, "
                             "durable Git receipt, provider/Desk snapshots, and output")
            result = create_backup_receipt(
                args.manifest, args.manifest_sha256, args.writer_freeze_receipt,
                args.backup_root, args.durable_git_receipt, args.desk_snapshot,
                args.provider_snapshot, args.output)
        elif args.restore_drill:
            if not all((args.manifest, args.manifest_sha256,
                        args.backup_receipt, args.restore_root, args.output)):
                parser.error("restore-drill requires manifest/digest, one backup receipt, "
                             "a brand-new restore root, and output")
            if len(args.backup_receipt) != 1:
                parser.error("restore-drill accepts exactly one backup receipt")
            result = create_restore_receipt(
                args.manifest, args.manifest_sha256, args.backup_receipt[0],
                args.restore_root, args.output)
        elif args.destructive:
            required = (args.manifest, args.manifest_sha256, args.writer_freeze_receipt,
                        args.restore_receipt, args.dry_run_receipt,
                        args.confirmation_receipt, args.confirmation_receipt_sha256,
                        args.quarantine_root, args.execution_receipt)
            if not all(required) or not args.backup_receipt:
                parser.error("destructive mode requires every receipt and quarantine/execution paths")
            result = execute_destructive(
                args.manifest, args.manifest_sha256,
                freeze_receipt=args.writer_freeze_receipt,
                backup_receipts=args.backup_receipt,
                restore_receipt=args.restore_receipt,
                dry_run_receipt=args.dry_run_receipt,
                confirmation_receipt=args.confirmation_receipt,
                confirmation_receipt_digest=args.confirmation_receipt_sha256,
                quarantine_root=args.quarantine_root,
                execution_receipt=args.execution_receipt)
        else:
            if not args.output:
                parser.error("inventory requires --output")
            document = build_manifest(
                args.db, args.storage_root, protected_db=args.protected_db,
                authority_root=args.authority_root, extra_paths=args.legacy_path,
                authority_aliases=args.authority_alias)
            result = write_manifest(document, args.output)
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
        return 0
    except FreshCutError as error:
        print(json.dumps({"ok": False, "error": str(error)}, ensure_ascii=False,
                         sort_keys=True))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
