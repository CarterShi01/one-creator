"""Ephemeral Runner Node presence and best-effort wake-up hints.

This module deliberately does *not* model a second task queue.  Cards and their
leases remain authoritative.  A node row is only a heartbeat projection; a kick
is only a monotonically increasing invalidation sequence which lets an idle
Runner poll sooner.
"""
from __future__ import annotations

import datetime as DT
import json
import time

import oc_store


ONLINE_SECONDS = 90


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


def heartbeat(*, owner, runner_id, driver="", executor="", hand_ref="", projects=None,
              capacity=0, active=0, health="ok", renew_errors=0, last_error=""):
    runner_id = str(runner_id or "").strip()
    if not owner or not runner_id:
        return {"ok": False, "error": "owner-and-runner-id-required"}
    names = _bounded_projects(projects)
    now, stamp = time.time(), _now_iso()
    state = str(health or "unknown").strip().lower()
    if state not in {"ok", "degraded", "blocked", "unknown"}:
        state = "unknown"
    owner_key = oc_store.owner_ref(owner)
    with oc_store.connect_closing(principal=owner) as conn:
        with oc_store.txn(conn):
            conn.execute(
                "INSERT INTO runner_node(owner_ref,runner_id,driver,executor,hand_ref,projects,"
                "capacity,active,health,renew_errors,last_error,doc,last_seen,updated_at)"
                " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)"
                " ON CONFLICT(owner_ref,runner_id) DO UPDATE SET driver=excluded.driver,"
                "executor=excluded.executor,hand_ref=excluded.hand_ref,projects=excluded.projects,"
                "capacity=excluded.capacity,active=excluded.active,health=excluded.health,"
                "renew_errors=excluded.renew_errors,last_error=excluded.last_error,"
                "last_seen=excluded.last_seen,updated_at=excluded.updated_at",
                (owner_key, runner_id, str(driver or ""), str(executor or ""), str(hand_ref or ""),
                 json.dumps(names, ensure_ascii=False), max(0, int(capacity or 0)),
                 max(0, int(active or 0)), state, max(0, int(renew_errors or 0)),
                 str(last_error or "")[:500], "{}", now, stamp))
        kicks = _kick_map(conn, owner_key, names)
    return {"ok": True, "runner_id": runner_id, "at": stamp, "kicks": kicks}


def list_nodes(owner, *, online_seconds=ONLINE_SECONDS, limit=100):
    cutoff = time.time() - max(5, int(online_seconds or ONLINE_SECONDS))
    owner_key = oc_store.owner_ref(owner)
    with oc_store.connect_closing(principal=owner) as conn:
        rows = conn.execute(
            "SELECT * FROM runner_node WHERE owner_ref=? ORDER BY last_seen DESC LIMIT ?",
            (owner_key, max(1, min(500, int(limit or 100))))).fetchall()
    out = []
    for row in rows:
        try:
            projects = json.loads(row["projects"] or "[]")
        except (TypeError, ValueError):
            projects = []
        out.append({
            "runner_id": str(row["runner_id"]), "driver": str(row["driver"] or ""),
            "executor": str(row["executor"] or ""), "hand_ref": str(row["hand_ref"] or ""),
            "projects": projects if isinstance(projects, list) else [],
            "capacity": int(row["capacity"] or 0), "active": int(row["active"] or 0),
            "health": str(row["health"] or "unknown"),
            "renew_errors": int(row["renew_errors"] or 0),
            "last_error": str(row["last_error"] or ""),
            "last_seen": str(row["updated_at"] or ""),
            "online": float(row["last_seen"] or 0) >= cutoff,
        })
    return out


def kick(owner, project):
    project = str(project or "").strip()
    if not owner or not project:
        return {"ok": False, "error": "owner-and-project-required"}
    stamp = _now_iso()
    owner_key = oc_store.owner_ref(owner)
    with oc_store.connect_closing(principal=owner) as conn:
        with oc_store.txn(conn):
            conn.execute(
                "INSERT INTO runner_kick(owner_ref,project,seq,updated_at) VALUES(?,?,1,?)"
                " ON CONFLICT(owner_ref,project) DO UPDATE SET seq=runner_kick.seq+1,"
                "updated_at=excluded.updated_at", (owner_key, project, stamp))
            row = conn.execute(
                "SELECT seq FROM runner_kick WHERE owner_ref=? AND project=?",
                (owner_key, project)).fetchone()
    return {"ok": True, "project": project, "seq": int(row["seq"]), "at": stamp}


__all__ = ["ONLINE_SECONDS", "heartbeat", "list_nodes", "kick"]
