"""Operation interface for the Goal domain, and the `goal-manager` profile definition.

The only port is egress: the `area_record` / `goal_record` allowlists. Egress
trimming is brain-mcp's cross-cutting security boundary, belongs to no single
citizen, and is therefore a permanent port rather than a transitional piece.

The read surface reads this domain's own truth, not project's derived view — a
citizen reads its own truth. The two sort rules from that view are reproduced here
(`areas` by `(-budget, slug)`, `goals` by `(area, slug)`), so the read output is
byte-identical.
"""
from datetime import datetime, timezone

from domain import (CitizenError, Manager, ValidatorSpec, cas, compile, document, read,
                    write)
from domain import HumanConfirmation
from goal.context import GoalContext
from goal.model import Area, Focus, Goal

# ── Post-write validation; the base resolves by name, not a hardcoded path ──
# Both gates must pass: goal's own shape check plus project's cross-table check.
GOAL_VALIDATOR = ValidatorSpec("goal", ("goal/goal-ops/validate_goal_objects.py",))
PROJECT_VALIDATOR = ValidatorSpec(
    "project", ("project/project-ops/validate_project_objects.py",))
_WRITE_VALIDATORS = (GOAL_VALIDATOR, PROJECT_VALIDATOR)

# Refresh the derived view after a successful write.
#
# This refreshes *project's* view — a deliberate cross-domain edge: `goal/` has no
# `materialize/` of its own and reuses project's compiler pipeline. Once goal has
# its own compiler, this should point at it.
def _now():
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _server(existing, expected_revision):
    if existing is not None and expected_revision is None:
        raise CitizenError("expected_revision is required for an existing object")
    now = _now()
    return {"owner_ref": (existing or {}).get("owner_ref") or "principal://founder",
            "revision": 1 if existing is None else expected_revision + 1,
            "created_at": (existing or {}).get("created_at") or now,
            "updated_at": now}


# ── Ports ───────────────────────────────────────────────────────────────────
# Only egress: egress trimming is brain-mcp's cross-cutting security boundary and
# belongs to no single citizen.
_PORTS = {"area_record": None, "goal_record": None, "context_pack": None,
          "session_envelope": None}


def configure_ports(**kw):
    """brain-mcp injects the egress trimmer at registration time."""
    _PORTS.update({k: v for k, v in kw.items() if k in _PORTS})


def _row(cls, key):
    """Fetch one raw row, not dereferenced. The write path merges against the old value
    and does not need an object."""
    return next((r for r in cls.rows() if r.get(cls.__key__) == key), None)


def _shape(kind, row):
    port = _PORTS.get(kind)
    if port is None:
        raise CitizenError("%s port is not configured" % kind)
    return port(row)


def _sorted_areas():
    """Same rule as the projects view: budget descending, most important first."""
    return sorted(Area.rows(), key=lambda a: (-int(a.get("budget") or 0), a.get("slug") or ""))


def _sorted_goals():
    """Same rule as the projects view: goals of one area stay together."""
    return sorted(Goal.rows(), key=lambda g: (g.get("area") or "", g.get("slug") or ""))


class GoalManager(Manager, owns=[Area, Goal, Focus], context=GoalContext(),
                  profile="goal-manager", domain="goal",
                  manifest={
                      # Only what the class cannot state about itself; anything derivable stays out.
                      "title": "Goal",
                      "summary": "OC Area、Goal 与 Focus 的注意力声明域。",
                      "truth_kind": "sqlite-store",
                      "truth_paths": ["storage://oc.object-db#area",
                                      "storage://oc.object-db#goal",
                                      "storage://oc.object-db#focus"],
                      # No `truth_extra_paths`: with `Focus` in `owns`, its path is
                      # derived from `Focus.__store__`.
                      "public_read_boundary": "goal/model.py",
                      "providers": ["brain-mcp/domains/goal/goal_resources.py"],
                      "api_bindings": ["brain-mcp/app/goal_resources_api.py"],
                      "mutation_api_binding": "brain-mcp/app/declare_api.py",
                      "hand": "hermes",
                      "skills": ["goal-governance"],
                      # validate derives from OperationSpec.validators; only the
                      # non-write-path checkup stays here.
                      "ops": {"checkup": ["python3 project/project-ops/checkup.py"]},
                      "commands": [{"name": "ocgoal", "purpose": "explicit-domain-entry",
                                    "phases": ["inspect", "review", "propose",
                                               "mutate", "validate"],
                                    "status": "implemented"}],
                      "disclosure_l2": ["goal://focus", "area://index", "goal://index",
                                        "goal://{goal}/context", "goal://{goal}/session"],
                  }):
    """OC's attention declaration domain: areas (never end, hold a quota) and goals
    (have an end, hold criteria).

    Delivers: draft Goal/Area declaration changes, or the validation report after
    `goal_upsert`/`area_upsert`. Does not change human-judgement fields such as
    budget/status, does not treat a hand's thread goal as an OC Goal, and does not
    touch Project execution state.
    """

    # ── @read ────────────────────────────────────────────────────────────
    # Definition order load-bears: `resources/list` sorts static addresses in
    #    definition order, then template instances in definition order. Do not
    #    reorder these five methods.
    @read(address="area://index", name="area-index",
          title="OC area declaration index", list_title="领域声明索引")
    def areas(self):
        """Area roster: quotas and maintenance standards."""
        records = [_shape("area_record", a) for a in _sorted_areas()]
        return {"count": len(records),
                "active_budget_sum": sum(r.get("budget") or 0 for r in records
                                         if r.get("status") == "active"),
                "areas": records}

    @read(address="goal://index", name="goal-index",
          title="OC goal declaration index", list_title="目标声明索引")
    def goals(self):
        """Goal roster: horizons and success criteria."""
        records = [_shape("goal_record", g) for g in _sorted_goals()]
        return {"count": len(records), "goals": records}

    @read(address="goal://focus", name="goal-focus", visibility="founder",
          title="Current OC focus declaration", list_title="当前焦点声明", priority=0.9)
    def focus(self):
        """The current main thread and not-doing list (founder-only)."""
        # `read()`, not `current()`: `Document.current()` returns an object while
        #    this read surface's contract is the raw mapping. Switching would
        #    silently change the `goal://focus` payload shape.
        return Focus.read()

    @read(address="area://{area}", name="area-declaration",
          title="OC area declaration",
          listing=lambda: [(a["slug"], "领域声明 · %s" % (a.get("title") or a["slug"]))
                           for a in _sorted_areas() if a.get("slug")])
    def area(self, area: str):
        """One area declaration."""
        for row in _sorted_areas():
            if row.get("slug") == area:
                return _shape("area_record", row)
        raise KeyError("area://%s" % area)

    @read(address="goal://{goal}", name="goal-declaration",
          title="OC goal declaration",
          listing=lambda: [(g["slug"], "目标声明 · %s" % (g.get("title") or g["slug"]))
                           for g in _sorted_goals() if g.get("slug")])
    def goal(self, goal: str):
        """One goal declaration."""
        for row in _sorted_goals():
            if row.get("slug") == goal:
                return _shape("goal_record", row)
        raise KeyError("goal://%s" % goal)

    @read(address="goal://{goal}/context", name="goal-context",
          title="Compiled Goal context")
    def goal_context(self, goal: str, visibility="founder"):
        """One deterministic Goal ContextPack with referenced bodies left unloaded."""
        port = _PORTS.get("context_pack")
        if port is None:
            raise CitizenError("Goal context compiler is not configured")
        return port(GoalContext(), Goal.get(goal), visibility)

    @read(address="goal://{goal}/session", name="goal-session",
          title="Compiled Goal session")
    def goal_session(self, goal: str, visibility="founder"):
        """Compile the selected Goal through the shared SessionEnvelope boundary."""
        row = next((item for item in _sorted_goals() if item.get("slug") == goal), None)
        if row is None:
            raise KeyError("goal://%s/session" % goal)
        port = _PORTS.get("session_envelope")
        if port is None:
            raise CitizenError("Goal session compiler is not configured")
        return port(GoalContext(), Goal.get(goal), visibility, _shape("goal_record", row))

    # ── @write ───────────────────────────────────────────────────────────
    #
    # The five common steps (lock, read old value, text-surgery write, revalidate,
    # whole-file rollback on failure) live in `Citizen.upsert`. A method body
    # carries only this domain's own rules.
    @write(target=Goal, fields=("why", "area", "title", "horizon", "success"),
           precondition=cas(),
           approval=HumanConfirmation, revalidate=_WRITE_VALIDATORS,
           writes=("storage://oc.object-db#goal",))
    def goal_upsert(self, slug: str, why: str, area: Area | None = None,
                    title: str | None = None, horizon: str | None = None,
                    success: list[str] | None = None,
                    expected_revision: int | None = None):
        """Create or change a goal declaration — the layer that has an end.
        `status` cannot be set here (done or abandoned is the founder's judgement);
        budget lives on the area. `area` is the owning area: single-valued and
        required on create."""
        existing = _row(Goal, slug)
        # On create, `area` is required and must be in the active closed set. The
        # schema enum already stops the model; this stops a direct call that
        # bypasses the schema. Both layers are needed.
        resolved = getattr(area, "key", area) or (existing or {}).get("area")
        active = Area.keys(status="active")
        if not resolved:
            raise CitizenError(
                "goal 意图缺 area —— 目标必须归属一个领域(active:%s)" % sorted(active))
        if resolved not in active:
            raise CitizenError(
                "goal 的 area '%s' 不在 active 领域闭集(允许 %s)" % (resolved, sorted(active)))

        result = Goal.upsert(slug, {
            "area": resolved,
            "title": title or (existing or {}).get("title") or slug,
            "why": why,
            "horizon": horizon,
            "success": list(success) if success is not None else None,
        }, expected=expected_revision, server=_server(existing, expected_revision))
        entry = result["entry"]
        return {"ok": True, "file": result["file"], "slug": slug,
                "created": result["created"],
                "area": entry.get("area"), "status": entry["status"]}

    @write(target=Area, fields=("why", "title", "standard", "objects"),
           precondition=cas(),
           approval=HumanConfirmation, revalidate=_WRITE_VALIDATORS,
           writes=("storage://oc.object-db#area",))
    def area_upsert(self, slug: str, why: str, title: str | None = None,
                    standard: str | None = None, objects: list[str] | None = None,
                    expected_revision: int | None = None):
        """Create or change an area declaration — the layer that never ends and holds a
        quota. `budget` and `status` cannot be set here: they are the denominator
        this domain is measured against, and the party being measured must not
        change its own denominator. A create is always budget=0 / status=paused;
        activation is a founder edit."""
        existing = _row(Area, slug)
        result = Area.upsert(slug, {
            "title": title or (existing or {}).get("title") or slug,
            "why": why,
            "standard": standard,
            "objects": list(objects) if objects is not None else None,
        }, expected=expected_revision, server=_server(existing, expected_revision))
        entry = result["entry"]
        return {"ok": True, "file": result["file"], "slug": slug,
                "created": result["created"],
                "budget": entry["budget"], "status": entry["status"]}

    # ── @document ────────────────────────────────────────────────────────
    @document(target=Focus, fields=("main_thread", "week_top", "not_doing"),
              approval=HumanConfirmation, revalidate=_WRITE_VALIDATORS,
              writes=("storage://oc.object-db#focus",))
    def focus_update(self, main_thread: str | None = None,
                     week_top: list[str] | None = None,
                     not_doing: list[str] | None = None):
        """Change the current attention declaration — one per system, founder-only.

        Not given means not touched, not "keep the old value": this operation only
        edits an existing document and never creates, so `None` means unmentioned.
        Clearing an item requires an explicit empty value (`[]` or `""`); omitting
        it will not delete it, and the hand's LLM calls against this rule directly.

        Stricter than `goal_upsert` / `area_upsert`: with all three omitted the call
        is rejected, so an empty call neither clears the focus nor produces a
        pointless approval and write.
        """
        if main_thread is None and week_top is None and not_doing is None:
            raise CitizenError(
                "focus_update 至少要给一项 —— 空调用不改任何东西,"
                "要清空某项请给显式空值([] 或 \"\")")
        return Focus.patch({"main_thread": main_thread,
                            "week_top": week_top,
                            "not_doing": not_doing})

    @write(target=Goal, fields=("context",), precondition=cas(),
            approval=HumanConfirmation, revalidate=_WRITE_VALIDATORS,
            writes=("storage://oc.object-db#goal",))
    def goal_context_update(self, slug: str, context: dict,
                            expected_revision: int):
        """Narrow one Goal context configuration under host-level CAS."""
        existing = _row(Goal, slug)
        if existing is None:
            raise KeyError("goal://%s" % slug)
        result = Goal.upsert(slug, {"context": context}, expected=expected_revision,
                             server=_server(existing, expected_revision))
        return {"ok": True, "slug": slug, "revision": result["entry"]["revision"]}

    # ── @compile ─────────────────────────────────────────────────────────
    @compile(gate=lambda mgr: bool(Goal.rows()), status="planned")
    def review(self):
        """The material for reviewing the Project→Area→Goal chain: broken links, expired
        horizons, unsupported goals, misallocated budget.

        Material only, never a conclusion: the join is deterministic and happens on
        the server, the judgement is the model's job.
        """
        raise NotImplementedError(
            "review 的方法体不在打样范围(ADR 0103 §不在本次范围)。"
            "本步只落 kind 与反射,让它进 L1 阶段档。")
