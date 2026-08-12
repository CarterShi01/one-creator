"""WorkItem operations: the typed contract for this domain's mutations.

Unlike goal and project, this domain has a real runtime. Their write paths are
pure declaration-layer actions — read, merge, persist, validate — so the whole
implementation fits in a manager. WorkItem's does not:

    workitem_accept   asks Backlog whether the root Card is done, reads the
                      Artifact Index, runs the orphan gate, writes a receipt,
                      and computes a harvest summary
    workitem_cancel   makes Backlog void an entire subgraph
    workitem_create   creates a Context unit and binds a root Card

Those are runtime actions, not domain rules: they need the network, SQLite, and
the filesystem, none of which the declaration layer (stdlib + PyYAML) can reach.
So this module splits along that line:

    domain rules (state machine, field merge, invariants, idempotency, CAS)
        live here and run on the base
    runtime actions (kanban, receipts, artifacts, harvest)
        are ports, injected by brain-mcp

Ports never get a default implementation. An uninjected port fails loudly rather
than degrading silently.

`workitem_abandon` is deliberately absent. It voids descendant Cards and
collapses the root Card to done, while the WorkItem itself stays active and
acceptable — that is a write to the Card graph, not to the WorkItem declaration.
It appears in the tool surface only because it is exposed through this domain,
and forcing a write kind onto it would make the manifest lie. It stays in
brain-mcp.

Dependencies: stdlib. Never import brain-mcp.
"""
import uuid

from domain import (ConflictError, HumanConfirmation, InvariantError, Manager,
                    ValidatorSpec, amend, append, cas, read, transition, write)
from workitem.model import LEDGER_IDENTITY, WorkItem, board_ref_for_context, workitem_ref

# Post-write validation, matching the manifest's validate_after exactly.
_VALIDATORS = (ValidatorSpec("workitem", ("workitem/workitem-ops/validate_workitems.py",)),)

# The declaration records a stable Store identity only, never the current
# provider home or a physical filename.
_WRITES = ("storage://work.runtime-db#workitem",)


class WriterHasWorkItemScope:
    """Ledger approval policy: any writer scoped to this WorkItem, with no per-entry
    human confirmation.

    The split from HumanConfirmation is hard. Ledger entries are recorded
    automatically by an agent after a card finishes; asking a person to confirm
    each one turns it into manual work and breaks that path outright. The two
    things that do need a person are "this is done" (accept) and "this is not
    happening" (cancel).

    The closed set lives in brain-mcp's mutation contract, because policy is a
    runtime concern; the declaration layer only names it.
    """

    name = "writer-has-workitem-scope"

# ── Ports ───────────────────────────────────────────────────────────────────
#
# Each is a runtime action needing the network, SQLite, or the filesystem. The
# declaration layer cannot implement them and deliberately provides no default:
# an uninjected port fails loudly.
_PORTS = {
    "clock": None,              # () -> ISO8601 server clock
    "authorities": None,        # () -> closed sets of valid refs
    "context_unit": None,       # (manifest, created_by_ref) -> None; create the Context unit
    "bind_root": None,          # (ref) -> manifest; create and bind the root Card
    "card_done": None,          # (manifest) -> bool; is the root Card done
    "cancel_subgraph": None,    # (manifest) -> {...}; void the whole subgraph
    "artifact_index": None,     # (ref, artifact_index_ref) -> validated index
    "orphan_gate": None,        # () -> [problems]; run before a subject terminates
    "receipt": None,            # (manifest, outcome, actor, evidence_refs) -> receipt
    "harvest": None,            # (manifest) -> harvest summary
    "board_view": None,         # (project) -> my board view, projected from Backlog and leases
    # Archive this work's Context unit on close. The declaration layer knows the
    # work ended and should retire, never where the unit lives — that is runtime
    # layout, so it belongs to a port.
    "retire_context": None,     # (manifest) -> {ok, path?} | {ok: False, error}
}


def _retire_context(saved):
    """Archive this work's Context unit on close. Failure never rolls the close back,
    but must stay visible.

    Same criterion as accept's two halves below: the work really did close, and
    archiving is hygiene, so bouncing a successful close would punish the wrong
    thing. Swallowing it silently is equally wrong — an unarchived board stays in
    every hot path. So it degrades to a warning that is returned to the caller.
    """
    port = _PORTS.get("retire_context")
    if port is None:
        return {"ok": False, "error": "retire_context 端口未注入"}
    try:
        return port(saved)
    except Exception as error:                                  # noqa: BLE001
        return {"ok": False, "error": "%s: %s" % (type(error).__name__, str(error)[:180])}


def configure_ports(**kw):
    """brain-mcp injects the runtime actions at registration.

    An unknown port name is rejected immediately: a typo silently ignored means
    that gate quietly stops working in production."""
    unknown = sorted(set(kw) - set(_PORTS))
    if unknown:
        raise KeyError("未知端口:%s(可用:%s)" % (unknown, sorted(_PORTS)))
    _PORTS.update(kw)


def _port(name):
    port = _PORTS.get(name)
    if port is None:
        raise RuntimeError(
            "%s 端口未注入 —— 它是运行期动作,声明层不自带第二份实现(ADR 0103)。"
            "brain-mcp 应在 wiring 里 configure_ports(%s=…)" % (name, name))
    return port


def _now():
    return _port("clock")()


def _foreign_key_errors(row):
    """Cross-domain foreign-key closed sets. Deliberately not in model.py, which
    would have to read another domain's live data — the dependency direction is
    brain-mcp to domain to citizen, and reversing it creates a cycle.

    Same shape as Project.area: fields own the shape, the write path owns
    existence.
    """
    known = _port("authorities")()
    errors = []
    project_refs = known.get("project_refs")
    if project_refs is not None and row.get("project_ref") not in set(project_refs):
        errors.append("unknown project_ref: %s" % row.get("project_ref"))
    goal_refs = known.get("goal_refs")
    for ref in row.get("goal_refs") or []:
        if goal_refs is not None and ref not in set(goal_refs):
            errors.append("unknown goal_ref: %s" % ref)
    policy = row.get("execution_policy") or {}
    role_refs = known.get("role_refs")
    if role_refs is not None:
        coordinator = policy.get("coordinator_role_ref")
        wanted = (set(policy.get("required_role_refs") or [])
                  | set(policy.get("allowed_role_refs") or [])
                  | ({coordinator} if coordinator else set()))
        errors.extend("unknown role_ref: %s" % ref
                      for ref in sorted(wanted - set(role_refs)))
    hand_refs = known.get("hand_refs")
    if hand_refs is not None:
        wanted = (set(policy.get("preferred_hand_refs") or [])
                  | set(policy.get("allowed_hand_refs") or []))
        errors.extend("unknown hand_ref: %s" % ref
                      for ref in sorted(wanted - set(hand_refs)))
    workflow_refs = known.get("workflow_refs")
    workflow = policy.get("workflow_ref")
    if workflow and workflow_refs is not None and workflow not in set(workflow_refs):
        errors.append("unknown workflow_ref: %s" % workflow)
    return errors


def _derive_id(created_by_ref, request_id):
    """`wi_<hex>`. With a `request_id` the id is derived deterministically, so a
    replay computes the same id, collides with the existing record, and lets
    `mode="create"` take its idempotent branch.
    """
    if request_id is None:
        return "wi_%s" % uuid.uuid4().hex
    try:
        request = uuid.UUID(str(request_id))
    except (ValueError, TypeError, AttributeError) as error:
        raise InvariantError("request_id must be a UUID") from error
    return "wi_%s" % uuid.uuid5(uuid.NAMESPACE_URL,
                                "%s\0%s" % (created_by_ref, request)).hex


def _title_slug(value):
    import re
    slug = re.sub(r"[^a-z0-9]+", "-", str(value or "").lower()).strip("-")
    return slug[:48].strip("-") or "workitem"


class WorkItemManager(Manager, owns=[WorkItem], profile="workitem-manager",
                      domain="workitem",
                      manifest={
                          "title": "WorkItem",
                          "summary": "业务工作项、验收、关注点台账与执行图绑定的运行态资源域。",
                          "truth_kind": "sqlite-store",
                          "truth_paths": list(_WRITES),
                          # Both schema.json files are still truth. Omitting
                          # one here would make the manifest lie; delete these
                          # lines only when the files themselves go.
                          "truth_extra_paths": ["workitem/core/workitem.schema.json",
                                                "workitem/core/artifact-index.schema.json",
                                                "workitem/core/labels.yaml"],
                          "public_read_boundary": "workitem/model.py",
                          "providers": ["brain-mcp/app/board_resources.py"],
                          "api_bindings": ["brain-mcp/app/board_resources_api.py"],
                          "mutation_api_binding": "brain-mcp/domains/work/workitem_api.py",
                          # Governance facts the class cannot express
                          "hand": "hermes",
                          "skills": ["workitem-governance"],
                          # Three gates guarding this domain, declared so they
                          # actually run rather than waiting to be remembered:
                          #   selftest_model     the class is a superset of the schema
                          #   selftest_manager   semantics of the five write kinds
                          #   selftest_citizen_path  direct-write paths stay at zero
                          # `ops.validate` merges with what `revalidate=` derives;
                          # it does not replace it.
                          "ops": {"validate": [
                              "python3 workitem/workitem-ops/selftest_model.py",
                              "python3 workitem/workitem-ops/selftest_manager.py",
                              "python3 workitem/workitem-ops/selftest_citizen_path.py",
                          ]},
                          "commands": [{"name": "work",
                                        "purpose": "explicit-domain-entry",
                                        "phases": ["inspect", "intake", "plan",
                                                   "accept", "abandon"],
                                        "status": "implemented"}],
                          "disclosure_l2": ["workitem://{project}/{workitem}"],
                          # Read facade: on the hand surface, but changes no truth
                          "extra_l3_tools": ["workitem_get", "workitem_list"],
                          # ── Hand-registered facade tools ──
                          #
                          # `workitem_ledger` is one tool doing two things:
                          # `entries` appends, `ack` stamps. The facade stays in
                          # brain-mcp while `ledger_append` and `ledger_ack` are
                          # both internal. Exposing both would give a model two
                          # verbs for one action; omitting this entry would stop
                          # the manifest saying that the hand-surface verb can
                          # change the ledger.
                          #
                          # `workitem_abandon` is here too. It writes no WorkItem
                          # field — it voids descendant Cards and collapses the
                          # root, leaving the WorkItem active — so it is not any
                          # write kind, but it is genuinely exposed and the
                          # manifest must say so.
                          "extra_mutations": [{
                              "name": "workitem_ledger",
                              "kind": "append-audit",
                              "writes": list(_WRITES),
                              "forbidden_fields": [],
                              # Not human confirmation: an agent records these
                              # automatically after a card finishes, and per-entry
                              # approval would turn it into manual work.
                              "approval": "writer-has-workitem-scope",
                              "tool": "workitem_ledger",
                              "api_binding": "brain-mcp/domains/work/workitem_api.py",
                              "implemented_by": "brain-mcp/domains/work/workitem_api.py",
                              "command_exposure": "hidden",
                              "validate_after": [
                                  "python3 workitem/workitem-ops/validate_workitems.py"],
                              "status": "implemented",
                          }, {
                              "name": "workitem_abandon",
                              "kind": "converge-plan",
                              "writes": list(_WRITES),
                              "forbidden_fields": [],
                              "approval": "explicit-human-confirmation",
                              "tool": "workitem_abandon",
                              "api_binding": "brain-mcp/domains/work/workitem_api.py",
                              # Points at the tool definition, not the
                              # `abandon_plan` it delegates to: the traceability
                              # gate searches files by this name.
                              "implemented_by": "brain-mcp/domains/work/workitem_api.py",
                              "command_exposure": "l3",
                              "validate_after": [
                                  "python3 workitem/workitem-ops/validate_workitems.py"],
                              "status": "implemented",
                          }],
                      }):
    """A unit of business work: its scope, acceptance criteria, concern ledger, and
    binding to an execution graph."""

    # ── Reads ────────────────────────────────────────────────────────────
    @read(address="workitem://{project}/{workitem}", visibility="scoped",
          title="WorkItem", status="planned")
    def workitem(self, project, workitem):
        """One WorkItem's full declaration plus a bounded execution summary.

        Status is planned: the live read surface is still the `workitem_get` and
        `workitem_list` tools, and turning it into a resource comes later.
        """
        return WorkItem.get(workitem_ref("project://%s" % project, workitem)).to_dict()

    @read(address="board://{project}/mine", visibility="scoped",
          name="board-mine", title="我的板")
    def board_mine(self, project):
        """The caller's live board view within a project.

        A board is a WorkItem's execution binding (`runtime.board_ref`), so
        `board://` belongs to this domain. Its truth lives in Storage Backlog and
        Brain leases, not in the WorkItem declaration.

        The implementation stays in brain-mcp because it reads runtime Backlog
        and lease state, and the declaration layer must not know kanban exists.
        Only the address and visibility are declared here.
        """
        return _port("board_view")(project)

    # ── Write: create ────────────────────────────────────────────────────
    @write(target=WorkItem,
           fields=("project_ref", "title", "objective", "goal_refs", "success_criteria",
                   "constraints", "labels", "execution_policy", "autonomy", "ask"),
           mode="create", idempotency="request_id", key_source="derived",
           injected=("created_by_ref",),
           idempotent_on=("project_ref", "title", "objective", "goal_refs",
                          "success_criteria", "constraints", "ask", "labels",
                          "context", "execution_policy", "created_by_ref"),
           approval=HumanConfirmation, revalidate=_VALIDATORS, writes=_WRITES)
    def workitem_create(self, project_ref=None, title=None, objective=None,
                        goal_refs=None, success_criteria=None, constraints=None,
                        labels=None, execution_policy=None, autonomy=None, ask=None,
                        request_id=None, created_by_ref="principal://founder"):
        """Create a WorkItem and idempotently bind its Backlog root Card.

        `ask` carries the output of the ask step: the person's words verbatim,
        the premises this work depends on, and counter-examples for acceptance.
        It is optional — going straight to do without ask is a legal path, and
        like a missing goal it does not block, it just leaves the work with one
        fewer anchor.

        Ownership always comes from the caller and can never be passed in.
        Specifying someone else would mean creating work on their behalf, and
        owner is the root of every later filter.
        """
        workitem_id = _derive_id(created_by_ref, request_id)
        ref = workitem_ref(project_ref, workitem_id)
        now = _now()
        policy = dict(execution_policy or {})
        for name, empty in (("coordinator_role_ref", None), ("required_role_refs", []),
                            ("allowed_role_refs", []), ("preferred_hand_refs", []),
                            ("allowed_hand_refs", []), ("workflow_ref", None)):
            policy.setdefault(name, [] if empty == [] else None)
        slug = str(project_ref or "").replace("project://", "", 1)
        unit = "%s-%s" % (workitem_id, _title_slug(title))
        context_ref = "work://%s/%s" % (slug, unit)
        server = {
            "schema_version": 1,
            "id": workitem_id,
            # WorkItem, Context unit, and Backlog project share one
            # (project, unit) identity. Backlog needs no explicit board
            # creation: bind_root provisions at this address on first write.
            "context": {"root_ref": context_ref,
                        "revision": None},
            "runtime": {"board_ref": board_ref_for_context(context_ref),
                        "root_card_ref": None, "binding_state": "pending",
                        "last_error": None},
            # `status` and `artifact_index_ref` are deliberately absent: they
            # are transition_only and take their field defaults at creation.
            # `server=` accepts only server_managed fields, enforced in _merge —
            # a state field settable at create is a second entrance into the
            # state machine.
            "created_by_ref": created_by_ref,
            "planner_ref": None,
            "created_at": now,
            "updated_at": now,
            "revision": 1,
        }
        changes = {"project_ref": project_ref, "title": title, "objective": objective,
                   "goal_refs": list(goal_refs or []),
                   "success_criteria": list(success_criteria or []),
                   "constraints": list(constraints or []),
                   "labels": labels, "execution_policy": policy,
                   "autonomy": autonomy, "ask": ask or None}
        # The ledger always starts empty: it records what happens after a card
        # finishes, so nothing belongs there at creation. It needs no explicit
        # value — `ledger` declares factory=list and _merge applies the default.
        # Passing it through `changes` is rejected, correctly: a ledger grows
        # only through @append.
        self._reject_unknown_refs({**server, **changes, "ledger": []})
        result = WorkItem.create(ref, changes, server=server)
        if result["deduped"]:
            return {**result, "workitem": result["entry"]}
        _port("context_unit")(result["entry"], created_by_ref)
        return {**result, "workitem": _port("bind_root")(ref)}

    # ── Write: update ────────────────────────────────────────────────────
    @write(target=WorkItem,
           fields=("title", "objective", "goal_refs", "success_criteria", "constraints",
                   "labels", "execution_policy", "autonomy", "ask"),
           precondition=cas("revision", "expected_revision"),
           approval=HumanConfirmation, revalidate=_VALIDATORS, writes=_WRITES)
    def workitem_update(self, workitem_ref, title=None, objective=None, goal_refs=None,
                        success_criteria=None, constraints=None, labels=None,
                        execution_policy=None, autonomy=None, ask=None,
                        expected_revision=None):
        """CAS-update the business-editable fields. The execution binding (`runtime`)
        is never exposed to clients.

        A terminal WorkItem cannot be updated — guaranteed jointly by `status`
        being transition_only and this method's precondition. Editing closed work
        is editing history.
        """
        self._require_active(workitem_ref, expected_revision)
        changes = {"title": title, "objective": objective, "goal_refs": goal_refs,
                   "success_criteria": success_criteria, "constraints": constraints,
                   "labels": labels, "execution_policy": execution_policy,
                   "autonomy": autonomy, "ask": ask}
        self._reject_unknown_refs({**WorkItem.get(workitem_ref).to_dict(),
                                   **{k: v for k, v in changes.items() if v is not None}})
        return WorkItem.upsert(workitem_ref, changes, expected_revision,
                               server={"updated_at": _now(),
                                       "revision": expected_revision + 1})

    # ── Write: ledger ────────────────────────────────────────────────────
    @append(target=WorkItem, into="ledger", identity=LEDGER_IDENTITY, entries="entries",
            exposure="internal", precondition=cas("revision", "expected_revision"),
            approval=WriterHasWorkItemScope, revalidate=_VALIDATORS, writes=_WRITES)
    def ledger_append(self, workitem_ref, entries=None, expected_revision=None, card_ref=None):
        """Concern ledger: record what became of each concern, in the words the person
        originally wrote.

        This is the only summary on the whole path written for a human, so the
        discipline is a vocabulary constraint rather than "keep it simple": the
        subject of `one_line` must be the user's own words, and implementation
        nouns may appear only in `evidence_ref`.

        Four states: `met` holds; `shifted` still holds but the cost or shape
        changed; `broken` was overturned by reality; `new` came up during the
        work and was not foreseen.

        `workitem_ref` must anchor to an entry that already exists in the intent.
        Orphan entries are rejected, because they are exactly what this ledger
        exists to eliminate: a summary about what an agent did rather than what a
        person cares about.

        Append-only. One concern may go `shifted` then `broken` and both entries
        remain, because how it degraded is the part a person needs to understand.
        Replaying the same entry is idempotent. `at` comes from the server clock
        and `acked` always starts False — a judgement cannot claim to have been
        seen already.
        """
        self._require_active(workitem_ref, expected_revision)
        # Unknown fields are rejected, never dropped. The projection below
        # keeps five keys, so on its own an extra `severity` would vanish while
        # the caller believed it was recorded. Rejecting must not weaken into
        # discarding.
        allowed = {"ref", "verdict", "one_line", "evidence_ref", "card_ref"}
        for entry in (entries or []):
            if not isinstance(entry, dict):
                continue
            unknown = sorted(set(entry) - allowed)
            if unknown:
                raise InvariantError("台账条目有未知字段:%s(允许:%s)"
                                     % (unknown, sorted(allowed)))
        rows = [{"ref": e.get("ref"), "verdict": e.get("verdict"),
                 "one_line": e.get("one_line"), "evidence_ref": e.get("evidence_ref"),
                 "card_ref": e.get("card_ref") or card_ref}
                for e in (entries or []) if isinstance(e, dict)]
        # `bump=` is required: an append is still a whole-row replace, and
        # WorkItemStore.replace() demands revision exactly +1. Without it every
        # append is rejected against the real store. In-memory fakes do not
        # check, so tests stay green while production fails.
        return WorkItem.append(workitem_ref, rows, expected_revision,
                               server_fields={"acked": False, "at": _now()},
                               bump={"updated_at": _now(),
                                     "revision": expected_revision + 1})

    @amend(target=WorkItem, into="ledger", select="indexes", sets=("acked",),
           exposure="internal", precondition=cas("revision", "expected_revision"),
           approval=WriterHasWorkItemScope, revalidate=_VALIDATORS, writes=_WRITES)
    def ledger_ack(self, workitem_ref, indexes=None, expected_revision=None):
        """Mark `broken` entries as handled by a person.

        Internal: the hand-surface verb stays `workitem_ledger`, where `entries`
        appends and `ack` marks. The facade lives in brain-mcp over two typed
        writes; exposing both would give a model two verbs for one action.

        Only `broken` is allowed. The other three states never interrupt anyone,
        so acking them is meaningless — and skipping silently is worse than
        erroring, since a person would believe they cleared a broken entry that
        is still in the queue.
        """
        self._require_active(workitem_ref, expected_revision)

        def only_broken(row):
            if row.get("verdict") != "broken":
                raise InvariantError("只有 broken 条目需要 ack;这条是 %s" % row.get("verdict"))

        return WorkItem.amend(workitem_ref, indexes, {"acked": True}, expected_revision,
                              guard=only_broken,
                              bump={"updated_at": _now(),         # as in ledger_append
                                    "revision": expected_revision + 1})

    # ── Write: provenance ────────────────────────────────────────────────
    @write(target=WorkItem, fields=(), injected=("planner_ref",), exposure="internal",
           # `approval` is required: mutation_contract.require() accepts only
           # policy names from the closed set, so omitting it raises through
           # call_write — and the caller's broad except swallows that into
           # {"recorded": False}, silently losing provenance. The policy matches
           # the ledger's: recorded automatically on the planning path.
           approval=WriterHasWorkItemScope,
           revalidate=_VALIDATORS, writes=_WRITES)
    def record_planner(self, workitem_ref, planner_ref=None):
        """Record who decomposed this work into a Card DAG.

        `fields=()` with `injected=("planner_ref",)` is this write's real shape,
        not a workaround: `planner_ref` is server_managed and write_locked, set
        through `server=`, with no business field editable. Listing it in
        `fields=` is rejected at class creation for exposing a write-locked
        field, and that rejection is correct. `injected=` means supplied by the
        host planning path and never on the tool surface. That differs from
        update, which takes business-editable fields — the planner is
        provenance, written by the planning path, not patched by a person.
        In `fields=` anyone could rewrite who decomposed the work.

        Not identity, because identity fields are frozen forever while the
        planner can change when work is re-decomposed. Not reusing
        `created_by_ref` either: owner is a tenancy invariant (exactly one, never
        shared) while planner is a capability binding, and merging them could not
        express one person decomposing another's work.

        Idempotent: an unchanged planner returns without burning a revision,
        since retries and repeated planning are normal. Terminal WorkItems accept
        no writes, as everywhere else.

        Internal: no tool surface; the caller is the planning path.
        """
        row = WorkItem.get(workitem_ref).to_dict()
        if row.get("planner_ref") == planner_ref:
            return {"ok": True, "entry": row, "deduped": True}
        self._require_active(workitem_ref, None)
        return WorkItem.upsert(workitem_ref, {}, row["revision"],
                               server={"planner_ref": planner_ref,
                                       "updated_at": _now(),
                                       "revision": row["revision"] + 1})

    # ── Write: execution binding ─────────────────────────────────────────
    @write(target=WorkItem, fields=(),
           injected=("binding_state", "root_card_ref", "last_error"),
           exposure="internal", precondition=cas("revision", "expected_revision"),
           approval=WriterHasWorkItemScope,     # persisting a saga step must not wait on a person
           revalidate=_VALIDATORS, writes=_WRITES)
    def bind_runtime(self, workitem_ref, binding_state=None, root_card_ref=None,
                     last_error=None, expected_revision=None):
        """Persist the result of execution binding — the saga's durable step.

        `runtime` is server_managed and write_locked, so the tool surface can
        never touch it and only the binding process writes it. Same shape as
        record_planner: `fields=()` with `injected=`, values set through
        `server=`.

        Failure states must be persisted too, and durably:
        `binding_state="failed"` plus `last_error` is this saga's recovery point,
        telling the next bind_root how far the last attempt got and whether the
        marker card already landed. So this write serves both paths.

        Idempotent: on a CAS collision, a concurrent writer that produced the
        same binding result is not a conflict. Retries are normal and writing an
        identical result twice must not fail.
        """
        row = WorkItem.get(workitem_ref).to_dict()
        runtime = {**(row.get("runtime") or {}),
                   "root_card_ref": root_card_ref,
                   "binding_state": binding_state,
                   "last_error": last_error}
        try:
            return WorkItem.upsert(workitem_ref, {}, expected_revision,
                                   server={"runtime": runtime, "updated_at": _now(),
                                           "revision": expected_revision + 1})
        except ConflictError:
            current = (WorkItem.get(workitem_ref).to_dict().get("runtime") or {})
            if (current.get("binding_state") == binding_state
                    and current.get("root_card_ref") == root_card_ref
                    and current.get("last_error") == last_error):
                return {"ok": True, "deduped": True,
                        "entry": WorkItem.get(workitem_ref).to_dict()}
            raise

    # ── Transition: accept ───────────────────────────────────────────────
    @transition(target=WorkItem, state_field="status", to="accepted", from_=("active",),
                sets=("artifact_index_ref",),
                precondition=cas("revision", "expected_revision"),
                approval=HumanConfirmation, revalidate=_VALIDATORS, writes=_WRITES)
    def workitem_accept(self, workitem_ref, artifact_index_ref=None, expected_revision=None):
        """Stamp the work as done, with this Artifact Index as evidence.

        `artifact_index_ref` goes through `sets=` rather than a second write: a
        second write would leave an accepted-but-index-less intermediate state,
        which `accepted_requires_evidence` rejects, so splitting it could never
        persist at all.

        Four runtime preconditions, all through ports, in this order: the root
        Card must be done; the orphan gate must pass; the index must live in this
        Work Unit; and the index must point back at this WorkItem.
        """
        row = WorkItem.get(workitem_ref).to_dict()
        if not _port("card_done")(row):
            # Conflict, not validation: this says the execution state has not
            # arrived yet, not that the caller passed something wrong.
            raise ConflictError("root Card must be done before WorkItem acceptance")
        # Orphan gate. A WorkItem is a subject and accept terminates it, so
        # every carrier under it must hit promote_to or evict, or its conclusion
        # vanishes silently. It runs before the transition, blocking something
        # unpersisted rather than rolling back something persisted. It catches a
        # declaration defect, never a person's judgement — closing is a summary,
        # not a gate, and the judgement stays with the person.
        for problem in _port("orphan_gate")():
            raise InvariantError(problem)
        expected_index_ref = "%s/artifact-index.yaml" % row["context"]["root_ref"]
        if artifact_index_ref != expected_index_ref:
            raise InvariantError("Artifact Index must be artifact-index.yaml in the WorkItem Work Unit")
        index = _port("artifact_index")(workitem_ref, artifact_index_ref)
        if index.get("workitem_ref") != workitem_ref:
            raise InvariantError("Artifact Index belongs to another WorkItem")

        result = WorkItem.transition(
            workitem_ref, expected_revision, sets={"artifact_index_ref": artifact_index_ref},
            bump={"updated_at": _now(), "revision": expected_revision + 1})
        saved = result["entry"]
        receipt = _port("receipt")(saved, "accepted", "workitem-runtime",
                                  [(saved.get("runtime") or {}).get("root_card_ref"),
                                   artifact_index_ref])
        # The two halves must fail differently, or splitting them achieved
        # nothing: a failed compact only makes the root fatter, which is visible
        # and reversible, so it degrades to a warning and the close proceeds; a
        # failed promote loses a conclusion invisibly, which is why the orphan
        # gate above blocks before the transition.
        try:
            harvest = _port("harvest")(saved)
        except Exception as error:                              # noqa: BLE001
            harvest = {"error": "%s: %s" % (type(error).__name__, error)}
        return {**result, "workitem": saved, "receipt": receipt, "harvest": harvest,
                "retired": _retire_context(saved)}

    # ── Transition: cancel ───────────────────────────────────────────────
    @transition(target=WorkItem, state_field="status", to="canceled", from_=("active",),
                # Cockpit-only: the tool exists but never enters the hand's
                # stage list, so "cancel this work" is not one of the options a
                # hand sees for the current step.
                exposure="hidden",
                precondition=cas("revision", "expected_revision"),
                approval=HumanConfirmation, revalidate=_VALIDATORS, writes=_WRITES)
    def workitem_cancel(self, workitem_ref, expected_revision=None):
        """Cancel, voiding the entire Card subgraph in Backlog along with it.

        The subgraph is voided before the state transition: if archiving fails
        nothing transitions, so there is never a canceled WorkItem whose cards
        are still running.
        """
        row = WorkItem.get(workitem_ref).to_dict()
        execution = _port("cancel_subgraph")(row)
        if execution.get("error") or execution.get("failed"):
            # Subgraph not voided, so nothing transitions. ConflictError, not
            # a runtime error: the execution state disagrees with this
            # transition, and reporting it as unavailable would send the caller
            # into blind retries.
            raise ConflictError(execution.get("error")
                                or "failed to archive Cards: %s" % execution["failed"])
        result = WorkItem.transition(
            workitem_ref, expected_revision,
            bump={"updated_at": _now(), "revision": expected_revision + 1})
        saved = result["entry"]
        receipt = _port("receipt")(saved, "canceled", "workitem-runtime",
                                   [(saved.get("runtime") or {}).get("root_card_ref")])
        return {**result, "workitem": saved, "execution": execution, "receipt": receipt,
                "retired": _retire_context(saved)}

    # ── Internal ─────────────────────────────────────────────────────────
    def _require_active(self, workitem_ref, expected_revision):
        """Terminal WorkItems are immutable. Checked at the very front of the write
        path, so editing closed work is rejected as soon as the old value loads."""
        row = WorkItem.get(workitem_ref).to_dict()
        if row.get("status") != "active":
            # ConflictError, never a bare RuntimeError: the boundary maps
            # error codes by exception family, so a bare RuntimeError would
            # report editing closed work as runtime-unavailable instead of a
            # conflict.
            raise ConflictError("terminal WorkItem is immutable")
        return row

    def _reject_unknown_refs(self, row):
        errors = _foreign_key_errors(row)
        if errors:
            raise InvariantError("; ".join(errors))
