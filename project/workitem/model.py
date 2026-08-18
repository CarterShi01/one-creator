"""WorkItem data contract: field shapes, constraints, and invariants.

Field declarations here are the single truth; the JSON Schema is reflected from
them, and the cross-field rules live here rather than in a hand-written schema.

Three things set this citizen apart:

  1. The key is a typed ref, `workitem://<project>/<id>`, not a slug, so
     `key_field=` is declared explicitly.
  2. Half the fields are nested objects — labels, context, execution_policy,
     runtime, ask, and ledger entries each have their own key contract,
     declared with `shape={...}`, which governs keys the way `item=` governs
     array elements.
  3. Truth does not live in this repo. The store is injected: the declaration
     layer states the contract while brain-mcp supplies the implementation, so
     this module can read no instance until brain-mcp has bound one. That is
     deliberate — the declaration layer must not know SQLite exists.

Foreign-key closed sets (project_ref, goal_refs, role_refs, hand_refs,
workflow_refs) stay as parameters of validation_errors(). They require another
domain's live data, and the dependency direction is brain-mcp to domain to
citizen; reversing it creates a cycle. As with Project.area, the manager injects
them on the write path.

Dependencies: stdlib + PyYAML.
"""
from domain import (Citizen, ContextConfig, ContextContractError, InjectedStore,
                    context_config_field, default_context_config, derived, field,
                    invariant, item, nonempty, server_managed, transition_only)

# ── Ref shapes ──────────────────────────────────────────────────────────────
SLUG = r"^[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$"
WORKITEM_ID = r"^wi_[a-z0-9](?:[a-z0-9._-]{0,126}[a-z0-9])?$"
WORKITEM_REF = (r"^workitem://[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?/"
                r"wi_[a-z0-9](?:[a-z0-9._-]{0,126}[a-z0-9])?$")
PROJECT_REF = r"^project://[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$"
GOAL_REF = r"^goal://[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$"
ROLE_REF = r"^agent://[A-Za-z0-9][A-Za-z0-9._~/-]{0,254}$"
HAND_REF = r"^hand://[A-Za-z0-9][A-Za-z0-9._~/-]{0,254}$"
PRINCIPAL_REF = r"^(?:principal|agent)://[A-Za-z0-9][A-Za-z0-9._~/-]{0,254}$"
PROJECT_SLUG_EXPR = r"[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?"
WORK_UNIT_EXPR = r"wi_[a-z0-9][a-z0-9._-]*-[a-z0-9][a-z0-9-]*"
WORK_REF = r"^work://%s/%s$" % (PROJECT_SLUG_EXPR, WORK_UNIT_EXPR)
WORK_PATH_REF = r"^work://%s/%s/[^ ?#]{1,255}$" % (PROJECT_SLUG_EXPR, WORK_UNIT_EXPR)
# One WorkItem is one Storage Work Unit is one Backlog project: all three share
# the same (project, unit) pair. A board ref never stores a single-segment id.
BOARD_REF = r"^kanban://%s/%s$" % (PROJECT_SLUG_EXPR, WORK_UNIT_EXPR)
CARD_REF = (r"^kanban://%s/%s/"
            r"[A-Za-z0-9][A-Za-z0-9._~-]{0,127}$") % (
                PROJECT_SLUG_EXPR, WORK_UNIT_EXPR)
WORKFLOW_REF = r"^workflow://[a-z0-9](?:[a-z0-9._-]{0,126}[a-z0-9])?$"
SLUG_VALUE = SLUG
LEDGER_REF = r"^(new|(?:success|constraint|premise|not_this):[0-9]{1,3})$"

ARTIFACT_INDEX_REF = (r"^work://%s/%s/artifact-index\.yaml$" %
                      (PROJECT_SLUG_EXPR, WORK_UNIT_EXPR))

# ── The label dimensions, reconciled against project/workitem/core/labels.yaml ──────
KINDS = ("requirement", "feature", "bugfix", "research", "experiment", "decision",
         "operation", "maintenance", "migration", "incident", "security", "compliance",
         "documentation", "refactor", "performance", "quality", "support", "content",
         "growth", "integration", "automation", "deprecation", "procurement", "governance")
INTENTS = ("build", "repair", "validate", "learn", "decide", "operate", "protect",
           "simplify", "communicate", "grow")
SOURCES = ("founder", "customer", "partner", "agent", "monitor", "schedule",
           "workflow", "incident", "external")
IMPACTS = ("critical", "high", "medium", "low", "negligible")
URGENCIES = ("immediate", "soon", "normal", "whenever")
RISKS = ("critical", "high", "medium", "low", "none")
HORIZONS = ("today", "this-week", "this-cycle", "this-quarter", "later")

LEDGER_IDENTITY = ("ref", "verdict", "one_line", "card_ref")
CONCERN_SOURCES = (("success", "success_criteria", None),
                   ("constraint", "constraints", None),
                   ("premise", "premises", "ask"),
                   ("not_this", "not_this", "ask"))
_LEDGER_TARGETS = {"success": ("success_criteria", None),
                   "constraint": ("constraints", None),
                   "premise": ("premises", "ask"),
                   "not_this": ("not_this", "ask")}


class WorkItem(Citizen,
               store=InjectedStore("workitem", key="ref"),
               key="ref",
               # The storage column is `ref` while the tool parameter is
               # `workitem_ref`. Keeping them separate stops a storage detail
               # from leaking out as a breaking rename.
               key_param="workitem_ref",
               key_field=field(nonempty=True, pattern=WORKITEM_REF)):
    """A unit of business work: scope, acceptance criteria, concern ledger, and the
    binding to an execution graph.

    The key is `workitem://<project>/<id>`, not `id`. Both are globally unique,
    but the ref carries a project partition and the bare id does not — looking up
    by id means scanning every row and failing closed on a collision. Keying by
    ref removes that path entirely.
    """

    # Declaration order is persistence order. Reordering changes the bytes
    # written to disk.
    schema_version: int = server_managed(1, choices=(1,))
    id: str = server_managed(None, pattern=WORKITEM_ID)
    project_ref: str = field(pattern=PROJECT_REF)
    title: str = nonempty(maxlen=160)
    objective: str = nonempty(maxlen=8000)
    goal_refs: list = field(factory=list, maxitems=64, uniqueitems=True,
                            item=item(pattern=GOAL_REF))
    success_criteria: list = nonempty(factory=list, maxitems=64,
                                      item=item(minlen=1, maxlen=2000))
    constraints: list = field(factory=list, maxitems=64,
                              item=item(minlen=1, maxlen=2000))
    # `ask` defaults to None rather than {}: never having run ask differs from
    # running it and extracting nothing, and collapsing the first into the
    # second loses the fact that this work has no anchor.
    #
    # Nested keys carry two distinct concepts. `required=` means the key must be
    # present; `annotation=X | None` means the value may be null. Declaring
    # required without a nullable annotation rejects a legal `revision: null` as
    # a missing required key.
    ask: dict | None = field(shape={
        "verbatim": field(maxlen=8000, annotation=str),
        "premises": field(maxitems=32, annotation=list,
                          item=item(minlen=1, maxlen=2000, annotation=str)),
        "not_this": field(maxitems=32, annotation=list,
                          item=item(minlen=1, maxlen=2000, annotation=str)),
    })
    # The ledger is append-only, written by @append. `at` and `acked` are
    # server-managed at the element level; only the shape is declared here.
    ledger: list = field(factory=list, maxitems=512, item=item(
        annotation=dict,
        shape={
            "ref": field(pattern=LEDGER_REF, annotation=str),
            "verdict": field(choices=("met", "shifted", "broken", "new"), annotation=str),
            "one_line": field(minlen=1, maxlen=600, annotation=str),
            "evidence_ref": field(minlen=1, maxlen=400, annotation=str | None),
            "card_ref": field(pattern=CARD_REF, annotation=str | None),
            "acked": field(annotation=bool | None),
            "at": field(minlen=1, maxlen=64, annotation=str),
        },
        required=("ref", "verdict", "one_line", "at")))
    labels: dict = field(shape={
        "kind": field(choices=KINDS, annotation=str),
        "intent": field(choices=INTENTS, annotation=str),
        "source": field(choices=SOURCES, annotation=str),
        "impact": field(choices=IMPACTS, annotation=str),
        "urgency": field(choices=URGENCIES, annotation=str),
        "risk": field(choices=RISKS, annotation=str),
        "horizon": field(choices=HORIZONS, annotation=str),
        "tags": field(maxitems=32, uniqueitems=True, annotation=list,
                      item=item(minlen=1, maxlen=64, pattern=SLUG_VALUE, annotation=str)),
    }, required=("kind", "intent", "source", "impact", "urgency", "risk",
                 "horizon", "tags"))
    context: dict = context_config_field(server_managed=True)
    execution_policy: dict = field(shape={
        "coordinator_role_ref": field(pattern=ROLE_REF, annotation=str | None),
        "required_role_refs": field(maxitems=64, uniqueitems=True, annotation=list,
                                    item=item(pattern=ROLE_REF, annotation=str)),
        "allowed_role_refs": field(maxitems=128, uniqueitems=True, annotation=list,
                                   item=item(pattern=ROLE_REF, annotation=str)),
        "preferred_hand_refs": field(maxitems=32, uniqueitems=True, annotation=list,
                                     item=item(pattern=HAND_REF, annotation=str)),
        "allowed_hand_refs": field(maxitems=64, uniqueitems=True, annotation=list,
                                   item=item(pattern=HAND_REF, annotation=str)),
        "workflow_ref": field(pattern=WORKFLOW_REF, annotation=str | None),
        # 由 manager 从 autonomy + labels 编译；Runner/Driver 只能消费和收窄。
        # optional 是为既有 durable WorkItem 的滚动升级兼容；所有新建/更新都会补齐。
        "tool_policy": field(annotation=dict | None, shape={
            "version": field(choices=(1,), annotation=int),
            "filesystem": field(choices=("read-only", "workspace-write"), annotation=str),
            "shell": field(annotation=bool),
            "network": field(annotation=bool),
            "derived_from": field(annotation=dict, shape={
                "autonomy": field(minlen=1, maxlen=32, annotation=str),
                "risk": field(minlen=1, maxlen=32, annotation=str),
                "intent": field(minlen=1, maxlen=32, annotation=str),
                "kind": field(minlen=1, maxlen=32, annotation=str),
            }, required=("autonomy", "risk", "intent", "kind")),
        }, required=("version", "filesystem", "shell", "network", "derived_from")),
    }, required=("coordinator_role_ref", "required_role_refs", "allowed_role_refs",
                 "preferred_hand_refs", "allowed_hand_refs", "workflow_ref"))
    # Execution-graph binding. No tool can change it: bind_root and live kanban
    # state write it.
    runtime: dict = server_managed(None, shape={
        "board_ref": field(pattern=BOARD_REF, annotation=str),
        "root_card_ref": field(pattern=CARD_REF, annotation=str | None),
        "binding_state": field(choices=("pending", "bound", "failed"), annotation=str),
        "last_error": field(minlen=1, maxlen=500, annotation=str | None),
    }, required=("board_ref", "root_card_ref", "binding_state", "last_error"))
    # Written only by the accept transition: it is that transition's evidence,
    # not editable data.
    artifact_index_ref: str | None = transition_only(None, pattern=ARTIFACT_INDEX_REF)
    status: str = transition_only("active", choices=("active", "accepted", "canceled"))
    created_by_ref: str = server_managed(None, pattern=PRINCIPAL_REF)
    # Provenance is not identity: written by the planning path, never patched.
    planner_ref: str | None = server_managed(None, pattern=ROLE_REF)
    autonomy: str | None = field(choices=("mode-a", "mode-b"))
    created_at: str = server_managed(None, nonempty=True)
    updated_at: str = server_managed(None, nonempty=True)
    revision: int = server_managed(1, minimum=1)

    # ── Derived views, never stored ─────────────────────────────────────────
    @derived
    def open_concerns(self):
        """Unacked `broken` entries — the fifth kind of attention `/next` surfaces.

        Unlike the other four it does not ask for work, it asks for a change of
        mind: a judgement you wrote down has been overturned by reality. This is
        the only moment during execution when asking the wrong question becomes
        visible, so it must interrupt.
        """
        out = []
        for index, entry in enumerate(self.ledger or []):
            if entry.get("verdict") == "broken" and not entry.get("acked"):
                out.append({"index": index, **{k: entry.get(k) for k in
                                               ("ref", "one_line", "evidence_ref",
                                                "card_ref", "at")}})
        return out

    @derived
    def concern_table(self):
        """Concerns against their latest verdict — the table `/result` renders.

        Each ref takes the last entry by `at` as its current state. The full
        history stays in the ledger: this table is a view, the ledger is truth.
        """
        latest, appeared = {}, []
        for entry in self.ledger or []:
            ref = entry.get("ref")
            if ref == "new":
                appeared.append(entry)
                continue
            previous = latest.get(ref)
            if previous is None or str(entry.get("at") or "") >= str(previous.get("at") or ""):
                latest[ref] = entry
        rows = []
        for prefix, name, container in CONCERN_SOURCES:
            holder = (self.ask or {}) if container else self
            values = (holder.get(name) if isinstance(holder, dict)
                      else getattr(holder, name, None)) or []
            for index, text in enumerate(values):
                ref = "%s:%d" % (prefix, index)
                entry = latest.get(ref) or {}
                rows.append({"ref": ref, "kind": prefix, "text": text,
                             "verdict": entry.get("verdict"),
                             "one_line": entry.get("one_line"),
                             "evidence_ref": entry.get("evidence_ref"),
                             "card_ref": entry.get("card_ref")})
        return {"concerns": rows, "surfaced": appeared,
                "unanswered": [r["ref"] for r in rows if r["verdict"] is None],
                "open_broken": self.open_concerns}

    def _concerns(self, prefix):
        """The array a ledger ref prefix points at, used by the anchor gate."""
        name, container = _LEDGER_TARGETS[prefix]
        if container:
            holder = getattr(self, container, None)
            return (holder.get(name) or []) if isinstance(holder, dict) else []
        return getattr(self, name, None) or []

    # ── Invariants: cross-field rules a schema cannot express ───────────────
    #
    # Foreign-key closed sets are not here; they need another domain's live
    # data. See the module docstring.

    @invariant()
    def ledger_rows_are_anchored(self):
        """Every ledger row must anchor to a concern the person actually wrote.

        A schema can pin each row's shape but not who the row is answering. An
        unanchored row is a report about what the agent did instead of what the
        person cared about, which is the failure this ledger exists to prevent.
        """
        for position, entry in enumerate(self.ledger or []):
            if not isinstance(entry, dict):
                continue
            ref, verdict = str(entry.get("ref") or ""), entry.get("verdict")
            label = "ledger[%d]" % position
            if verdict == "new" and ref != "new":
                raise AssertionError("%s verdict 'new' 要求 ref 'new'" % label)
            if ref == "new" and verdict != "new":
                raise AssertionError("%s ref 'new' 要求 verdict 'new'" % label)
            if ref != "new":
                prefix, _, index = ref.partition(":")
                if prefix not in _LEDGER_TARGETS:
                    raise AssertionError("%s 未知的台账 ref 前缀:%s" % (label, prefix))
                if not (index.isdigit() and int(index) < len(self._concerns(prefix))):
                    raise AssertionError("%s 台账 ref 越界:%s" % (label, ref))
            if entry.get("acked") and verdict != "broken":
                raise AssertionError("%s 只有 broken 条目能被 ack" % label)

    @invariant()
    def counter_examples_are_not_restatements(self):
        """`ask.not_this` must not restate `success_criteria`.

        The cheapest way to fake a counter-example is to paraphrase the positive
        one. This catches that shape with no false positives.
        """
        if not isinstance(self.ask, dict):
            return
        restated = sorted(set(self.ask.get("not_this") or [])
                          & set(self.success_criteria or []))
        if restated:
            raise AssertionError("ask.not_this 不许复述 success_criteria:%s" % restated)

    @invariant()
    def role_allow_list_is_consistent(self):
        """With an allow-list, required roles must be a subset and the coordinator must
        be in it.

        An allow-list missing a required role means the work can never be
        dispatched, and that contradiction would otherwise surface only when
        dispatch fails. On the write path it is rejected at creation.
        """
        policy = self.execution_policy or {}
        required = set(policy.get("required_role_refs") or [])
        allowed = set(policy.get("allowed_role_refs") or [])
        coordinator = policy.get("coordinator_role_ref")
        if allowed and not required <= allowed:
            raise AssertionError("required_role_refs 必须是 allowed_role_refs 的子集")
        if coordinator and allowed and coordinator not in allowed:
            raise AssertionError("coordinator_role_ref 必须属于 allowed_role_refs")

    @invariant()
    def hand_allow_list_is_consistent(self):
        policy = self.execution_policy or {}
        preferred = set(policy.get("preferred_hand_refs") or [])
        allowed = set(policy.get("allowed_hand_refs") or [])
        if allowed and not preferred <= allowed:
            raise AssertionError("preferred_hand_refs 必须是 allowed_hand_refs 的子集")

    @invariant()
    def refs_belong_to_the_project(self):
        """The required Work Unit source owns all execution-location projections."""
        slug = str(self.project_ref or "").replace("project://", "", 1)
        prefix = "work://%s/" % slug
        own_unit_prefix = "%s%s-" % (prefix, self.id or "")
        try:
            unit_ref = work_unit_ref(self.context)
        except ContextContractError as error:
            raise AssertionError(str(error)) from error
        if self.project_ref and not unit_ref.startswith(prefix):
            raise AssertionError("work-unit source must belong to project_ref")
        if self.id and not unit_ref.startswith(own_unit_prefix):
            raise AssertionError("work-unit source must use the WorkItem id")
        for name, value in (("work-unit source", unit_ref),
                            ("artifact_index_ref", self.artifact_index_ref or "")):
            if ".." in value.split("/"):
                raise AssertionError("%s cannot contain path traversal" % name)
        expected_index = artifact_index_ref_for_work_unit(unit_ref)
        if self.artifact_index_ref and self.artifact_index_ref != expected_index:
            raise AssertionError("artifact_index_ref must belong to the Work Unit")

    @invariant()
    def runtime_binding_is_coherent(self):
        """Three-way consistency between binding_state, root_card_ref, and last_error.

        The board and the Context unit must share one (project, unit). That is a
        stable identity, not a physical mapping bind_root improvises, and any
        inconsistency is rejected when the WorkItem is written.
        """
        runtime = self.runtime or {}
        board = runtime.get("board_ref")
        try:
            expected_board = board_ref_for_work_unit(work_unit_ref(self.context))
        except ContextContractError as error:
            raise AssertionError(str(error)) from error
        root = runtime.get("root_card_ref")
        binding = runtime.get("binding_state")
        last_error = runtime.get("last_error")
        if board != expected_board:
            raise AssertionError("runtime.board_ref must use the Work Unit project and unit")
        if root and not str(root).startswith(str(board or "") + "/"):
            raise AssertionError("runtime.root_card_ref 必须属于 runtime.board_ref")
        if binding == "pending" and root is not None:
            raise AssertionError("pending 的 WorkItem 不该有 root_card_ref")
        if binding == "bound" and root is None:
            raise AssertionError("bound 的 WorkItem 必须有 root_card_ref")
        if binding == "bound" and last_error is not None:
            raise AssertionError("bound 的 WorkItem 不该留着 last_error")
        if binding == "failed" and not last_error:
            raise AssertionError("failed 的 WorkItem 必须有 last_error")

    @invariant()
    def accepted_requires_evidence(self):
        """Two hard preconditions for the accepted terminal state: the root Card is
        bound, and the Artifact Index exists."""
        if self.status != "accepted":
            return
        if (self.runtime or {}).get("binding_state") != "bound":
            raise AssertionError("accepted 的 WorkItem 需要一张绑好的 root Card")
        if not self.artifact_index_ref:
            raise AssertionError("accepted 的 WorkItem 需要 artifact_index_ref")


def ledger_key(entry):
    """Ledger dedupe key, shared by @append and the read side."""
    return tuple(entry.get(name) for name in LEDGER_IDENTITY)


def work_unit_ref(context):
    """Return the sole required Work Unit source from a WorkItem ContextConfig."""
    config = ContextConfig.from_mapping(context, host_kind="workitem")
    rows = [row for row in config.sources
            if row.get("id") == "work-unit" and row.get("kind") == "work-unit"
            and row.get("required") is True and not row.get("disabled")]
    if len(rows) != 1 or not rows[0].get("ref"):
        raise ContextContractError(
            "WorkItem context requires exactly one required work-unit source")
    ref = str(rows[0]["ref"])
    if not __import__("re").fullmatch(WORK_REF, ref):
        raise ContextContractError("invalid Work Unit ref: %s" % ref)
    return ref


def workitem_context_config(unit_ref):
    """Build the persisted WorkItem ContextConfig with one required Work Unit."""
    config = default_context_config(memory_scopes=("project",),
                                    inheritance=("project", "goals"))
    config["sources"] = [{"id": "work-unit", "kind": "work-unit",
                          "ref": unit_ref, "required": True}]
    ContextConfig.from_mapping(config, host_kind="workitem")
    return config


def board_ref_for_work_unit(unit_ref):
    """Project a Work Unit identity onto its one Backlog board ref.

    Accepts only `work://<project>/<unit>`; a missing or extra segment is
    rejected rather than guessed at.
    """
    text = str(unit_ref or "")
    if text.startswith("work://"):
        tail = text[len("work://"):]
        parts = tail.split("/", 1)
    else:
        return None
    if len(parts) != 2 or not all(parts) or "/" in parts[1]:
        return None
    return "kanban://%s/%s" % (parts[0], parts[1])


def artifact_index_ref_for_work_unit(unit_ref):
    """Return the canonical Artifact Index address for one Work Unit."""
    if board_ref_for_work_unit(unit_ref) is None:
        raise ContextContractError("invalid Work Unit ref: %s" % unit_ref)
    return "%s/artifact-index.yaml" % unit_ref


def workitem_ref(project_ref, workitem_id):
    """`project://<slug>` plus `wi_<id>` to the key. The only place this is composed."""
    slug = str(project_ref or "").replace("project://", "", 1)
    return "workitem://%s/%s" % (slug, workitem_id)


__all__ = ["WorkItem", "artifact_index_ref_for_work_unit", "board_ref_for_work_unit",
           "ledger_key", "work_unit_ref", "workitem_context_config", "workitem_ref",
           "LEDGER_IDENTITY",
           "CONCERN_SOURCES", "WORKITEM_REF", "WORKITEM_ID"]
