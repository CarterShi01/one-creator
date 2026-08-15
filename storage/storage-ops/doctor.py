#!/usr/bin/env python3
"""Read-only health gate for one unified OC Storage instance."""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path


REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from storage.activation import (MEMORY_WORK_SCOPE, OBJECT_DB_SCOPE, OC_CORE_SCOPE,
                                PROVIDER_HERMES_SCOPE, read_activation)  # noqa: E402
from storage.api import StorageCatalog  # noqa: E402
from storage.model import validate_scope_value  # noqa: E402
from storage.provider_home import verify_hermes_contract  # noqa: E402
from storage.snapshot import SnapshotError, verify_snapshot  # noqa: E402


_SCOPES = (MEMORY_WORK_SCOPE, OC_CORE_SCOPE, PROVIDER_HERMES_SCOPE)


def _git(root: Path, *args):
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True,
                          text=True, env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})


def _git_health(root: Path, max_age_seconds: int) -> dict:
    result = {"ok": False, "errors": []}
    if not (root / ".git").is_dir():
        result["errors"].append("durable Git repository is not initialized")
        return result
    head = _git(root, "rev-parse", "HEAD")
    branch = _git(root, "symbolic-ref", "--short", "HEAD")
    if head.returncode or branch.returncode:
        result["errors"].append("durable Git has no attached HEAD")
        return result
    result["head"] = head.stdout.strip()
    result["branch"] = branch.stdout.strip()
    commit_at = _git(root, "log", "-1", "--format=%ct")
    if commit_at.returncode == 0 and commit_at.stdout.strip().isdigit():
        result["age_seconds"] = max(0, int(datetime.now(timezone.utc).timestamp()) -
                                    int(commit_at.stdout.strip()))
    tracking = "origin/%s" % result["branch"]
    remote = _git(root, "rev-parse", "--verify", tracking)
    if remote.returncode:
        result["errors"].append("durable Git has no cached remote tracking ref")
    elif remote.stdout.strip() != result["head"]:
        result["errors"].append("durable Git HEAD is not equal to remote tracking ref")
    receipt = root / ".git" / "oc-storage-last-push.json"
    if receipt.is_symlink() or not receipt.is_file():
        result["errors"].append("durable Git has no verified remote push receipt")
    else:
        try:
            document = json.loads(receipt.read_text(encoding="utf-8"))
            verified_at = datetime.fromisoformat(
                str(document.get("remote_verified_at")).replace("Z", "+00:00"))
            if (document.get("schema") != 1 or document.get("head") != result["head"]
                    or document.get("branch") != result["branch"]):
                raise ValueError("receipt identity does not match current HEAD")
            age = max(0, int((datetime.now(timezone.utc) - verified_at).total_seconds()))
            result["remote_verified_age_seconds"] = age
            if age > max_age_seconds:
                result["errors"].append("durable Git verified remote push is too old")
        except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
            result["errors"].append("durable Git push receipt is invalid: %s" % exc)
    result["ok"] = not result["errors"]
    return result


def _database_health(catalog: StorageCatalog) -> dict:
    """Audit retired principal DBs as recovery evidence, never live authority."""
    root = catalog.collection_path("recovery.legacy-runtime-db", purpose="recovery")
    rows = {}
    errors = []
    if not root.is_dir():
        return {"ok": False, "principals": rows,
                "errors": ["legacy runtime recovery collection is missing"]}
    for entry in sorted(root.iterdir(), key=lambda path: path.name):
        try:
            principal = validate_scope_value("principal", entry.name)
            expected = catalog.location("recovery.legacy-runtime-db", principal=principal,
                                        purpose="recovery").path
        except Exception as exc:
            errors.append("invalid tenant database entry %s: %s" % (entry.name, exc))
            continue
        if entry.is_symlink() or not entry.is_dir() or expected.is_symlink() or not expected.is_file():
            errors.append("tenant database missing or unsafe: %s" % entry.name)
            continue
        try:
            with sqlite3.connect("file:%s?mode=ro" % expected, uri=True) as connection:
                integrity = str(connection.execute("PRAGMA integrity_check").fetchone()[0])
                version = int(connection.execute("PRAGMA user_version").fetchone()[0])
        except sqlite3.DatabaseError as exc:
            errors.append("tenant database cannot be opened for %s: %s" % (principal, exc))
            continue
        rows[principal] = {"integrity": integrity, "user_version": version,
                           "bytes": expected.stat().st_size}
        if integrity != "ok":
            errors.append("tenant database integrity failed for %s: %s" % (principal, integrity))
    if not rows:
        errors.append("no legacy runtime recovery database found")
    return {"ok": not errors, "principals": rows, "errors": errors}


def _object_database_health(catalog: StorageCatalog, required=False) -> dict:
    path = catalog.location("oc.object-db", purpose="admin").path
    if not path.exists():
        return {"ok": not required, "present": False, "path": str(path),
                "errors": (["object database is activated but missing"] if required else [])}
    if path.is_symlink() or not path.is_file():
        return {"ok": False, "present": True, "path": str(path),
                "errors": ["object database is unsafe"]}
    try:
        with sqlite3.connect("file:%s?mode=ro" % path, uri=True) as connection:
            integrity = str(connection.execute("PRAGMA integrity_check").fetchone()[0])
            version = int(connection.execute("PRAGMA user_version").fetchone()[0])
            tables = sorted(row[0] for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"))
    except sqlite3.DatabaseError as error:
        return {"ok": False, "present": True, "path": str(path),
                "errors": ["object database cannot be opened: %s" % error]}
    errors = [] if integrity == "ok" else ["object database integrity failed: %s" % integrity]
    return {"ok": not errors, "present": True, "path": str(path),
            "integrity": integrity, "user_version": version, "tables": tables,
            "bytes": path.stat().st_size, "errors": errors}


def _desk_health(catalog: StorageCatalog) -> dict:
    root = catalog.collection_path("desk.files", purpose="admin")
    principals = {}
    errors = []
    if not root.exists():
        return {"ok": True, "principals": principals, "errors": []}
    if root.is_symlink() or not root.is_dir():
        return {"ok": False, "principals": principals,
                "errors": ["Desk collection is unsafe"]}
    for entry in sorted(root.iterdir(), key=lambda path: path.name):
        try:
            principal = validate_scope_value("principal", entry.name)
        except Exception as exc:
            errors.append("invalid Desk principal %s: %s" % (entry.name, exc))
            continue
        if entry.is_symlink() or not entry.is_dir():
            errors.append("Desk root is unsafe for %s" % principal)
            continue
        mode = entry.stat().st_mode & 0o777
        principals[principal] = {"mode": oct(mode)}
        if mode & 0o077:
            errors.append("Desk root exposes group/world permissions for %s" % principal)
    return {"ok": not errors, "principals": principals, "errors": errors}


def _snapshot_health(root: Path, max_age_seconds: int) -> dict:
    latest = {}
    errors = []
    if root.is_symlink() or not root.is_dir():
        return {"ok": False, "channels": latest,
                "errors": ["snapshot backup root is missing or unsafe"]}
    for manifest in root.rglob("snapshot.json"):
        snapshot = manifest.parent
        try:
            document = json.loads(manifest.read_text(encoding="utf-8"))
            # The backup root can also contain a repository/application
            # snapshot whose payload legitimately has files named
            # ``snapshot.json``.  Only manifests carrying the Storage snapshot
            # signature belong to this health channel.  A payload directory is
            # also a signature: malformed metadata beside one must stay red.
            if (not isinstance(document, dict)
                    or not {"schema", "channel", "created_at", "entries"}.issubset(document)):
                if (snapshot / "payload").is_dir():
                    raise ValueError("incomplete Storage snapshot manifest")
                continue
            if document.get("schema") != 1:
                raise ValueError("unknown Storage snapshot schema")
            # Other authorities (for example Notebook) use the same generic
            # snapshot format and may share the backup root.  This cutover gate
            # owns only Desk and Provider freshness; valid sibling channels are
            # outside its required set, not corruption.
            if document.get("channel") not in ("desk", "provider"):
                continue
            channel = str(document.get("channel") or "")
            created = datetime.fromisoformat(str(document.get("created_at")).replace("Z", "+00:00"))
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            errors.append("invalid snapshot metadata: %s" % snapshot)
            continue
        current = latest.get(channel)
        if current is None or created > current[0]:
            latest[channel] = (created, snapshot)
    rendered = {}
    now = datetime.now(timezone.utc)
    for channel in ("desk", "provider"):
        if channel not in latest:
            errors.append("no %s snapshot found" % channel)
            continue
        created, snapshot = latest[channel]
        age = max(0, int((now - created).total_seconds()))
        try:
            verified = verify_snapshot(snapshot)
        except SnapshotError as exc:
            verified = {"ok": False, "errors": [str(exc)]}
        rendered[channel] = {"path": str(snapshot), "age_seconds": age,
                             "verified": bool(verified.get("ok"))}
        if not verified.get("ok"):
            errors.append("latest %s snapshot fails checksum" % channel)
        if age > max_age_seconds:
            errors.append("latest %s snapshot is too old" % channel)
    return {"ok": not errors, "channels": rendered, "errors": errors}


def build_report(storage_root=None, snapshot_root=None, max_backup_age_hours=48.0,
                 require_activation=False, require_backups=False):
    """Collect the canonical private Storage diagnostic report.

    This function is intentionally reusable by an explicit ops refresh. Cockpit
    request paths must read the safe receipt produced from it, never call it.
    """
    selected = storage_root or os.environ.get("OC_STORAGE_ROOT")
    report = {"checks": {}, "errors": [], "warnings": []}
    if not selected or not Path(selected).expanduser().is_absolute():
        report["errors"].append("--storage-root/OC_STORAGE_ROOT must be absolute")
        report["ok"] = False
        return report
    try:
        catalog = StorageCatalog(storage_root=selected)
        root = catalog.instance_root
        root_ok = root.is_dir() and not root.is_symlink()
        report["checks"]["root"] = {"ok": root_ok, "path": str(root),
                                    "layout_version": catalog.layout_version}
        if not root_ok:
            report["errors"].append("Storage root is missing or unsafe")

        activation = read_activation(catalog)
        scopes = activation.get("scopes") or {}
        active = {scope: bool(isinstance(scopes.get(scope), dict)
                              and scopes[scope].get("status") == "verified")
                  for scope in _SCOPES}
        report["checks"]["activation"] = {"ok": all(active.values()), "scopes": active}
        missing = [scope for scope, ok in active.items() if not ok]
        if missing:
            target = report["errors"] if require_activation else report["warnings"]
            target.append("unactivated Storage scopes: %s" % ", ".join(missing))

        object_evidence = scopes.get(OBJECT_DB_SCOPE)
        object_active = bool(isinstance(object_evidence, dict)
                             and object_evidence.get("status") == "verified")
        report["checks"]["object_database"] = _object_database_health(
            catalog, required=object_active)
        if not report["checks"]["object_database"]["ok"]:
            report["errors"].extend(report["checks"]["object_database"]["errors"])

        report["checks"]["databases"] = _database_health(catalog)
        report["checks"]["desks"] = _desk_health(catalog)
        provider = verify_hermes_contract(catalog.provider_home("hermes").path)
        report["checks"]["provider"] = provider
        for key in ("databases", "desks", "provider"):
            if not report["checks"][key]["ok"]:
                report["errors"].extend(report["checks"][key]["errors"])

        max_age_seconds = int(float(max_backup_age_hours) * 3600)
        git = _git_health(catalog.location("storage.repository", purpose="admin").path,
                          max_age_seconds)
        report["checks"]["git_backup"] = git
        if not git["ok"]:
            target = report["errors"] if require_backups else report["warnings"]
            target.extend(git["errors"])

        selected_snapshot_root = snapshot_root or os.environ.get("OC_STORAGE_SNAPSHOT_ROOT")
        if selected_snapshot_root:
            selected_snapshots = Path(selected_snapshot_root).expanduser().resolve()
            try:
                selected_snapshots.relative_to(root)
            except ValueError:
                pass
            else:
                raise SnapshotError("snapshot backup root must be outside OC_STORAGE_ROOT")
            snapshots = _snapshot_health(selected_snapshots, max_age_seconds)
            report["checks"]["snapshots"] = snapshots
            if not snapshots["ok"]:
                target = report["errors"] if require_backups else report["warnings"]
                target.extend(snapshots["errors"])
        elif require_backups:
            report["errors"].append("snapshot backup root is required")
    except (OSError, SnapshotError, ValueError) as exc:
        report["errors"].append(str(exc))
    report["ok"] = not report["errors"]
    return report


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--storage-root")
    parser.add_argument("--snapshot-root")
    parser.add_argument("--max-backup-age-hours", type=float, default=48.0)
    parser.add_argument("--require-activation", action="store_true")
    parser.add_argument("--require-backups", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    report = build_report(
        storage_root=args.storage_root, snapshot_root=args.snapshot_root,
        max_backup_age_hours=args.max_backup_age_hours,
        require_activation=args.require_activation, require_backups=args.require_backups)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
    else:
        for name, row in report["checks"].items():
            print(("PASS " if row.get("ok") else "FAIL ") + name)
        for warning in report["warnings"]:
            print("WARN " + warning)
        for error in report["errors"]:
            print("ERROR " + error)
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
