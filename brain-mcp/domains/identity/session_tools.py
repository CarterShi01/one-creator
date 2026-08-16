"""brain-mcp · Cockpit L2 session storage -- index plus each round's
original question text, **never the answer text**.

Authoritative design: `docs/design/3-surfaces/surfaces.md` §3 (the
three-layer model), §5.4 (where sessions are stored), §7.3 (the three
boundaries). Storage layer: migrated from a single `index.json` file
(read/written as a whole) to `oc.db`'s `session` table (one row per
session, `doc` holds the full JSON). **The public surface is
unchanged, byte-for-byte.**

## Why this lives in the private domain and not the panel

The panel runs on a **publicly exposed machine** and is designed as a
relay with no persistent state. The design's split criterion is:
whatever needs to be **remembered** belongs in the private domain,
whatever gets **fully answered within one screen** stays in the panel
-- and session persistence is, by definition, "remembering." Putting
it in the panel would mean: (1) giving the public surface its first
on-disk file, (2) losing it on any machine change or reinstall, and
(3) losing history along with everything else if the public-facing
machine were ever compromised.

## What is stored, and what isn't

Stored: a `SessionRef` (id / owner / anchor / preview / timestamps /
which actions ran) plus, for each round, the **original question text
plus a run pointer**.

Not stored: **the answer text**. Answers live in the panel's
`BotRunStore` with a TTL (currently 24h); after expiry, the list can
still answer "what did I ask back then," but the answer itself is
honestly marked expired -- **never faked from elsewhere**.

## Where it lives, and the backup boundary

The session index is written into the central Storage `oc.object-db`
`session` table with an explicit `owner_ref` predicate -- it never enters the
Hermes Provider Home, and never enters the OC Memory ingestion
surface. Question text is unreviewed free-form input; only
conclusions that pass through the promotion gate are allowed into
long-term Memory. The `session` table currently isn't exported;
off-machine backup is tracked as a Storage backup TODO (see
`docs/design/5-storage/storage.md` §4 and `docs/TODO.md`).

## What the storage migration didn't change

Reading, modifying, and writing back a single session is now "SELECT
one row -> modify in Python -> UPDATE," wrapped in a `BEGIN IMMEDIATE`
transaction -- the same atomicity guarantee as the old
implementation's "read the whole JSON array, change one entry,
atomically replace the entire file," just without needing to move a
few hundred unrelated sessions every time one changes.
"""
from __future__ import annotations

import json
import os
import re
import sys
import uuid
from datetime import datetime, timezone

_STORE_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "store")
if _STORE_DIR not in sys.path:
    sys.path.insert(0, _STORE_DIR)

import oc_store  # noqa: E402

INDEX_FILE = "index.json"           # a historical constant, no longer the source-of-truth path, kept for reference
ANCHOR_KINDS = frozenset({"project", "workitem", "goal", "area", "idea"})
SLUG = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
SESSION_ID = re.compile(r"^sess-[0-9a-f-]{8,40}$")

MAX_SESSIONS_PER_OWNER = 200
MAX_TURNS_PER_SESSION = 100
MAX_QUESTION_CHARS = 2000
PREVIEW_CHARS = 60


def _db():
    override = os.environ.get("OC_SESSIONS_DB")
    return os.path.abspath(os.path.expanduser(override)) if override else None


def _conn():
    return oc_store.connect_closing(_db())


def _root():
    """Compatibility shim for isolated tests; production returns the one
    central object DB and row ownership remains explicit in SQL."""
    return _db() or oc_store.db_path()


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _preview(question):
    line = " ".join(str(question or "").split())
    return line[:PREVIEW_CHARS] + "…" if len(line) > PREVIEW_CHARS else line


def _public(session):
    return {key: value for key, value in session.items() if key != "owner"}


def _ref(session):
    return {key: value for key, value in session.items() if key not in ("owner", "turns")}


def clean_anchor(anchor):
    """anchor must land within the closed set; a malformed shape returns
    None -- callers must treat that as a reason to reject, **never
    silently drop it** (dropping it would produce an orphan session with
    nowhere to attach, and attachment is exactly where this design
    improves on a flat list)."""
    if anchor is None:
        return None
    if not isinstance(anchor, dict):
        return False
    kind, slug = anchor.get("kind"), anchor.get("slug")
    if kind not in ANCHOR_KINDS or not isinstance(slug, str) or not SLUG.match(slug):
        return False
    out = {"kind": kind, "slug": slug}
    label = anchor.get("label")
    if isinstance(label, str) and label.strip():
        out["label"] = label.strip()[:80]
    return out


def create(owner, runtime="panel", anchor=None):
    checked = clean_anchor(anchor)
    if checked is False:
        return {"ok": False, "error": "anchor 形状或 kind 不在闭集"}
    at = _now()
    session = {
        "schema_version": 1,
        "id": "sess-%s" % uuid.uuid4().hex[:24],
        "hermes_session_id": None,
        "runtime": runtime if runtime in ("panel", "hermes") else "panel",
        "preview": "",
        "created_at": at,
        "updated_at": at,
        "flow_ids": [],
        "turns": [],
        "owner": owner,
    }
    if checked:
        session["anchor"] = checked
    with _conn() as conn:
        with oc_store.txn(conn):
            owner_key = oc_store.owner_ref(owner)
            conn.execute(
                "INSERT INTO session(id,owner_ref,created_at,updated_at,doc) VALUES (?,?,?,?,?)",
                (session["id"], owner_key, at, at,
                 json.dumps(session, ensure_ascii=False)))
            # Caps are enforced per owner: even the private domain
            # doesn't allow an unbounded store. Evicts the oldest
            # sessions **belonging to this owner** (by creation order)
            # and never touches anyone else's -- the same eviction order
            # as the old implementation's "insert(0, ...) then trim the
            # tail."
            conn.execute(
                "DELETE FROM session WHERE owner_ref=? AND id NOT IN ("
                "  SELECT id FROM session WHERE owner_ref=? ORDER BY created_at DESC,id DESC LIMIT ?)",
                (owner_key, owner_key, MAX_SESSIONS_PER_OWNER))
    return {"ok": True, "session": _public(session)}


def list_(owner):
    with _conn() as conn:
        rows = conn.execute(
            "SELECT doc FROM session WHERE owner_ref=? ORDER BY updated_at DESC",
            (oc_store.owner_ref(owner),)).fetchall()
    return {"ok": True, "sessions": [_ref(json.loads(row["doc"])) for row in rows]}


def grouped(owner):
    """Groups by anchor. Unattached sessions land in the **last** group --
    a fallback, not the primary view (`contract/session.ts`: don't copy
    ChatGPT's flat list, that's a compromise on their part, not a
    virtue)."""
    buckets = {}
    order = []
    for ref in list_(owner)["sessions"]:
        anchor = ref.get("anchor")
        key = "%s:%s" % (anchor["kind"], anchor["slug"]) if anchor else ""
        if key not in buckets:
            buckets[key] = {"anchor": anchor, "sessions": []}
            order.append(key)
        buckets[key]["sessions"].append(ref)
    anchored = [buckets[key] for key in order if key]
    free = [buckets[key] for key in order if not key]
    return {"ok": True, "groups": anchored + free}


def get(owner, session_id):
    with _conn() as conn:
        row = conn.execute(
            "SELECT doc FROM session WHERE id=? AND owner_ref=?",
            (str(session_id or ""), oc_store.owner_ref(owner))).fetchone()
    if row is None:
        # a nonexistent session and one that isn't yours return the **exact same** not_found -- never leaking "this session exists but isn't yours."
        return {"ok": False, "error": "not_found"}
    return {"ok": True, "session": _public(json.loads(row["doc"]))}


def append_turn(owner, session_id, question, run_id, flow_id=None):
    text = str(question or "").strip()
    if not text or not str(run_id or "").strip():
        return {"ok": False, "error": "question 与 run_id 必填"}
    with _conn() as conn:
        with oc_store.txn(conn):
            row = conn.execute(
                "SELECT doc FROM session WHERE id=? AND owner_ref=?",
                (str(session_id or ""), oc_store.owner_ref(owner))).fetchone()
            if row is None:
                return {"ok": False, "error": "not_found"}
            item = json.loads(row["doc"])
            at = _now()
            turn = {"question": text[:MAX_QUESTION_CHARS], "run_id": str(run_id), "at": at}
            if flow_id:
                turn["flow_id"] = str(flow_id)
            item["turns"] = (item.get("turns") or [])[-(MAX_TURNS_PER_SESSION - 1):] + [turn]
            item["updated_at"] = at
            # preview is taken from the **first round**: the list
            # needs to answer "what is this conversation about," and
            # that's decided by how it started; using the last round
            # instead would make the same session keep renaming itself
            # and become impossible to find again.
            if not item.get("preview"):
                item["preview"] = _preview(text)
            if flow_id and flow_id not in item.get("flow_ids", []):
                item["flow_ids"] = list(item.get("flow_ids") or []) + [str(flow_id)]
            conn.execute(
                "UPDATE session SET updated_at=?,doc=? WHERE id=? AND owner_ref=?",
                (at, json.dumps(item, ensure_ascii=False), str(session_id or ""),
                 oc_store.owner_ref(owner)))
    return {"ok": True, "session": _public(item)}


def remove(owner, session_id):
    with _conn() as conn:
        with oc_store.txn(conn):
            removed = conn.execute(
                "DELETE FROM session WHERE id=? AND owner_ref=?",
                (str(session_id or ""), oc_store.owner_ref(owner))).rowcount
    if not removed:
        return {"ok": False, "error": "not_found"}
    return {"ok": True}
