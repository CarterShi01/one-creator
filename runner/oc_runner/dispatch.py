"""Best-effort wake-up hints for idle Runners.

Presence moved out.  It is an observation about a seat, and observations are the
Activity domain's (`activity/`, with its runtime in `domains/activity/`); what
remains here is the kick sequence, which is not an observation at all — it is
dispatch telling an idle Runner that its project has work, so it belongs with
dispatch.

This module deliberately does *not* model a second task queue.  Cards and their
leases remain authoritative, and a kick is only a monotonically increasing
invalidation sequence which lets an idle Runner poll sooner.  Losing it costs a
poll interval and nothing else.
"""
from __future__ import annotations

import datetime as DT
from contextlib import contextmanager

from oc_app.persistence.object_db import connect, immediate_transaction


@contextmanager
def _conn():
    connection = connect()
    try:
        yield connection
    finally:
        connection.close()


def _owner_ref(value):
    text = str(value or "anonymous").strip().lower()
    return text if text.startswith("principal://") else "principal://%s" % text


def _now_iso():
    return DT.datetime.now(DT.timezone.utc).isoformat().replace("+00:00", "Z")


def _bounded_projects(projects):
    return sorted({str(item).strip() for item in (projects or []) if str(item).strip()})[:100]


def _kick_map(conn, owner_ref, projects):
    names = _bounded_projects(projects)
    if not names:
        return {}
    marks = ",".join("?" for _ in names)
    rows = conn.execute(
        "SELECT project,seq FROM runner_kick WHERE owner_ref=? AND project IN (%s)" % marks,
        [owner_ref, *names]).fetchall()
    found = {str(row["project"]): int(row["seq"] or 0) for row in rows}
    return {name: found.get(name, 0) for name in names}


def kick(owner, project):
    project = str(project or "").strip()
    if not owner or not project:
        return {"ok": False, "error": "owner-and-project-required"}
    stamp = _now_iso()
    owner_key = _owner_ref(owner)
    with _conn() as conn:
        with immediate_transaction(conn):
            conn.execute(
                "INSERT INTO runner_kick(owner_ref,project,seq,updated_at) VALUES(?,?,1,?)"
                " ON CONFLICT(owner_ref,project) DO UPDATE SET seq=runner_kick.seq+1,"
                "updated_at=excluded.updated_at", (owner_key, project, stamp))
            row = conn.execute(
                "SELECT seq FROM runner_kick WHERE owner_ref=? AND project=?",
                (owner_key, project)).fetchone()
    return {"ok": True, "project": project, "seq": int(row["seq"]), "at": stamp}


def kick_levels(owner, projects):
    """Current kick water marks for a set of projects.

    Split out because the heartbeat tool still returns them: a Runner learns
    "your project got work" from the same round trip that reports it is alive.
    Those are two facts owned by two domains, and the tool composes them rather
    than either domain reaching into the other.
    """
    owner_key = _owner_ref(owner)
    with _conn() as conn:
        return _kick_map(conn, owner_key, projects)


__all__ = ["kick", "kick_levels"]
