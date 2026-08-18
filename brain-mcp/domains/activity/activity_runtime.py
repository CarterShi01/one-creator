"""Runtime side of the Activity domain: stores, ports, and the placement view.

The declaration layer states what an observation is and how it is projected; this
module supplies the four things it deliberately refuses to know — a server clock,
Infra's declared seats, the work plane's current executions, and Team's role
placements. Each arrives as an injected port, so the declaration layer never
grows a second implementation of any of them.

It also owns the one adapter the work plane needs. Placement used to carry its
own copy of "is this node usable" (fresh enough, healthy, has room); that rule
belongs to whoever owns presence, and a second copy is how the two answers drift.
Work keeps the part that is genuinely its own: role tiers, board policy, and
whether the calling Runner is the one that should take the card.

**Two of the four ports are injected, not imported.** Current executions belong
to the work plane and role placements to Team, and a domain module that imports
another domain closes the dependency graph into a cycle — the same rule every
other domain here follows, checked by `tests/selftest_architecture.py`. So the
composition root passes them in, and this module states their shape and nothing
else. Infra is different and read directly: it is a repository-level citizen
rather than a sibling domain module, and its seats are a static declaration.
"""

import contextlib
import os

import _repo
import activity_rows
import principal_ctx


_STORES = {}

# Ports supplied by the composition root. Absent means the fact is unavailable,
# never "assume none": a panorama that quietly reports every seat as idle because
# the work plane was not wired is worse than one that reports nothing.
_PORTS = {"work": None, "roles": None}


def stores():
    """The two row repositories, created once per process.

    Per process rather than per call: they hold no principal, resolving the owner
    per query instead, so one instance is safe for every request the server
    handles.
    """
    if not _STORES:
        _STORES["agent_node"] = activity_rows.ActivityRows("agent_node")
        _STORES["machine_activity"] = activity_rows.ActivityRows("machine_activity")
    return _STORES


def _manager():
    return _repo.activity_manager()()


def _api():
    return _repo.activity_api()


# ── Ports ───────────────────────────────────────────────────────────────────
def clock():
    return _api().iso()


def seats():
    """Declared execution seats, from Infra.

    Read through Infra's public boundary rather than its YAML: the closed set of
    seats is Infra's to state, and a second reader would drift the moment a field
    is renamed. Failure returns an empty list — a panorama without declarations
    still shows live presence, while a raised exception would take the whole view
    down over a static file.
    """
    try:
        infra = _repo.infra_api()
        return [{"hand_ref": "hand://%s" % row.get("name"),
                 "machine_ref": row.get("machine_ref"),
                 "engine": row.get("engine"),
                 "title": row.get("title"),
                 "status": row.get("status")}
                for row in infra.hands()
                if str(row.get("status") or "active") == "active"]
    except Exception:                       # noqa: BLE001 -- declarations are optional here
        return []


def work(owner=None):
    """What each seat is executing right now, as reported by the work plane.

    The injected source reads active executions rather than leases: a lease
    answers "who may write this card", which is a fencing question, while this
    view answers "what is this seat busy with". Reading the fencing record here
    would put a second interpretation on it, and the two would disagree the
    moment a lease outlives its execution.
    """
    source = _PORTS.get("work")
    if source is None:
        return []
    owner = owner or _principal()
    try:
        rows = source(owner)
    except Exception:                       # noqa: BLE001 -- an empty work plane is not an error
        return []
    out = []
    for row in rows:
        board = str(row.get("board") or "")
        out.append({
            "node_id": str(row.get("runner_id") or ""),
            "card_ref": "card://%s/%s" % (board, row.get("card_id")) if board else None,
            "project": board.split("/", 1)[0] if board else None,
            "state": row.get("state"),
            "role": row.get("role"),
        })
    return out


def roles(role):
    """How a role is meant to be placed, as declared by Team."""
    source = _PORTS.get("roles")
    if source is None:
        return []
    try:
        return list(source(role) or [])
    except Exception:                       # noqa: BLE001 -- an unknown role must deny, not guess
        return []


def _principal():
    return (principal_ctx.current_or(None)
            or os.environ.get("OC_MCP_PRINCIPAL") or "founder")


@contextlib.contextmanager
def as_principal(owner):
    """Run a block as one principal, when the caller names it explicitly.

    The row stores resolve the owner themselves, from the request context. A
    caller that passes an owner is therefore not merely labelling the write — it
    is choosing whose rows are touched, and that choice has to reach the store.
    Setting it here rather than threading an owner argument through the domain
    keeps a single answer to "whose data is this" for every table in the process.
    """
    wanted = principal_ctx.normalize(owner) if owner else None
    if not wanted or wanted == principal_ctx.current_or(None):
        yield
        return
    token = principal_ctx.set_current(wanted)
    try:
        yield
    finally:
        principal_ctx.reset(token)


def configure(manager_module=None, *, work_source=None, role_placements=None):
    """Bind stores and ports. Called once from the composition root.

    `work_source` and `role_placements` come from the caller because they belong
    to other domains; passing them here is what keeps this module from importing
    a sibling. Calling `configure()` again with neither leaves whatever was
    already bound, so the API layer can safely ensure ports exist without
    unbinding what wiring set up.
    """
    if work_source is not None:
        _PORTS["work"] = work_source
    if role_placements is not None:
        _PORTS["roles"] = role_placements
    _repo.activity_api()               # puts the repo root on sys.path
    if manager_module is None:
        from activity import manager as manager_module
    manager_module.configure_ports(
        node_store=stores()["agent_node"],
        machine_store=stores()["machine_activity"],
        clock=clock, seats=seats, work=work, roles=roles)
    return manager_module


# ── Presence, for the work plane ────────────────────────────────────────────
def presence(owner=None, *, kind=None):
    """Every known seat, projected by the domain that owns presence."""
    api = _api()
    from activity.model import AgentNode
    with as_principal(owner):
        rows = [dict(row) for row in AgentNode.rows()]
    return api.presence(rows, kind=kind)


def schedulable_nodes(owner=None):
    """Seats a placement pre-filter may consider, per the presence owner's rule.

    Exceptions propagate: placement distinguishes "no usable seat" from "presence
    unavailable", and the second must never be reported as the first — one means
    wait, the other means the system cannot see, and only the second should stop
    every dispatch.
    """
    api = _api()
    from activity.model import AgentNode
    with as_principal(owner):
        rows = [dict(row) for row in AgentNode.rows()]
    return api.schedulable(rows)


# ── Compatibility shims for the pre-Activity presence surface ───────────────
#
# `work_runner_heartbeat` / `work_runner_nodes` remain registered for one release:
# Runners already installed on other machines call them by name and are not
# upgraded in lockstep with Brain. They forward here and add nothing of their own.
def heartbeat(*, owner, runner_id, driver="", executor="", hand_ref="", projects=None,
              capacity=0, active=0, health="ok", renew_errors=0, last_error=""):
    manager = _manager()
    try:
        with as_principal(owner):
            manager.invoke("activity_beat", str(runner_id or ""), kind="runner",
                           driver=driver, executor=executor,
                           hand_ref=hand_ref or None, projects=list(projects or []),
                           capacity=int(capacity or 0), active=int(active or 0),
                           health=health, renew_errors=int(renew_errors or 0),
                           last_error=str(last_error or "")[:500])
    except Exception as error:      # noqa: BLE001 -- a rejected beat must not stop a Runner
        return {"ok": False, "error": "%s: %s" % (type(error).__name__, str(error)[:180])}
    return {"ok": True, "runner_id": runner_id, "at": clock()}


def list_nodes(owner=None, *, limit=100):
    """The legacy node shape: `runner_id` and a boolean `online`.

    The boolean is what this surface promised, so it keeps it, but only Runner
    rows are returned — an interactive seat never existed in this vocabulary, and
    surfacing one here would let an old consumer count a person's session as
    spare capacity.
    """
    rows = presence(owner, kind="runner")[: max(1, min(500, int(limit or 100)))]
    return [{"runner_id": row["node_id"], "driver": row["driver"],
             "executor": row["executor"], "hand_ref": row["hand_ref"] or "",
             "projects": row["projects"], "capacity": row["capacity"],
             "active": row["active"], "health": row["health"],
             "renew_errors": row["renew_errors"], "last_error": row["last_error"],
             "last_seen": row["last_seen"], "online": row["known"]}
            for row in rows]


__all__ = ["as_principal", "configure", "clock", "heartbeat", "list_nodes",
           "presence", "roles", "schedulable_nodes", "seats", "stores", "work"]
