#!/usr/bin/env python3
"""Restore the P15 authority set into an empty root and emit a safe receipt.

The receipt contains hashes and aggregate semantic inventory only.  It never
contains database rows, document bodies, remote URLs, or credentials.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sqlite3
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

import yaml


REPO = Path(__file__).resolve().parents[1]
for candidate in (REPO, REPO / "brain-mcp/app"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from domain import ContextEnvironment  # noqa: E402
from notebook.adapters.markdown_git import (  # noqa: E402
    MarkdownGitNotebook,
    NotebookUnavailable,
)
from project.context import ProjectContext  # noqa: E402
from storage.api import StorageCatalog  # noqa: E402
from storage.model import StorageLocationError  # noqa: E402
from storage.snapshot import (create_snapshot, restore_snapshot,  # noqa: E402
                              verify_snapshot)
from storage.sqlite_backup import (create_backup, restore_backup,  # noqa: E402
                                   verify_backup)


_REF = re.compile(
    r"^(?:area|artifact|board|desk|goal|kanban|memory|notebook|project|repo|work|workitem)://"
)
_RUNTIME_TABLES = (
    "workitem", "record", "session", "run_event", "runner_execution",
    "runner_node", "runner_kick", "work_lease", "export_state",
)


class AcceptanceError(RuntimeError):
    """One recovery or semantic acceptance condition failed."""


def _sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _canonical_sha(value) -> str:
    payload = json.dumps(value, ensure_ascii=False, sort_keys=True,
                         separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _git(root: Path, *arguments: str, check=True):
    environment = dict(os.environ)
    environment["GIT_TERMINAL_PROMPT"] = "0"
    done = subprocess.run(["git", "-C", str(root), *arguments],
                          capture_output=True, text=True, env=environment)
    if check and done.returncode:
        raise AcceptanceError("Git recovery command failed: %s" % arguments[0])
    return done


def _restore_git(source: Path, target: Path, *, branch: str, commit: str):
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise AcceptanceError("Git recovery commit must be a full SHA-1")
    if _git(source, "status", "--porcelain").stdout:
        raise AcceptanceError("Git backup source is dirty")
    if _git(source, "cat-file", "-e", commit + "^{commit}", check=False).returncode:
        raise AcceptanceError("Git backup source does not contain the receipt commit")
    remote = _git(source, "config", "--get", "remote.origin.url").stdout.strip()
    if not remote:
        raise AcceptanceError("Git backup source has no origin")
    advertised = _git(source, "ls-remote", "origin", "refs/heads/" + branch).stdout.split()
    if not advertised or advertised[0] != commit:
        raise AcceptanceError("Git remote branch does not equal the receipt commit")
    if target.exists() or target.is_symlink():
        raise AcceptanceError("Git restore target must not exist")
    environment = dict(os.environ)
    environment["GIT_TERMINAL_PROMPT"] = "0"
    cloned = subprocess.run(
        ["git", "clone", "--quiet", "--no-checkout", "--no-local", remote, str(target)],
        capture_output=True, text=True, env=environment)
    if cloned.returncode:
        raise AcceptanceError("Git remote clone failed")
    try:
        if _git(target, "cat-file", "-e", commit + "^{commit}", check=False).returncode:
            raise AcceptanceError("restored Git repository lacks the receipt commit")
        _git(target, "checkout", "--quiet", "--detach", commit)
        if _git(target, "rev-parse", "HEAD").stdout.strip() != commit:
            raise AcceptanceError("restored Git HEAD differs from the receipt commit")
        if _git(target, "status", "--porcelain").stdout:
            raise AcceptanceError("restored Git checkout is dirty")
    finally:
        if (target / ".git").is_dir():
            _git(target, "remote", "remove", "origin", check=False)
    remotes = _git(target, "remote").stdout.splitlines()
    if remotes:
        raise AcceptanceError("restored Git checkout retained a remote")
    return {"branch": branch, "head": commit, "remote_verified": True,
            "empty_checkout_verified": True, "remote_credentials_retained": False}


def _database_inventory(path: Path):
    uri = "file:%s?mode=ro" % path.resolve().as_posix()
    with sqlite3.connect(uri, uri=True) as connection:
        connection.row_factory = sqlite3.Row
        integrity = str(connection.execute("PRAGMA integrity_check").fetchone()[0])
        version = int(connection.execute("PRAGMA user_version").fetchone()[0])
        tables = [row[0] for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' "
            "AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        counts = {}
        hashes = {}
        for table in tables:
            quoted = table.replace('"', '""')
            rows = [dict(row) for row in connection.execute(
                'SELECT * FROM "%s"' % quoted)]
            counts[table] = len(rows)
            hashes[table] = _canonical_sha(sorted(
                json.dumps(row, ensure_ascii=False, sort_keys=True,
                           separators=(",", ":")) for row in rows))
    if integrity != "ok":
        raise AcceptanceError("restored Object DB integrity failed")
    required = {"area", "goal", "focus", "project", "project_member",
                "project_intent_node", "project_intent_link", *_RUNTIME_TABLES}
    missing = sorted(required - set(tables))
    if missing:
        raise AcceptanceError("restored Object DB is missing tables: %s" % missing)
    return {"integrity_check": integrity, "sqlite_user_version": version,
            "sha256": _sha(path), "table_counts": counts,
            "table_content_sha256": hashes,
            "semantic_groups": {
                "attention": {name: counts[name] for name in ("area", "goal", "focus")},
                "project": {name: counts[name] for name in
                            ("project", "project_member", "project_intent_node",
                             "project_intent_link")},
                "workitem_runtime": {name: counts[name] for name in _RUNTIME_TABLES},
            }}


def _tree_inventory(root: Path, selections):
    files = []
    for label, relative in selections:
        selected = root / relative
        if selected.is_file() and not selected.is_symlink():
            files.append((label, selected.relative_to(root).as_posix(), _sha(selected)))
        elif selected.is_dir() and not selected.is_symlink():
            for path in sorted(selected.rglob("*")):
                if path.is_file() and not path.is_symlink() and ".git" not in path.parts:
                    files.append((label, path.relative_to(root).as_posix(), _sha(path)))
    by_label = {}
    for label, _, _ in files:
        by_label[label] = by_label.get(label, 0) + 1
    return {"files": len(files), "by_kind": dict(sorted(by_label.items())),
            "content_sha256": _canonical_sha(files)}


def _durable_inventory(root: Path):
    rows = []
    counts = {"project-documents": 0, "work-units": 0, "backlog": 0,
              "project-memory": 0, "global-memory": 0}
    for path in sorted((root / "projects").glob("**/*")):
        if not path.is_file() or path.is_symlink():
            continue
        relative = path.relative_to(root).as_posix()
        if "/work/" in relative:
            kind = "backlog" if "/backlog/" in relative else "work-units"
        elif "/memory/" in relative:
            kind = "project-memory"
        elif "/docs/" in relative:
            kind = "project-documents"
        else:
            continue
        counts[kind] += 1
        rows.append((kind, relative, _sha(path)))
    global_root = root / "global" / "memory"
    if global_root.is_dir() and not global_root.is_symlink():
        for path in sorted(global_root.rglob("*")):
            if path.is_file() and not path.is_symlink():
                counts["global-memory"] += 1
                rows.append(("global-memory", path.relative_to(root).as_posix(), _sha(path)))
    return {"files": len(rows), "by_kind": counts,
            "content_sha256": _canonical_sha(rows)}


def _collect_refs(database: Path, durable: Path):
    refs = set()
    uri = "file:%s?mode=ro" % database.resolve().as_posix()
    with sqlite3.connect(uri, uri=True) as connection:
        connection.row_factory = sqlite3.Row
        for table in ("goal", "project", "workitem"):
            for row in connection.execute('SELECT context_json FROM "%s"' % table):
                config = json.loads(row[0])
                refs.update(config.get("environment", {}).get("explicit_refs") or ())
                refs.update(item.get("ref") for item in config.get("sources") or ()
                            if item.get("ref") and not item.get("disabled"))
        for row in connection.execute("SELECT doc, board_ref, root_card_ref FROM workitem"):
            document = json.loads(row[0])
            refs.update(value for value in
                        (document.get("artifact_index_ref"), row[1], row[2]) if value)
        for row in connection.execute("SELECT target_ref, doc FROM record"):
            refs.add(row[0])
            document = json.loads(row[1])
            refs.update(document.get("evidence_refs") or ())
    for index in sorted(durable.glob("projects/*/work/**/artifact-index.yaml")):
        document = yaml.safe_load(index.read_text(encoding="utf-8")) or {}
        for artifact in document.get("artifacts") or ():
            refs.update(artifact.get("refs") or ())
            refs.update(artifact.get("verified_by_refs") or ())
    return sorted(ref for ref in refs if isinstance(ref, str) and _REF.match(ref))


def _unit_root(durable: Path, project: str, unit: str):
    live = durable / "projects" / project / "work" / unit
    archived = durable / "projects" / project / "work" / "_archive" / unit
    return live if live.is_dir() else archived


def _resolve_ref(ref: str, *, database: Path, durable: Path, application: Path,
                 desk: Path, notebook: Path):
    parsed = urlsplit(ref)
    scheme, owner = parsed.scheme, parsed.netloc
    parts = [part for part in parsed.path.split("/") if part]
    if scheme in {"area", "goal", "project"}:
        table = scheme
        key = "slug"
        with sqlite3.connect("file:%s?mode=ro" % database.resolve().as_posix(), uri=True) as db:
            return db.execute('SELECT 1 FROM "%s" WHERE "%s"=?' % (table, key),
                              (owner,)).fetchone() is not None
    if scheme == "workitem":
        with sqlite3.connect("file:%s?mode=ro" % database.resolve().as_posix(), uri=True) as db:
            return db.execute("SELECT 1 FROM workitem WHERE project=? AND id=?",
                              (owner, parts[0] if parts else "")).fetchone() is not None
    if scheme == "work":
        if not parts:
            return False
        root = _unit_root(durable, owner, parts[0])
        target = root.joinpath(*parts[1:]) if len(parts) > 1 else root
        return target.exists() and not target.is_symlink()
    if scheme == "kanban":
        if not parts:
            return False
        root = _unit_root(durable, owner, parts[0]) / "backlog"
        if len(parts) == 1:
            return (root / "config.yml").is_file()
        task = parts[1]
        for path in (root / "tasks").glob("*.md"):
            try:
                body = path.read_text(encoding="utf-8")
                document = yaml.safe_load(body.split("---", 2)[1]) or {}
            except (OSError, UnicodeError, IndexError, yaml.YAMLError):
                continue
            if document.get("id") == task:
                return True
        return False
    if scheme == "repo":
        if owner != "one-creator" or not parts:
            return False
        target = application.joinpath(*parts)
        return target.exists() and not target.is_symlink()
    if scheme == "memory":
        if owner == "global":
            target = durable / "global" / "memory" / "/".join(parts)
        else:
            project = parts[0] if owner == "project" and parts else owner
            target = durable / "projects" / project / "memory"
        return target.exists() and not target.is_symlink()
    if scheme == "desk":
        target = desk.joinpath(*parts)
        return owner == "founder" and target.exists() and not target.is_symlink()
    if scheme == "notebook":
        target = notebook.joinpath(*(parts or ([owner] if owner else [])))
        return target.exists() and not target.is_symlink()
    return False


class _RecoveredProject:
    def __init__(self, row):
        document = json.loads(row["doc"])
        self.key = row["slug"]
        self.context = json.loads(row["context_json"])
        self.goals = document.get("goals") or []

    @staticmethod
    def ref_of(key):
        return "project://%s" % key


def _context_acceptance(database: Path):
    uri = "file:%s?mode=ro" % database.resolve().as_posix()
    with sqlite3.connect(uri, uri=True) as connection:
        connection.row_factory = sqlite3.Row
        row = connection.execute(
            "SELECT slug, context_json, doc FROM project WHERE slug='one-creator'").fetchone()
    if row is None:
        raise AcceptanceError("recovered Project subject is missing")
    subject = _RecoveredProject(row)
    environment = ContextEnvironment(principal_ref="principal://founder",
                                     receiver="assistant", visibility="founder", budget=12)
    first = ProjectContext().compile(subject, environment).to_dict()
    second = ProjectContext().compile(subject, environment).to_dict()
    first_hash, second_hash = _canonical_sha(first), _canonical_sha(second)
    if first_hash != second_hash:
        raise AcceptanceError("ContextPack is not deterministic")
    unavailable_ref = "notebook://deliberately-unavailable.md"
    explicit_subject = _RecoveredProject(row)
    explicit_subject.context["environment"]["explicit_refs"] = [unavailable_ref]
    explicit_pack = ProjectContext().compile(explicit_subject, environment).to_dict()
    explicit_sources = explicit_pack["inventory"]["sources"]
    if not any(source["ref"] == unavailable_ref for source in explicit_sources):
        raise AcceptanceError("unavailable explicit Source was silently removed")
    return {"subject_ref": first["subject_ref"], "environment": {
                "principal_ref": environment.principal_ref,
                "receiver": environment.receiver,
                "visibility": environment.visibility,
                "budget": environment.budget,
            }, "first_sha256": first_hash, "second_sha256": second_hash,
            "deterministic": True, "unavailable_explicit_source_preserved": True}


def _external_unavailable(root: Path):
    missing = root / "deliberately-unavailable-notebook"
    try:
        MarkdownGitNotebook(missing).list_metadata()
    except NotebookUnavailable as error:
        return {"status": "explicit-error", "error_type": type(error).__name__,
                "source_silently_removed": False,
                "source_ref": "notebook://deliberately-unavailable.md"}
    raise AcceptanceError("unavailable Notebook authority did not fail explicitly")


def _recovery_boundary(storage_root: Path):
    catalog = StorageCatalog(storage_root=storage_root)
    rejected = []
    for store, scopes in (
            ("recovery.legacy-runtime-db", {"principal": "founder"}),
            ("recovery.workitem-export", {"principal": "founder"}),
            ("recovery.record-export", {"principal": "founder"}),
            ("recovery.legacy-provider", {})):
        try:
            catalog.location(store, **scopes)
        except StorageLocationError:
            rejected.append(store)
        else:
            raise AcceptanceError("recovery store resolved for normal runtime: %s" % store)
        catalog.location(store, purpose="recovery", **scopes)
    return {"normal_read_rejected": rejected, "recovery_purpose_resolved": rejected,
            "status": "green"}


def _write_receipt(path: Path, document):
    if path.exists() or path.is_symlink():
        raise AcceptanceError("receipt output already exists")
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    path.write_text(json.dumps(document, ensure_ascii=False, indent=2,
                               sort_keys=True) + "\n", encoding="utf-8")
    os.chmod(path, 0o600)


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--storage-root", required=True)
    parser.add_argument("--snapshot-root", required=True)
    parser.add_argument("--restore-root", required=True)
    parser.add_argument("--application-repo", required=True)
    parser.add_argument("--application-commit", required=True)
    parser.add_argument("--application-branch", default="master")
    parser.add_argument("--durable-commit", required=True)
    parser.add_argument("--durable-branch", default="storage-v2-core")
    parser.add_argument("--desk-snapshot", required=True)
    parser.add_argument("--provider-snapshot", required=True)
    parser.add_argument("--notebook-root", required=True)
    parser.add_argument("--manifest-sha256", required=True)
    parser.add_argument("--prior-restore-receipt-sha256", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args(argv)

    storage_root = Path(args.storage_root).expanduser().resolve()
    snapshot_root = Path(args.snapshot_root).expanduser().resolve()
    restore_root = Path(args.restore_root).expanduser().resolve(strict=False)
    output = Path(args.output).expanduser().resolve(strict=False)
    if not storage_root.is_dir() or not snapshot_root.is_dir():
        raise AcceptanceError("storage and snapshot roots must exist")
    try:
        snapshot_root.relative_to(storage_root)
    except ValueError:
        pass
    else:
        raise AcceptanceError("snapshot root must be outside the Storage authority")
    if restore_root.exists() or restore_root.is_symlink():
        raise AcceptanceError("acceptance restore root must not exist")
    if not re.fullmatch(r"[0-9a-f]{64}", args.manifest_sha256):
        raise AcceptanceError("manifest SHA-256 is invalid")
    if not re.fullmatch(r"[0-9a-f]{64}", args.prior_restore_receipt_sha256):
        raise AcceptanceError("prior restore receipt SHA-256 is invalid")

    restore_root.mkdir(mode=0o700, parents=False)
    artifacts = snapshot_root / "acceptance-artifacts"
    artifacts.mkdir(mode=0o700)
    central_backup = artifacts / "central-object-db.sqlite"
    central_target = restore_root / "state" / "oc.db"
    backup = create_backup(storage_root / "state" / "oc.db", central_backup)
    verified_backup = verify_backup(central_backup)
    restore_backup(central_backup, central_target)

    application_target = restore_root / "application-git"
    durable_target = restore_root / "durable-git"
    application_git = _restore_git(
        Path(args.application_repo).expanduser().resolve(), application_target,
        branch=args.application_branch, commit=args.application_commit)
    durable_git = _restore_git(
        storage_root / "durable" / "git", durable_target,
        branch=args.durable_branch, commit=args.durable_commit)

    desk_restore = restore_snapshot(
        Path(args.desk_snapshot).expanduser().resolve(), restore_root / "desk-founder")
    provider_restore = restore_snapshot(
        Path(args.provider_snapshot).expanduser().resolve(), restore_root / "provider-hermes")
    notebook_snapshot = artifacts / "notebook"
    notebook_document = create_snapshot(
        Path(args.notebook_root).expanduser().resolve(), notebook_snapshot,
        channel="notebook", scan_secrets=True)
    notebook_verified = verify_snapshot(notebook_snapshot)
    notebook_restore = restore_snapshot(notebook_snapshot, restore_root / "notebook")

    database = _database_inventory(central_target)
    files = _tree_inventory(application_target, (
        ("project-documents", "docs"),
        ("document-protocol", "project/documents"),
    ))
    durable_files = _durable_inventory(durable_target)
    refs = _collect_refs(central_target, durable_target)
    unresolved = [ref for ref in refs if not _resolve_ref(
        ref, database=central_target, durable=durable_target,
        application=application_target, desk=restore_root / "desk-founder",
        notebook=restore_root / "notebook")]
    if unresolved:
        raise AcceptanceError("explicit refs did not resolve: %s" % unresolved[:3])

    receipt = {
        "schema": 1,
        "kind": "context-refactor-empty-root-recovery-acceptance",
        "status": "green",
        "created_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "test_commit": args.application_commit,
        "manifest_sha256": args.manifest_sha256,
        "prior_restore_receipt_sha256": args.prior_restore_receipt_sha256,
        "restore_root": str(restore_root),
        "central_object_db": {
            "backup_sha256": backup["sha256"],
            "backup_manifest_sha256": _sha(Path(backup["manifest"])),
            "backup_verified": verified_backup["ok"],
            **database,
        },
        "git_restores": {"application": application_git, "durable": durable_git},
        "semantic_inventory": {
            "project_documents": files,
            "durable_authorities": durable_files,
            "desk": {**desk_restore,
                     "snapshot": verify_snapshot(Path(args.desk_snapshot).resolve())},
            "notebook": {"snapshot": {
                             key: notebook_document[key] for key in
                             ("channel", "payload_digest", "files", "directories",
                              "symlinks", "bytes")},
                         "verify": notebook_verified, "restore": notebook_restore},
            "provider_home": {**provider_restore,
                              "snapshot": verify_snapshot(
                                  Path(args.provider_snapshot).resolve())},
        },
        "context_pack": _context_acceptance(central_target),
        "explicit_ref_resolution": {"discovered": len(refs), "resolved": len(refs),
                                    "unresolved": [], "refs_sha256": _canonical_sha(refs)},
        "unavailable_external_authority": _external_unavailable(restore_root),
        "recovery_authority_boundary": _recovery_boundary(restore_root),
    }
    _write_receipt(output, receipt)
    print(json.dumps({"status": "green", "receipt": str(output),
                      "receipt_sha256": _sha(output),
                      "test_commit": args.application_commit,
                      "context_pack_sha256": receipt["context_pack"]["first_sha256"],
                      "explicit_refs": len(refs)},
                     ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (AcceptanceError, OSError, sqlite3.DatabaseError, yaml.YAMLError) as error:
        print("context recovery acceptance failed: %s" % error, file=sys.stderr)
        raise SystemExit(1)
