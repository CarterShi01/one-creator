"""brain-mcp - native/store/oc_export: converting between the storage
format and the backup format.

## Why this exists

The database is SQLite, meaning binary. Committing it directly into git
would hit three problems at once: it can't be diffed, it gets rewritten
in full on every change, and it can't be meaningfully reviewed. So the
database runs live while a text backup rides alongside it: on write, an
export runs synchronously into the storage catalog's declared recovery
paths for work items and records, carried onward by the durable git
backup chain.

The export shape is never a runtime-compatible backend — it exists only
for recovery verification. A normal read always goes back to the
authoritative database; the importer's job is to prove the export can
actually be recovered, and production logic is never allowed to read
from the recovery store.

## Two shapes, two separate reasons — don't unify them

Mutable entities, such as a work item, become one YAML file per entity —
editing one commits exactly one file, with full per-entity git history
preserved. An append-only ledger, such as records, becomes an appended
JSONL file — appending by nature produces a clean diff, and splitting
it into hundreds of individual files would add noise with no benefit.

## Eventually consistent and self-healing, deliberately avoiding a two-phase commit

The write path is: commit to the database, export to file, then record
the export state. A crash in the middle leaves the database ahead of
the export. A dirty-refs check identifies exactly which rows fell
behind using a single indexed query, and a sweep re-exports them; a
backup script calls that sweep before every commit. So an export is
allowed to lag temporarily, but never allowed to lag silently — lagging
is a queryable state, never something left to guesswork.

## The importer exists for more than migration

It's the export mechanism's own acceptance device: export, then import,
then compare a state hash between the two. Without it, a bug in the
exporter could silently corrupt every backup, and a corrupted backup is
only ever discovered on the day you actually need to recover from it —
the worst possible moment for that kind of failure.

"""
import datetime
import hashlib
import json
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import atomic_file  # noqa: E402
import oc_store  # noqa: E402
import storage_port  # noqa: E402

RECORDS_RELPATH = os.path.join("memories", "records", "index.jsonl")
_LEDGER_REF = "index.jsonl"          # the fixed ref used for the
# record ledger inside export_state


def _now():
    return datetime.datetime.now().astimezone().replace(microsecond=0).isoformat()


def _yaml():
    import yaml
    return yaml


def _has_column(conn, table, column):
    return any(row[1] == column for row in conn.execute("PRAGMA table_info(%s)" % table))


# paths

def export_home(home=None):
    """The export root is the home directory. Defaults to the same home the
database itself lives in — they must share a source, or the export
would be someone else's data."""
    if home:
        return os.path.abspath(os.path.expanduser(home))
    return os.path.dirname(oc_store.db_path())


def workitem_path(project, workitem_id, home=None, projects_root=None):
    """Field-for-field identical to today's convention — the work-item
    store's own default root is exactly the projects subdirectory under
    home.

    projects_root pins the projects directory directly, since the store
    itself holds it and tests rely on it for isolation; if unset, it's
    derived from home instead. If neither is given, falls back to the
    home directory the database itself lives in.
    """
    if projects_root:
        base = os.path.abspath(os.path.expanduser(projects_root))
        return os.path.join(base, project, "workitems", workitem_id + ".yaml")
    if home:
        return os.path.join(export_home(home), "projects", project,
                            "workitems", workitem_id + ".yaml")
    if storage_port.configured():
        base = storage_port.container(
            "recovery.workitem-export", principal=storage_port.principal(), purpose="recovery")
        return os.path.join(base, project, workitem_id + ".yaml")
    return os.path.join(export_home(), "projects", project,
                        "workitems", workitem_id + ".yaml")


def records_path(home=None):
    if home is None and storage_port.configured():
        return os.path.join(storage_port.container(
            "recovery.record-export", principal=storage_port.principal(),
            purpose="recovery"), "index.jsonl")
    return os.path.join(export_home(home), RECORDS_RELPATH)


# export

def _mark_exported(conn, entity, ref, rev, path):
    conn.execute(
        "INSERT INTO export_state(entity, ref, exported_rev, exported_at, path)"
        " VALUES (?,?,?,?,?)"
        " ON CONFLICT(entity, ref) DO UPDATE SET"
        "   exported_rev=excluded.exported_rev,"
        "   exported_at=excluded.exported_at,"
        "   path=excluded.path",
        (entity, ref, int(rev), _now(), path))


def export_workitem(conn, ref, home=None, projects_root=None):
    """Writes one WorkItem out as YAML. Returns the path written.

    Keeping key order unsorted is a contract, not a preference — the
    existing atomic-write helper already writes this way, and switching
    to sorted keys would blow up the diff across every existing entity
    at once, drowning out what actually changed in this commit.
    """
    row = conn.execute(
        "SELECT ref, project, id, revision, doc FROM workitem WHERE ref=?", (ref,)).fetchone()
    if row is None:
        raise KeyError("unknown WorkItem: %s" % ref)
    document = json.loads(row["doc"])
    path = workitem_path(row["project"], row["id"], home, projects_root)
    text = _yaml().safe_dump(document, allow_unicode=True, sort_keys=False)
    atomic_file.write_text(path, text)
    _mark_exported(conn, "workitem", row["ref"], row["revision"], path)
    conn.commit()
    return path


def export_records(conn, home=None):
    """Appends not-yet-exported receipts into the JSONL file. Returns how
    many were appended.

    Encoding matches an existing append function byte for byte —
    separators and sorted keys — otherwise the same record written
    through two different paths would come out differently, producing a
    phantom change in the diff for content that never actually changed.
    """
    row = conn.execute(
        "SELECT exported_rev FROM export_state WHERE entity='record' AND ref=?",
        (_LEDGER_REF,)).fetchone()
    since = int(row["exported_rev"]) if row else 0
    owner_expr = "owner" if _has_column(conn, "record", "owner") else "'' AS owner"
    pending = conn.execute(
        "SELECT seq, %s, doc FROM record WHERE seq > ? ORDER BY seq" % owner_expr,
        (since,)).fetchall()
    if not pending:
        return 0
    path = records_path(home)
    envelopes = []
    for item in pending:
        document = json.loads(item["doc"])
        # Recovery metadata is intentionally outside the Records business
        # document.  Old exports omit it and therefore replay as unowned.
        if item["owner"]:
            document["owner"] = item["owner"]
        envelopes.append(document)
    chunk = "".join(json.dumps(document, ensure_ascii=False,
                               separators=(",", ":"), sort_keys=True) + "\n"
                    for document in envelopes)
    atomic_file.append_text(path, chunk)
    _mark_exported(conn, "record", _LEDGER_REF, pending[-1]["seq"], path)
    conn.commit()
    return len(pending)


def dirty_refs(conn):
    """Entities never exported, or exported but now behind. This is the
reconciliation itself — no separate script is needed."""
    workitems = [r["ref"] for r in conn.execute(
        "SELECT w.ref FROM workitem w"
        " LEFT JOIN export_state e ON e.entity='workitem' AND e.ref=w.ref"
        " WHERE e.exported_rev IS NULL OR e.exported_rev <> w.revision"
        " ORDER BY w.ref").fetchall()]
    row = conn.execute(
        "SELECT exported_rev FROM export_state WHERE entity='record' AND ref=?",
        (_LEDGER_REF,)).fetchone()
    since = int(row["exported_rev"]) if row else 0
    pending = int(conn.execute(
        "SELECT count(*) FROM record WHERE seq > ?", (since,)).fetchone()[0])
    return {"workitem": workitems, "record": pending}


def sweep(conn, home=None, projects_root=None):
    """Re-exports every dirty row. Idempotent — running it again just
rewrites the same content."""
    dirty = dirty_refs(conn)
    for ref in dirty["workitem"]:
        export_workitem(conn, ref, home, projects_root)
    appended = export_records(conn, home)
    return {"workitems": len(dirty["workitem"]), "records": appended}


def export_all(conn, home=None, projects_root=None):
    """A full export, ignoring the export state entirely. Used for disaster
recovery and verification, never on a hot path."""
    refs = [r["ref"] for r in conn.execute("SELECT ref FROM workitem ORDER BY ref").fetchall()]
    for ref in refs:
        export_workitem(conn, ref, home, projects_root)
    conn.execute("DELETE FROM export_state WHERE entity='record'")
    conn.commit()
    path = records_path(home)
    if os.path.exists(path):
        os.unlink(path)
    appended = export_records(conn, home)
    return {"workitems": len(refs), "records": appended}


# import — used for migration, and as the export mechanism's own
# acceptance device

def _owner_of(ref):
    text = str(ref or "")
    for scheme in ("principal://", "agent://"):
        if text.startswith(scheme):
            return text[len(scheme):]
    return ""


def columns_from(document):
    runtime = document.get("runtime") or {}
    project_ref = str(document.get("project_ref") or "")
    project = project_ref[len("project://"):] if project_ref.startswith("project://") else ""
    return {
        "ref": "workitem://%s/%s" % (project, document.get("id")),
        "id": str(document.get("id") or ""),
        "project": project,
        "status": str(document.get("status") or ""),
        "owner": _owner_of(document.get("created_by_ref")),
        "board_ref": runtime.get("board_ref"),
        "root_card_ref": runtime.get("root_card_ref"),
        "binding_state": runtime.get("binding_state"),
        "revision": int(document.get("revision") or 0),
        "created_at": str(document.get("created_at") or ""),
        "updated_at": str(document.get("updated_at") or ""),
        "doc": json.dumps(document, ensure_ascii=False),
    }


def upsert_workitem(conn, document):
    """Writes one manifest into the table. A pure projection, never
validating — validation is the caller's own obligation at write time."""
    cols = columns_from(document)
    conn.execute(
        "INSERT INTO workitem(ref,id,project,status,owner,board_ref,root_card_ref,"
        " binding_state,revision,created_at,updated_at,doc)"
        " VALUES (:ref,:id,:project,:status,:owner,:board_ref,:root_card_ref,"
        " :binding_state,:revision,:created_at,:updated_at,:doc)"
        " ON CONFLICT(ref) DO UPDATE SET"
        "  id=excluded.id, project=excluded.project, status=excluded.status,"
        "  owner=excluded.owner, board_ref=excluded.board_ref,"
        "  root_card_ref=excluded.root_card_ref, binding_state=excluded.binding_state,"
        "  revision=excluded.revision, created_at=excluded.created_at,"
        "  updated_at=excluded.updated_at, doc=excluded.doc",
        cols)
    return cols["ref"]


def import_workitems(conn, root=None, home=None):
    """Reads every work-item YAML file back into the database. Returns an
imported count and any errors."""
    yaml = _yaml()
    storage_shape = root is None and home is None and storage_port.configured()
    base = (storage_port.container(
        "recovery.workitem-export", principal=storage_port.principal(), purpose="recovery")
            if storage_shape else root or os.path.join(export_home(home), "projects"))
    imported, errors = 0, []
    if not os.path.isdir(base):
        return {"imported": 0, "errors": []}
    for project in sorted(os.listdir(base)):
        directory = os.path.join(base, project) if storage_shape else os.path.join(
            base, project, "workitems")
        if not os.path.isdir(directory):
            continue
        for filename in sorted(os.listdir(directory)):
            if not filename.startswith("wi_") or not filename.endswith(".yaml"):
                continue
            path = os.path.join(directory, filename)
            try:
                with open(path, encoding="utf-8") as stream:
                    document = yaml.safe_load(stream) or {}
                if not isinstance(document, dict):
                    raise ValueError("manifest must be an object")
                upsert_workitem(conn, document)
                imported += 1
            except Exception as error:  # noqa: BLE001 — one malformed
            # entity shouldn't halt the whole migration
                errors.append({"path": path, "error": "%s: %s" % (type(error).__name__, error)})
    conn.commit()
    return {"imported": imported, "errors": errors}


def import_records(conn, path=None, home=None):
    """Reads the JSONL file back into the record table, assigning sequence
numbers in file order — order is exactly the ledger's own order."""
    target = path or records_path(home)
    imported, errors = 0, []
    if not os.path.isfile(target):
        return {"imported": 0, "errors": []}
    with open(target, encoding="utf-8") as stream:
        for number, line in enumerate(stream, 1):
            if not line.strip():
                continue
            try:
                document = json.loads(line)
                owner = str(document.pop("owner", "") or "")
                if owner:
                    import principal_ctx
                    if principal_ctx.normalize(owner) != owner:
                        raise ValueError("invalid recovery owner")
                targets = document.get("target_refs") or []
                conn.execute(
                    "INSERT INTO record(id,at,kind,actor,target_ref,outcome,owner,doc)"
                    " VALUES (?,?,?,?,?,?,?,?)"
                    " ON CONFLICT(id) DO NOTHING",
                    (document.get("receipt_id"), document.get("timestamp"),
                     document.get("type"), document.get("actor"),
                     targets[0] if targets else None, document.get("outcome"), owner,
                     json.dumps(document, ensure_ascii=False)))
                imported += 1
            except Exception as error:  # noqa: BLE001
                errors.append({"line": number, "error": "%s: %s" % (type(error).__name__, error)})
    conn.commit()
    return {"imported": imported, "errors": errors}


# verification

def state_hash(conn):
    """A deterministic hash of the database's own content — the criterion
    for an export/import round trip.

    Hashes only business content, excluding the export-state bookkeeping
    (which is expected to legitimately differ between the two) and a
    record's own sequence number (auto-incrementing, and possibly
    different on replay — order is guaranteed by an explicit ordering
    clause instead). A document field is normalized as sorted-key JSON
    first, avoiding false positives caused purely by field ordering.
    """
    digest = hashlib.sha256()
    for row in conn.execute(
            "SELECT ref,id,project,status,owner,board_ref,root_card_ref,binding_state,"
            " revision,created_at,updated_at,doc FROM workitem ORDER BY ref"):
        fields = list(row)
        fields[-1] = json.dumps(json.loads(row["doc"]), sort_keys=True, ensure_ascii=False)
        digest.update(repr(fields).encode("utf-8"))
    owner_expr = "owner" if _has_column(conn, "record", "owner") else "'' AS owner"
    for row in conn.execute(
            "SELECT id,at,kind,actor,target_ref,outcome,%s,doc "
            "FROM record ORDER BY id" % owner_expr):
        fields = list(row)
        fields[-1] = json.dumps(json.loads(row["doc"]), sort_keys=True, ensure_ascii=False)
        digest.update(repr(fields).encode("utf-8"))
    return digest.hexdigest()


def verify(conn, home=None):
    """A round-trip acceptance check: export, import into a fresh database,
    compare the state hash between the two. Returns ok, the before and
    after hashes, and related detail.

    This is the export mechanism's only trustworthy self-check —
    seeing that a file was written proves nothing about whether it was
    written correctly.
    """
    import shutil
    import tempfile
    staging = tempfile.mkdtemp(prefix="oc-export-verify-")
    try:
        export_all(conn, home=staging)
        before = state_hash(conn)
        replica_path = os.path.join(staging, "replica.db")
        oc_store.reset_init_cache()
        with oc_store.connect_closing(replica_path) as replica:
            wi = import_workitems(replica, home=staging)
            rec = import_records(replica, home=staging)
            after = state_hash(replica)
        return {"ok": before == after, "before": before, "after": after,
                "workitems": wi["imported"], "records": rec["imported"],
                "errors": (wi["errors"] + rec["errors"])[:10]}
    finally:
        shutil.rmtree(staging, ignore_errors=True)
        oc_store.reset_init_cache()


# ── CLI ──────────────────────────────────────────────────────────────────────

def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__.strip().splitlines()[0])
        print("用法: oc_export.py {export|import|verify|sweep|status} [--home DIR]")
        return 2
    command = argv[0]
    home = None
    if "--home" in argv:
        home = argv[argv.index("--home") + 1]
    with oc_store.connect_closing() as conn:
        if command == "export":
            print(json.dumps(export_all(conn, home), ensure_ascii=False))
        elif command == "sweep":
            print(json.dumps(sweep(conn, home), ensure_ascii=False))
        elif command == "import":
            wi = import_workitems(conn, home=home)
            rec = import_records(conn, home=home)
            print(json.dumps({"workitems": wi, "records": rec}, ensure_ascii=False))
        elif command == "verify":
            result = verify(conn, home)
            print(json.dumps(result, ensure_ascii=False))
            return 0 if result["ok"] else 1
        elif command == "status":
            dirty = dirty_refs(conn)
            print(json.dumps({"counts": oc_store.table_counts(conn),
                              "dirty_workitems": len(dirty["workitem"]),
                              "pending_records": dirty["record"]}, ensure_ascii=False))
        else:
            print("未知命令: %s" % command, file=sys.stderr)
            return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
