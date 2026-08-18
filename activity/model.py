"""Observed agent activity: the two objects this domain owns.

Infra declares the *expected* seats; this module declares what those seats were
*observed* doing.  Two objects, split by who is entitled to write them:

  AgentNode        one execution seat's presence, rewritten by that seat itself
  MachineActivity  one machine's session inventory plus the dismissals a person
                   made about it

Neither carries a `revision`.  That is deliberate: presence is disposable
telemetry with a TTL, and last writer wins by design.  A compare-and-swap
contract would make two concurrent beats a conflict, when the correct outcome is
simply "the newer beat".  Durable declarations (project, goal, workitem) keep
their CAS; this domain must not borrow it just because the base class offers it.

Truth does not live in this repo: the store is injected, and this module can
read nothing until brain-mcp binds an implementation.  The declaration layer
must not know SQLite exists.

Dependencies: stdlib + PyYAML.  Never import brain-mcp.
"""
from domain import Citizen, InjectedStore, field, invariant, item, server_managed

# ── Ref and key shapes ──────────────────────────────────────────────────────
SLUG = r"^[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$"
MACHINE_REF = r"^machine://[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$"
HAND_REF = r"^hand://[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$"
# A node id is `<host>:<hand>` for an unattended Runner (`runner/oc_runner/cli.py`
# builds it that way) and `<host>:<engine>:<session>` for an interactive seat.
# It cannot be a slug, so the key field declares its own pattern, the way
# WorkItem's `workitem://` ref does.
NODE_ID = r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,126}[A-Za-z0-9]$"

KINDS = ("runner", "interactive")
HEALTHS = ("ok", "degraded", "blocked", "unknown")
ENGINES = ("claude-code", "codex", "hermes", "unknown")

NODE_STORE = InjectedStore("agent_node", key="node_id")
MACHINE_STORE = InjectedStore("machine_activity", key="machine")

# One machine reports at most this many live sessions per scan.  The probe
# already prunes by retention; this is the structural ceiling that keeps one
# machine's document from growing without bound.
MAX_PROJECTS = 100
MAX_SIGHTINGS = 500
MAX_DISMISSALS = 500


class AgentNode(Citizen, store=NODE_STORE, key="node_id",
                key_field=field(nonempty=True, pattern=NODE_ID)):
    """One execution seat's self-reported presence.

    A row is a projection, never task truth: Card state stays in Backlog and
    write authority stays in `work_lease`.  A missing or stale row means
    *unknown*, which is not the same as "this seat is doing nothing" — the
    difference matters because only one of the two is safe to act on.
    """

    # Declaration order is persistence order.
    kind: str = field("runner", choices=KINDS)
    driver: str = field("", maxlen=80)
    executor: str = field("", maxlen=80)
    hand_ref: str | None = field(None, pattern=HAND_REF)
    machine_ref: str | None = field(None, pattern=MACHINE_REF)
    # Two different meanings that must never be merged:
    #   `projects` is an unattended Runner's *allow list* — which projects it may
    #             race for.  Placement reads it (`runner_routing._project_allowed`).
    #   `project`  is an interactive seat's *current* project, resolved from the
    #             `.oc/project` anchor in its working directory.
    # Reading the first as "what it is doing" is the single easiest mistake to
    # make with this data, so they are separate fields with separate names.
    projects: list = field(factory=list, maxitems=MAX_PROJECTS, uniqueitems=True,
                           item=item(pattern=SLUG, annotation=str))
    project: str | None = field(None, pattern=SLUG)
    capacity: int = field(0, minimum=0, maximum=64)
    active: int = field(0, minimum=0, maximum=64)
    health: str = field("unknown", choices=HEALTHS)
    renew_errors: int = field(0, minimum=0)
    last_error: str = field("", maxlen=500)
    # Written by the receiving side, never by the reporting machine: a seat's own
    # clock cannot be trusted to order rows across machines.
    last_seen: str = server_managed()
    updated_at: str = server_managed()

    @invariant
    def interactive_seats_hold_no_capacity(self):
        """An interactive seat must never look schedulable.

        A person is using this seat.  Placement already refuses a node whose
        capacity does not exceed its active count, so `capacity == 0` makes an
        interactive row structurally unable to win a card.  Stating it as an
        invariant means a future field edit cannot quietly grant capacity to a
        seat a human is sitting at.
        """
        assert not (self.kind == "interactive" and int(self.capacity or 0) > 0), (
            "interactive seat must report capacity 0")

    @invariant
    def runner_seats_do_not_claim_a_current_project(self):
        """`project` belongs to interactive seats only.

        A Runner works several projects and its current one changes per card;
        answering "which project is it on" from presence would contradict
        `work_lease`, which is the authority.
        """
        assert not (self.kind == "runner" and self.project), (
            "runner presence must not carry a current project; leases answer that")


class MachineActivity(Citizen, store=MACHINE_STORE, key="machine"):
    """One machine's observed session inventory, plus the dismissals about it.

    Two array fields with deliberately different write semantics:

      `sightings`   replaced wholesale by that machine on every scan.  The
                    machine is the only authority for what its own disk holds, so
                    a full replacement is both idempotent and self-healing: a
                    deleted session file simply stops being reported.  Appending
                    instead would freeze each session at its first observation
                    and leave deleted ones in the record forever.

      `dismissals`  append-only, written by a person, deduped by `repo_root`.
                    "I looked at this directory and it is not a project" is an
                    immutable decision, and without recording it every periodic
                    scan re-asks the same question.
    """

    machine_ref: str = field("", pattern=MACHINE_REF)
    sightings: list = field(factory=list, maxitems=MAX_SIGHTINGS, item=item(
        annotation=dict,
        shape={
            "session_id": field(minlen=1, maxlen=128, annotation=str),
            "engine": field(choices=ENGINES, annotation=str),
            "cwd": field(minlen=1, maxlen=1024, annotation=str),
            "repo_root": field(minlen=1, maxlen=1024, annotation=str),
            "git_branch": field(maxlen=200, annotation=str | None),
            # The `.oc/project` anchor, or absent when this directory has not
            # opted in.  Empty means "not an OC project", never "unknown".
            "project": field(pattern=SLUG, annotation=str | None),
            "first_at": field(minlen=1, maxlen=64, annotation=str),
            "last_at": field(minlen=1, maxlen=64, annotation=str),
            "turns": field(minimum=0, annotation=int),
            "size_bytes": field(minimum=0, annotation=int),
            # The one body-derived field in this domain, and only for a
            # directory that is not yet an OC project — without a hint, a person
            # deciding on a candidate has nothing but a path.  Never compiled
            # into context, never deposited into memory; the invariant below
            # keeps it off anchored sessions entirely.
            "head_line": field(maxlen=200, annotation=str | None),
        },
        required=("session_id", "engine", "cwd", "repo_root", "first_at", "last_at")))
    dismissals: list = field(factory=list, maxitems=MAX_DISMISSALS, item=item(
        annotation=dict,
        shape={
            "repo_root": field(minlen=1, maxlen=1024, annotation=str),
            "reason": field(maxlen=400, annotation=str | None),
            "at": field(minlen=1, maxlen=64, annotation=str),
        },
        required=("repo_root", "at")))
    scanned_at: str = server_managed()
    updated_at: str = server_managed()

    @invariant
    def anchored_sessions_carry_no_body(self):
        """An already-onboarded project never contributes session text.

        The exception that lets `head_line` exist at all is "a candidate is
        undecidable without one line of context".  That argument does not extend
        to a project already in OC, so the field must be empty there.
        """
        offenders = [row.get("session_id") for row in (self.sightings or [])
                     if row.get("project") and row.get("head_line")]
        assert not offenders, (
            "anchored sessions must not carry head_line: %s" % offenders[:3])

    @invariant
    def sightings_are_unique_per_session(self):
        """A wholesale replacement that repeats a session id is a probe bug.

        Left unchecked it double-counts one session's activity in every
        candidate ranking, which is exactly the signal this domain exists to
        produce.
        """
        ids = [row.get("session_id") for row in (self.sightings or [])]
        assert len(ids) == len(set(ids)), "duplicate session_id in one machine's scan"


__all__ = ["AgentNode", "MachineActivity", "NODE_STORE", "MACHINE_STORE",
           "KINDS", "HEALTHS", "ENGINES", "MAX_PROJECTS", "MAX_SIGHTINGS",
           "MAX_DISMISSALS",
           "SLUG", "MACHINE_REF", "HAND_REF", "NODE_ID"]
