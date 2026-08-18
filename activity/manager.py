"""Operation interface for the Activity domain, and the `activity-manager` profile.

    @write   activity_beat      one seat reports that it exists and what it can take
    @write   activity_scan      one machine reports its whole session inventory
    @append  activity_dismiss   a person records "this directory is not a project"
    @compile activity_query     the single read surface: presence, panorama, candidates

Three writes and one read, and the split between them is *who is entitled to say
it*. A machine is the only authority on what its own disk holds, so `scan`
replaces that machine's inventory wholesale. A person is the only authority on
whether an unclaimed directory deserves to become a project, so `dismiss` appends
to a ledger no machine may touch. Nothing here creates a Project, Goal or
WorkItem: this domain observes and proposes, and every business object still
comes into being through its own citizen's confirmed write.

One `@compile` rather than several `@read`s, for the reason `infra/manager.py`
states: the value is in the joins, the type set is still growing, and resident
cost is counted per entry point, not per capability.

Ports are runtime actions — a clock, another domain's live data. The declaration
layer never carries a second implementation of them, and never falls back to a
default: an unconfigured port fails loudly rather than answering with a guess.

Dependency surface: stdlib + PyYAML. Never import brain-mcp.
"""
from domain import (DomainDefinition, Manager, ValidatorSpec, append, compile,
                    write)

from . import api
from .model import MAX_PROJECTS, MAX_SIGHTINGS, AgentNode, MachineActivity


class AuthenticatedPrincipal:
    """`approval=AuthenticatedPrincipal`: any authenticated identity may write.

    Correct for all three writes here, and the reason is the same each time: none
    of them changes what the system believes should be done. A beat says "I
    exist", a scan says "this is what my disk holds", a dismissal removes a
    suggestion. Requiring a person to confirm a beat would mean a Runner cannot
    report itself, which does not make the system safer — it makes presence
    permanently unknown, and unknown presence is what stops cards from being
    dispatched at all.

    The closed set lives in `brain-mcp/kernel/mutation_contract.py`;
    the declaration layer only names the policy.
    """

    name = "authenticated-principal"


_VALIDATORS = (ValidatorSpec("activity", ("activity/activity-ops/validate.py",)),)
_NODE_WRITES = ("storage://oc.object-db#agent_node",)
_MACHINE_WRITES = ("storage://oc.object-db#machine_activity",)

# Every port is a runtime action: a server clock, or another domain's live data.
# `seats` and `work` are deliberately not direct imports of Infra and WorkItem —
# the dependency direction is brain-mcp → domain → citizen, and a citizen
# reaching sideways into another citizen's data would close that into a cycle.
_PORTS = {
    "clock": None,          # () -> ISO8601 server clock
    "seats": None,          # () -> [{hand_ref, machine_ref, engine, title}]  (Infra)
    "work": None,           # () -> [{node_id, card_ref, project, workitem_ref, role}]
    "roles": None,          # (role) -> [placement, ...]                      (Team)
}


class ActivityRuntimeError(RuntimeError):
    """A required runtime port is absent, or violated its contract."""


def configure_ports(*, node_store=None, machine_store=None, **ports):
    """Bind runtime ports and stores. Unknown names fail immediately.

    An unknown name silently ignored means the gate it was meant to install is
    quietly absent in production, which is the failure mode this rejection
    exists to prevent.
    """
    unknown = sorted(set(ports) - set(_PORTS))
    if unknown:
        raise KeyError("unknown activity ports: %s (available: %s)"
                       % (unknown, sorted(_PORTS)))
    _PORTS.update(ports)
    if node_store is not None:
        AgentNode.__store__.bind(node_store)
    if machine_store is not None:
        MachineActivity.__store__.bind(machine_store)


def _port(name):
    value = _PORTS.get(name)
    if value is None:
        raise ActivityRuntimeError(
            "activity %s port is not configured — it is a runtime action, and the "
            "declaration layer carries no second implementation" % name)
    return value


def _now():
    value = str(_port("clock")())
    if not value:
        raise ActivityRuntimeError("activity clock returned an empty timestamp")
    return value


def _machine_rows():
    """Raw machine rows. `rows()` rather than `all()`: this domain reads its own
    documents, and dereferencing buys nothing while costing a pass over every
    sighting."""
    return [dict(row) for row in MachineActivity.rows()]


class ActivityManager(
        Manager, owns=[AgentNode, MachineActivity],
        definition=DomainDefinition.declare(
            "activity", title="Activity",
            summary="执行席位的在场观测与机器上的 agent 会话痕迹 —— Infra 声明期望，本域记录实测。",
            truth_kind="sqlite-store",
            truth_paths=("storage://oc.object-db#agent_node",
                         "storage://oc.object-db#machine_activity",
                         "activity/core/scan.yaml"),
            operator_id="activity-manager")):
    """OC's observed-activity domain: which seats are alive, what they are doing,
    and which directories on the founder's machines are doing real work without
    being OC projects yet.

    Delivers: a presence projection, one panorama row per declared seat, and the
    candidate difference. Does not own Card state, leases, project declarations
    or infrastructure expectations — it points at all four and stores none of
    them.
    """

    # ── 写:在场 ──────────────────────────────────────────────────────────
    @write(target=AgentNode,
           fields=("kind", "driver", "executor", "hand_ref", "machine_ref",
                   "projects", "project", "capacity", "active", "health",
                   "renew_errors", "last_error"),
           approval=AuthenticatedPrincipal, revalidate=_VALIDATORS,
           writes=_NODE_WRITES)
    def activity_beat(self, node_id, kind=None, driver=None, executor=None,
                      hand_ref=None, machine_ref=None, projects=None, project=None,
                      capacity=None, active=None, health=None, renew_errors=None,
                      last_error=None):
        """Report one execution seat's presence. Idempotent; the newest beat wins.

        No compare-and-swap, on purpose. Two beats from the same seat are not a
        conflict to resolve — the later one is simply the truth, and demanding a
        revision would make a probe read before every write for data that expires
        in ninety seconds anyway.

        `last_seen` is stamped from the *server* clock, never from the reporting
        machine: seats sit on different hosts, and ordering rows by a clock the
        reporter controls is how a machine with a skewed clock makes itself look
        permanently fresh.
        """
        now = _now()
        # Normalize rather than reject. `projects` is a set in meaning, and a
        # Runner that repeats a name or lists more than the ceiling is reporting
        # the same fact clumsily, not lying. Refusing the beat would trade a
        # cosmetic input flaw for "this seat is unknown", which stops dispatch —
        # the model still stores a unique, bounded list either way.
        if projects is not None:
            projects = sorted({str(value).strip() for value in projects
                               if str(value).strip()})[:MAX_PROJECTS]
        changes = {
            "kind": kind, "driver": driver, "executor": executor,
            "hand_ref": hand_ref, "machine_ref": machine_ref,
            "projects": projects, "project": project, "capacity": capacity,
            "active": active, "health": health, "renew_errors": renew_errors,
            "last_error": last_error,
        }
        given = {key: value for key, value in changes.items() if value is not None}
        return AgentNode.upsert(node_id, given,
                                server={"last_seen": now, "updated_at": now})

    # ── 写:会话痕迹 ──────────────────────────────────────────────────────
    @write(target=MachineActivity, fields=("machine_ref", "sightings"),
           approval=AuthenticatedPrincipal, revalidate=_VALIDATORS,
           writes=_MACHINE_WRITES)
    def activity_scan(self, machine, machine_ref=None, sightings=None):
        """Replace one machine's session inventory with what it just observed.

        Wholesale replacement, not an append: the machine is the only authority
        for its own disk, so a full report is idempotent and self-healing — a
        deleted session file simply stops appearing. Appending would freeze every
        session at its first observation and keep deleted ones forever, which
        turns "recent activity" into "activity that ever happened".

        Rows past the retention window are dropped here rather than at the probe
        alone, so a probe that has not been updated cannot keep old rows alive.
        One session reported as several files is merged into one row first: that
        is how the format actually behaves, not a defect to reject.
        """
        now = _now()
        moment = api.parse(now) or api.now_utc()
        policy = api.policy()
        # Two server-side filters on ingest, both because the policy behind them
        # is tuned here and must have exactly one definition:
        #   · retention — a probe that has not been updated cannot keep old rows
        #     alive by simply continuing to report them
        #   · ignored paths — OC's own scratch and per-card execution copies were
        #     90% of everything one real machine observed; storing them would
        #     crowd real directories out of a bounded document
        rows = [row for row in api.prune(api.merge_sightings(sightings), now=moment,
                                         policy_document=policy)
                if not api.ignored(row.get("repo_root"), policy)][:MAX_SIGHTINGS]
        given = {"sightings": rows}
        if machine_ref is not None:
            given["machine_ref"] = machine_ref
        return MachineActivity.upsert(machine, given,
                                      server={"scanned_at": now, "updated_at": now})

    # ── 写:人的决定 ──────────────────────────────────────────────────────
    @append(target=MachineActivity, into="dismissals", identity=("repo_root",),
            entries="entries", approval=AuthenticatedPrincipal,
            revalidate=_VALIDATORS, writes=_MACHINE_WRITES)
    def activity_dismiss(self, machine, entries):
        """Record that a directory is not going to become a project.

        Append-only and deduped by `repo_root`, because this is a decision, not a
        state: re-dismissing is a no-op, and a dismissal is never overwritten by
        the next scan. Without this ledger every periodic scan would re-ask a
        question the founder already answered, and a queue that repeats itself is
        a queue people stop reading.
        """
        return MachineActivity.append(machine, list(entries or []),
                                      server_fields={"at": _now()},
                                      bump={"updated_at": _now()})

    # ── 读 ───────────────────────────────────────────────────────────────
    @compile()
    def activity_query(self, view=None, kind=None, machine=None):
        """Query observed activity. Activity's only read tool.

        Four views, dispatched by `view`:

          1. omitted → an overview: how many seats are known, unknown and busy,
             how many candidate directories are waiting, when each machine last
             reported
          2. `"panorama"` → one row per *declared* seat: where it is, whether it
             is known to be alive, and what it is doing right now. A declared seat
             with no presence appears as unknown — that is the row worth seeing,
             and a list built only from what reported would hide exactly it
          3. `"candidates"` → directories with real agent activity that are not
             OC projects yet, ranked by effort already spent
          4. `"projects"` → recent real activity per existing project

        `kind` narrows presence to `runner` or `interactive`; `machine` narrows
        candidates to one machine.

        Nothing here is authoritative about work: Card state lives in Backlog and
        leases in the work plane. A stale row reads as `unknown`, never as
        "offline" — the two justify different actions, and only one of them is
        ever true here.
        """
        policy = api.policy()
        nodes = [row.to_dict() if hasattr(row, "to_dict") else dict(row)
                 for row in AgentNode.rows()]
        machines = _machine_rows()
        if machine:
            machines = [row for row in machines if str(row.get("machine")) == machine]

        if view == "panorama":
            work = list(_port("work")())
            # Resolve placements here rather than passing the port down: `api` is
            # pure and takes facts, not callables, so it cannot reach for a role
            # it was not given. Only roles actually on the board are resolved.
            resolver = _PORTS.get("roles")
            roles = {}
            if resolver is not None:
                for item in work:
                    role = item.get("role")
                    if role and role not in roles:
                        roles[role] = list(resolver(role) or [])
            return api.panorama(nodes, machines, seats=list(_port("seats")()),
                                work=work, roles=roles, policy_document=policy)
        if view == "candidates":
            return {"candidates": api.candidates(machines, policy_document=policy)}
        if view == "projects":
            return {"projects": api.project_activity(machines, policy_document=policy)}
        if view == "presence":
            return {"presence": api.presence(nodes, policy_document=policy, kind=kind)}

        seats = api.presence(nodes, policy_document=policy, kind=kind)
        pending = api.candidates(machines, policy_document=policy)
        return {
            "seats": {
                "total": len(seats),
                "known": sum(1 for row in seats if row["known"]),
                "unknown": sum(1 for row in seats if not row["known"]),
                "busy": sum(1 for row in seats if row["active"] > 0),
                "by_kind": {value: sum(1 for row in seats if row["kind"] == value)
                            for value in sorted({row["kind"] for row in seats})},
            },
            "candidates": len(pending),
            "machines": [{"machine": row.get("machine"),
                          "machine_ref": row.get("machine_ref"),
                          "sightings": len(row.get("sightings") or []),
                          "dismissals": len(row.get("dismissals") or []),
                          "scanned_at": row.get("scanned_at")}
                         for row in machines],
            "how_to": {
                "看全景": "activity_query(view='panorama')",
                "看存量入口": "activity_query(view='candidates')",
            },
        }


__all__ = ["ActivityManager", "ActivityRuntimeError", "AuthenticatedPrincipal",
           "configure_ports"]
