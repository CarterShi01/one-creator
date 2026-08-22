"""WorkItem business service: draft compilation, authority checks, and CAS updates."""

import copy
import glob
import os
import sys
import uuid

import yaml

import _repo
from ports import PortSet
import workitem_model as MODEL
import workitem_operations as OPS
from workitem_errors import WorkItemConflict, WorkItemError, WorkItemValidationError
from workitem_object_store import WorkItemObjectStore


# the re-exports of CREATE_FIELDS/UPDATE_FIELDS were removed: the former's
# only caller moved to referencing the model directly, and the latter
# retired along with update() - the allowlist's source of truth is now
# the write decorator's own fields argument


def _default_project_read(slug):
    # Project truth is injected by the composition root.  A bare/offline
    # service has no authority to reconstruct it from retired child roots.
    del slug
    return {}


_PORTS = PortSet(project_read=_default_project_read)
_PERSIST_RUNTIME = None
_AUTHORITY_PROVIDER = None


def configure_ports(**ports):
    _PORTS.configure(**ports)


def configure_runtime_persistence(*, persist_runtime):
    """Bind the migrated aggregate persistence port for the root-card saga."""
    if not callable(persist_runtime):
        raise TypeError("persist_runtime must be callable")
    global _PERSIST_RUNTIME
    _PERSIST_RUNTIME = persist_runtime


def configure_authority_provider(provider):
    """Bind the cross-domain authority query at the composition root.

    The legacy default remains useful for isolated differential tests.  A
    running Brain server must inject the oc_app-backed provider so Project and
    Goal are not silently imported from their retirement directories.
    """
    if not callable(provider):
        raise TypeError("authority provider must be callable")
    global _AUTHORITY_PROVIDER
    _AUTHORITY_PROVIDER = provider


def register_kanban_factory(fn):
    configure_ports(kanban_factory=fn)


def register_record_append(fn):
    configure_ports(record_append=fn)


def register_memory_ports(*, parse_work_ref=None, resolve=None, create_unit=None):
    configure_ports(memory_parse_work_ref=parse_work_ref,
                    memory_resolve=resolve,
                    memory_create_unit=create_unit)


def register_project_read(fn):
    configure_ports(project_read=fn)


def utc_now():
    return MODEL.utc_now()


def title_slug(value):
    return MODEL.title_slug(value)


def _declared_role_refs(roster):
    business = {"agent://%s" % role["name"] for role in roster.get("roles", [])
                if role.get("name")}
    system = {"agent://%s" % role for role in _repo.system_operator_ids()}
    return business | system


def _internal_workflow_refs():
    """The surviving internal procedure templates, not the retired Workflow domain."""
    refs = set()
    for path in glob.glob(os.path.join(_repo.REPO, "tools", "script", "*.yaml")):
        document = yaml.safe_load(open(path, encoding="utf-8")) or {}
        name = document.get("name")
        if name and isinstance(document.get("tasks"), list):
            refs.add("workflow://%s" % name)
    return refs


def live_authorities():
    # The standalone validation path intentionally uses the same OC App
    # repositories as production.  A fallback must not retain retired citizen
    # directories as an implicit authority source.
    if _repo.REPO not in sys.path:
        sys.path.append(_repo.REPO)
    from oc_app.domains.goal.infrastructure import ObjectDbGoalRepository
    from oc_app.domains.project.infrastructure import ObjectDbProjectRepository
    team_api = _repo.team_api()
    infra_api = _repo.infra_api()
    roster = team_api.roster()
    return {
        "project_refs": {"project://%s" % project.slug
                         for project in ObjectDbProjectRepository().projects()
                         if project.status == "active"},
        # only active goals are accepted. This used to read every goal
        # key unfiltered, so a new WorkItem could attach to a goal that had
        # already been dropped - exactly what a goal's status field exists
        # to prevent. Area's own key lookup has always filtered to active;
        # goal and project now match it
        "goal_refs": {"goal://%s" % goal.slug for goal in ObjectDbGoalRepository().goals()
                      if goal.status == "active"},
        "role_refs": _declared_role_refs(roster),
        "hand_refs": infra_api.hand_refs(),
        "workflow_refs": _internal_workflow_refs(),
    }


def _conflict_error():
    """The citizen layer's own conflict-error type, fetched lazily (see the
reasoning in bind_root).

    Falls back to a private exception that never matches anything when
    unavailable - the declaration layer being absent shouldn't turn an
    except clause into a bare catch-all.
    """
    try:
        from domain import ConflictError                       # noqa: PLC0415
        return ConflictError
    except Exception:                                          # noqa: BLE001
        class _Never(Exception):
            pass
        return _Never


class WorkItemService:
    def __init__(self, store=None, authority_provider=None, clock=None, kanban=None,
                 artifact_loader=None, receipt_writer=None):
        self.store = store or WorkItemObjectStore()
        self.contract = self.store.contract
        self.authority_provider = authority_provider or _AUTHORITY_PROVIDER or live_authorities
        self.clock = clock or utc_now
        self._kanban = kanban
        self.artifact_loader = artifact_loader or self._load_artifact_index
        self.receipt_writer = receipt_writer

    def kanban(self):
        if self._kanban is None:
            self._kanban = _PORTS.require(
                "kanban_factory", "kanban factory 未注入 —— 检查 app/wiring.py")()
        return self._kanban

    def _write_receipt(self, manifest, outcome, actor, evidence_refs):
        try:
            writer = self.receipt_writer
            if writer is None:
                writer = _PORTS.get("record_append")
            if writer is None:
                return {"ok": False, "error": "records append 未注入"}
            return writer(
                "workitem:%s:%s" % (manifest["id"], outcome),
                "workitem",
                manifest["updated_at"],
                actor,
                [self.contract.workitem_ref(manifest["project_ref"], manifest["id"]),
                 manifest["project_ref"]],
                outcome,
                evidence_refs,
            )
        except Exception as error:  # noqa: BLE001 -- receipt outage must not roll back business truth
            return {"ok": False, "error": "%s: %s" % (type(error).__name__, str(error)[:180])}

    # the three-part helper for creating a WorkItem was removed: compile,
    # id-derivation, and same-request-detection were used only by the old
    # create() function, itself removed. Its successor is the manager's
    # own workitem_create: a manifest literal now maps to the model's own
    # field declarations (declaration order equals persisted order), id
    # derivation moved to the manager (a uuid5 of creator and request id),
    # and same-request detection is now the write decorator's own
    # idempotent-on semantics. The CREATE_FIELDS allowlist check moved to
    # a separate open-with-root operation; UPDATE_FIELDS retired entirely
    # - the business-writable surface's source of truth is now the write
    # decorator's own fields argument
    def _validate(self, manifest):
        errors = self.contract.validation_errors(manifest, **self.authority_provider())
        if errors:
            raise WorkItemValidationError("; ".join(errors))

    def get(self, workitem_ref):
        return self.store.get(workitem_ref)

    def get_by_create_request(self, project_ref, created_by_ref, request_id):
        """Resolve the deterministic identity of one create request without writing.

        Workflow replay needs this only after the citizen create path has rejected a
        changed payload for an existing ``request_id``.  The strict create conflict
        remains intact; this read lets the producer verify and adopt its own already
        durable run instead of weakening WorkItem-wide idempotency semantics.
        """
        from oc_app.domains.workitem.models import derive_workitem_id

        workitem_id = derive_workitem_id(created_by_ref, request_id)
        return self.store.get(self.contract.workitem_ref(project_ref, workitem_id))

    def list(self, project_ref=None):
        if project_ref is not None and project_ref not in self.authority_provider()["project_refs"]:
            raise WorkItemValidationError("unknown project_ref")
        return self.store.list(project_ref)

    # update was removed. Its successor is the manager's own write-plus-CAS
    # update; the editable-fields allowlist's source of truth moved from a
    # standalone constant to the write decorator's own fields argument - a
    # field not listed there can't even bind to the method signature,
    # ruling out "just try passing it"


    # record_planner was removed. Its successor takes no caller-writable
    # fields at all and injects planner_ref instead - that field is
    # server-managed and write-locked, landed through a server-side
    # parameter, with the same class of gate used at creation time
    # refusing to let it ever appear in a caller-writable fields list

    # the concerns ledger: the question it answers isn't "what did the
    # agent do," it's "what happened to the specific things you cared
    # about." That reversed direction is its entire reason for existing -
    # every other summary in this pipeline is written for an agent to
    # read next, none of them for a person. The four states form a closed
    # set, the same discipline used for the cockpit's own release actions
    # - a person reading this a second time never has to re-learn the
    # format, and every bit of attention goes to the content instead
    _LEDGER_ENTRY_FIELDS = MODEL.LEDGER_ENTRY_FIELDS
    # an idempotency key: re-running a result query is routine (checking
    # again after a card changes, asking again from a different session),
    # and the same judgment must never appear twice in the ledger or
    # inflate the revision for nothing
    _LEDGER_IDENTITY = MODEL.LEDGER_IDENTITY

    @classmethod
    def _ledger_key(cls, entry):
        return MODEL.ledger_key(entry)

    def _writable(self, workitem_ref):
        manifest = self.store.get(workitem_ref)
        if manifest.get("status") != "active":
            raise WorkItemConflict("terminal WorkItem is immutable")
        return manifest

    # the ledger's writes have moved into the citizen layer. Their
    # successors are two append/amend methods on the manager. The facade
    # is still one tool doing two things, dispatched down through the
    # citizen invocation path. open_concerns/concern_table below are reads,
    # not the write path, and stay here
    @staticmethod
    def open_concerns(manifest):
        """An unacknowledged broken entry - a fifth category of attention.

        Different from the other four: it doesn't ask you to do
        something, it asks you to change your mind. A judgment you wrote
        down has since been overturned by reality. This is the only
        chance "the wrong question was asked" ever surfaces during
        execution, so it must interrupt a person.
        """
        return MODEL.open_concerns(manifest)

    # the four sources of a concern map to a ref prefix. Order is display
    # order - a person sees the criterion first, then the constraint, then
    # their own assumption last
    CONCERN_SOURCES = MODEL.CONCERN_SOURCES

    @classmethod
    def concern_table(cls, manifest):
        """Concerns crossed with their latest judgment - the table a result query
renders.

        Derived, never stored, the same shape used elsewhere for derived
        read models. Each ref takes its latest entry, sorted by time, as
        "how it stands now"; the full history still lives in the ledger -
        this table is a view, the ledger is truth.
        """
        return MODEL.concern_table(manifest)

    def abandon_plan(self, workitem_ref, reason, actor="workitem-runtime"):
        """Re-declares the current state: voids every remaining undone card on
this work and converges the root to done.

        The real scenario this solves: a user got the work done some
        other way. What they want isn't "cancel these five cards one by
        one," it's "this WorkItem is achieved, the remaining cards don't
        need doing." That's a WorkItem-level action, not five card-level
        operations - the same answer an orchestrator gives: you don't
        undo, you change the desired state and let the system converge.

        Why the root converges to done rather than being archived along
        with everything else: archiving the whole subgraph would also
        archive the root itself, but one of acceptance's four
        preconditions is that the root card must be done - once archived,
        this work could never be accepted again, and the user would be
        stuck in a dead end of their own making, exactly what this
        feature exists to avoid.

        So: descendants voided, root completed. Acceptance can then stamp
        it normally.

        The distinction from a full cancel, easy to confuse: this means
        the work was achieved and the rest isn't needed, leaving the
        WorkItem active and acceptable; a full cancel means the work
        isn't happening at all, moving the WorkItem to a terminal state,
        cockpit-only.

        A reason is required - the entire value of an override trail is
        being readable three months later. It lands in the root card's
        result and leaves a records receipt.
        """
        return OPS.abandon_plan(self, workitem_ref, reason, actor)

    @staticmethod
    def _card_parts(manifest):
        runtime = manifest.get("runtime") or {}
        root_ref = runtime.get("root_card_ref")
        if not root_ref or not root_ref.startswith(runtime.get("board_ref", "") + "/"):
            raise WorkItemValidationError("WorkItem has no valid root Card binding")
        return runtime["board_ref"][len("kanban://"):], root_ref.rsplit("/", 1)[1]

    def _root_body(self, manifest):
        from oc_app.domains.workitem.models import work_unit_ref

        policy = manifest.get("execution_policy") or {}
        lines = [
            "WorkItem: %s" % self.contract.workitem_ref(manifest["project_ref"], manifest["id"]),
            "Objective: %s" % manifest["objective"],
            "Work Unit: %s" % work_unit_ref(manifest["context"]),
        ]
        criteria = manifest.get("success_criteria") or []
        constraints = manifest.get("constraints") or []
        if criteria:
            lines.append("\nSuccess criteria:\n" + "\n".join("- " + value for value in criteria))
        if constraints:
            lines.append("\nConstraints:\n" + "\n".join("- " + value for value in constraints))
        if policy.get("required_role_refs"):
            lines.append("\nRequired roles: " + ", ".join(policy["required_role_refs"]))
        if policy.get("allowed_role_refs"):
            lines.append("Allowed roles: " + ", ".join(policy["allowed_role_refs"]))
        if policy.get("allowed_hand_refs"):
            lines.append("Allowed hands: " + ", ".join(policy["allowed_hand_refs"]))
        return "\n".join(lines)

    def _replace_runtime(self, manifest, *, binding_state, root_card_ref=None, last_error=None):
        """Pure delegation to the citizen layer.

        This used to write directly to the store - the last write in the
        whole repo to bypass the citizen layer, and the schema file
        existed for this one caller alone.

        bind_root's own saga control flow is unchanged in every respect:
        it still decides whether to write bound or failed, and still
        lands failed before raising on failure. The only thing that
        changed is which path the actual write goes through - separating
        the decision from the persistence is what let the write move into
        the citizen layer without touching the saga at all.

        The CAS baseline is still the revision on the manifest the caller
        already holds, never a fresh read - re-reading would silently
        erase the very fact this CAS exists to check, that the caller may
        be holding a stale value.
        """
        ref = self.contract.workitem_ref(manifest["project_ref"], manifest["id"])
        if _PERSIST_RUNTIME is None:
            # Explicitly isolated legacy/differential tests still construct a
            # service with a private store, without the application
            # composition root. Preserve that test seam's historical
            # store-local CAS behavior. Production always installs the
            # oc_app aggregate port in ``wiring.wire`` and therefore never
            # reaches this branch.
            updated = copy.deepcopy(manifest)
            updated["runtime"] = {**(updated.get("runtime") or {}),
                                  "binding_state": binding_state,
                                  "root_card_ref": root_card_ref,
                                  "last_error": last_error}
            updated["updated_at"] = self.clock()
            updated["revision"] = int(manifest["revision"]) + 1
            return self.store.replace(ref, updated, manifest["revision"])
        return _PERSIST_RUNTIME(ref, binding_state=binding_state,
                                root_card_ref=root_card_ref, last_error=last_error,
                                expected_revision=manifest["revision"])

    def bind_root(self, workitem_ref):
        """Legacy entry point: retain its store-backed runtime persistence."""
        manifest = self.store.get(workitem_ref)
        return self.bind_root_with(manifest, persist_runtime=self._replace_runtime)

    def bind_root_with(self, manifest, *, persist_runtime):
        """Run the host-owned root-card saga through an injected persistence port.

        Card discovery/creation and context materialization are runtime
        concerns.  The WorkItem runtime binding is a domain aggregate write.
        Keeping that last step injectable lets the oc_app migration use its
        repository without cloning the Backlog saga or keeping a hidden
        legacy persistence path.
        """
        runtime = manifest["runtime"]
        if runtime["binding_state"] == "bound" and runtime.get("root_card_ref"):
            return manifest
        board = runtime["board_ref"][len("kanban://"):]
        marker = "oc-workitem:%s" % manifest["id"]
        try:
            found = self.kanban().find_by_created_by(marker, board=board, include_archived=True)
            cards = list(found.get("cards") or [])
            if len(cards) > 1:
                raise WorkItemError("multiple Backlog Cards share WorkItem marker")
            card = cards[0] if cards else None
            if card and card.get("status") == "archived":
                raise WorkItemError("existing WorkItem root Card is archived")
            if card is None:
                # context only builds the unit skeleton; the backlog is
                # explicitly provisioned before binding the root, so the
                # saga can record an initialization failure as a durable
                # failed state. A card creator's own lazy initialization is
                # a safety net for other producers, not a replacement for
                # this explicit saga step
                ensure = self.kanban().ensure_board(board)
                if not ensure.get("ok"):
                    raise WorkItemError(
                        ensure.get("error") or ensure.get("stderr")
                        or "board init failed: %s" % board)
                coordinator = (manifest.get("execution_policy") or {}).get("coordinator_role_ref")
                assignee = coordinator[len("agent://"):] if coordinator else None
                created = self.kanban().create(
                    manifest["title"], assignee=assignee, body=self._root_body(manifest),
                    board=board, created_by=marker, idempotency_key=marker, triage=True)
                if created.get("error") or created.get("id") is None:
                    raise WorkItemError(created.get("error") or "Backlog create returned no Card id")
                card = {"id": created["id"], "status": "triage"}
            root_ref = "kanban://%s/%s" % (board, card["id"])
            return persist_runtime(
                manifest, binding_state="bound", root_card_ref=root_ref, last_error=None)
        except Exception as error:  # noqa: BLE001 -- durable failed state is the saga recovery point
            detail = "%s: %s" % (type(error).__name__, str(error)[:440])
            try:
                persist_runtime(
                    manifest, binding_state="failed", root_card_ref=None, last_error=detail)
            # the citizen layer raises its own domain-level conflict error;
            # a legacy conflict type is kept because the store's own
            # replace path can still raise it. Both are needed - a race
            # while landing the failed state itself must never mask the
            # original error, which is what the caller actually needs to see.
            #
            # the domain module is imported inside the function, not at
            # module scope: not every caller of this module has the repo
            # root on its own sys.path, and a top-level import would break
            # the whole module in that context - this broke once in
            # practice, in a selftest not covered by the standard run
            except (WorkItemConflict, _conflict_error()):
                pass
            raise

    def create_with_root(self, draft, created_by_ref="principal://founder", request_id=None):
        return OPS.open_with_root(self, draft, created_by_ref, request_id)

    def _ensure_context_unit(self, manifest, created_by_ref):
        """Builds a Context unit's directory skeleton. Now that units are
centralized, this is the brain's own job.

        Why this step didn't exist before, and the cost of that absence:
        in an earlier era, a unit lived on the hand side, and the brain
        only had a read-only mount of a hand's workspace - so this
        function explicitly only detected, never created, leaving
        creation to a hand-side script.

        But nobody ran it. Live testing on the core machine found zero
        unit directories anywhere, two days after that design landed -
        not a single unit had ever materialized. That also explains an
        earlier design note's own admission that harvesting had never run
        against a real closed work item: there was nothing to harvest.

        Units later moved into the central memory space, where the brain
        has read-write access - the "read-only, so can't create" reason
        disappeared with that move. So creating a unit returned to where
        it belonged: whoever creates the WorkItem creates its context.

        Failure never blocks creation: when the unit can't be built (a
        full disk, a permission error), this only logs a warning, never
        rolls back the WorkItem - the WorkItem is already durably
        recorded, and undoing a business-level creation over a
        rebuildable directory skeleton would be wildly disproportionate.
        The gap stays visible: a state check reports materialized: false.
        """
        from oc_app.domains.workitem.models import work_unit_ref

        try:
            unit_ref = work_unit_ref(manifest.get("context"))
        except (TypeError, ValueError):
            return None
        try:
            parse_work_ref = _PORTS.get("memory_parse_work_ref")
            create_unit = _PORTS.get("memory_create_unit")
            if parse_work_ref is None or create_unit is None:
                return None
            parsed = parse_work_ref(unit_ref)
            if parsed is None:
                return None
            project, unit, _ = parsed
            owner = str(created_by_ref or "").split("://")[-1]
            return create_unit(project, unit, owner)
        except Exception as error:            # noqa: BLE001 — see the
        # docstring: failure never blocks creation
            self._log_warning("Context 单元未能物化(%s: %s);WorkItem 已创建,"
                              "context_state 会报 materialized:false"
                              % (type(error).__name__, error))
            return None

    @staticmethod
    def _log_warning(message):
        import sys
        print("[workitem] WARN %s" % message, file=sys.stderr, flush=True)

    def execution(self, workitem_ref):
        manifest = self.store.get(workitem_ref)
        if manifest["runtime"]["binding_state"] != "bound":
            return {"known": False, "reason": manifest["runtime"]["binding_state"]}
        board, card_id = self._card_parts(manifest)
        graph = self.kanban().subgraph(card_id, board=board)
        if graph.get("error"):
            return {"known": False, "reason": graph["error"]}
        counts = {}
        roles = set()
        for card in graph.get("cards") or []:
            counts[card["status"]] = counts.get(card["status"], 0) + 1
            if card.get("assignee"):
                roles.add("agent://%s" % card["assignee"])
        return {
            "known": True,
            "total": len(graph.get("cards") or []),
            "counts": counts,
            "role_refs": sorted(roles),
            "truncated": bool(graph.get("truncated")),
        }

    def context_state(self, manifest):
        """A derived read model: whether the shared context directory has
materialized.

        Creation happens once, in the WorkItem creation chain; this
        method stays purely read, keeping a materialization gap visible
        rather than quietly writing to fill it in on the read path.

        Derived, never stored, never written back to the manifest - the
        same shape used elsewhere. Which documents should exist comes from
        the WorkItem owner's document registry.
        """
        from oc_app.domains.workitem.models import work_unit_ref

        try:
            ref = work_unit_ref(manifest.get("context"))
        except (TypeError, ValueError) as error:
            return {"work_unit_ref": None, "materialized": False, "present": [],
                    "missing": [], "reason": str(error)}
        state = {"work_unit_ref": ref, "materialized": False,
                 "present": [], "missing": []}
        unit = None
        if ref.startswith("work://"):
            # the central memory space: location is now a constant - there is
            # no longer a "does this machine have a copy" question, so
            # staleness/locations no longer need to answer one. Resolution
            # is consolidated in one place, the only part of the system
            # that knows that space's physical layout
            resolve = _PORTS.get("memory_resolve")
            if resolve is None:
                state["reason"] = "Memory resolver 未注入"
                return state
            unit = resolve(ref)
            if unit is None:
                state["reason"] = "work-unit source is not resolvable"
                return state
        else:
            state["reason"] = "work-unit source is not a work:// reference"
            return state
        # the resolved unit path is computed once and handed back to the
        # caller, reused rather than resolved a second time - two
        # independent resolutions of the same reference would drift apart
        # exactly during a scheme migration like this one
        state["unit"] = unit
        if not os.path.isdir(unit):
            state["reason"] = "共享 Context 目录尚未物化(由手侧 create-workitem-context.py 建)"
            return state
        for name, path in self._expected_documents(unit):
            (state["present"] if os.path.isfile(path) else state["missing"]).append(name)
        state["materialized"] = not state["missing"]
        return state

    @staticmethod
    def _expected_documents(unit):
        """Resolve required Work Unit documents from the WorkItem owner registry."""
        from oc_app.domains.workitem.models import required_document_paths
        paths = required_document_paths()
        return tuple((os.path.basename(path), os.path.join(unit, *path.split("/")))
                     for path in paths)

    # the closed set of closing-summary destinations is now derived from
    # the context declaration view, no longer hardcoded. It used to be
    # copied in three places, and a missed update in one caused real
    # drift once. An unreachable declaration view now fails the brain's
    # own startup loudly, the same discipline used elsewhere, rather than
    # silently degrading to a stale copy
    from oc_app.domains.workitem.models import harvest_destinations as _harvest_destinations
    HARVEST_DESTINATIONS = _harvest_destinations()
    # "kept long-term" means destinations that outlive this WorkItem;
    # todo is a live to-do, none means explicitly not kept
    from oc_app.domains.workitem.models import long_term_destinations as _long_term_destinations
    LONG_TERM = _long_term_destinations()

    def harvest_summary(self, manifest):
        """A closing summary: what this work produced, and what's kept long-term.

        A summary, not a gate. It never blocks acceptance - the standing
        position is that judgment belongs to a person; a hard gate would
        force an agent to judge on a person's behalf, and would also
        pressure a perfunctory "none" answer out of it. This only lays
        the list out.

        Derived, never stored: the truth lives in each work-surface
        document's own frontmatter, whose destination field is now a
        closed set - it used to just check for array presence, making the
        vocabulary effectively meaningless. This method only collects and
        groups them.
        """
        return OPS.harvest_summary(self, manifest)

    @staticmethod
    def _frontmatter(path):
        try:
            with open(path, encoding="utf-8") as stream:
                text = stream.read()
        except (OSError, UnicodeError):
            return None
        if not text.startswith("---"):
            return None
        _, _, rest = text.partition("---")
        block, marker, _ = rest.partition("\n---")
        if not marker:
            return None
        try:
            document = yaml.safe_load(block)
        except yaml.YAMLError:
            return None
        return document if isinstance(document, dict) else None

    def view(self, workitem_ref):
        manifest = self.store.get(workitem_ref)
        return {"workitem": manifest,
                "execution": self.execution(workitem_ref),
                "context": self.context_state(manifest),
                # concerns crossed with their latest judgment. Included in the
                # view because both a result query and a next-action query
                # need it, and it's purely derived - leaving it out would
                # force every caller to flatten the ledger itself, which
                # would be the real duplication
                "concerns": self.concern_table(manifest)}

    # cancel was removed. Its successor is a transition method on the
    # manager; its four runtime preconditions go through a port, wired up
    # in one place shared by both the live path and the offline selftest

    def _load_artifact_index(self, artifact_index_ref):
        """Reads the artifact index from the storage work unit; no longer accepts
the older repo-reference address form."""
        if not isinstance(artifact_index_ref, str):
            raise WorkItemValidationError("artifact_index_ref must be a string")
        if not artifact_index_ref.startswith("work://"):
            raise WorkItemValidationError("invalid artifact_index_ref")
        resolve = _PORTS.get("memory_resolve")
        if resolve is None:
            raise WorkItemValidationError("Memory resolver unavailable")
        path = resolve(artifact_index_ref)
        if path is None:
            raise WorkItemValidationError("invalid artifact_index_ref")
        try:
            with open(path, encoding="utf-8") as stream:
                return yaml.safe_load(stream) or {}
        except (OSError, yaml.YAMLError) as error:
            raise WorkItemValidationError("Artifact Index unreadable: %s" % error) from error

    # accept was removed. Its successor is a transition method on the
    # manager; its four runtime preconditions go through a port, wired up
    # in one place shared by both the live path and the offline selftest
