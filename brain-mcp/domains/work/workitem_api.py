"""MCP binding for business-level WorkItem operations."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

try:
    from mcp.server.fastmcp import Context
except ModuleNotFoundError:
    Context = object

import persona as PERSONA
import principal_ctx as PC
import mutation_contract as MUTATION
import workitem_resources
import workitem_service
from workitem_errors import WorkItemError, WorkItemNotFound


def _principal_ref(principal):
    value = str(principal or "founder").strip()
    return value if "://" in value else "principal://%s" % value


def _ref_owner(ref):
    """Extracts the short name from a principal or agent ref; returns an
empty string if it can't."""
    text = str(ref or "")
    for scheme in ("principal://", "agent://"):
        if text.startswith(scheme):
            return text[len(scheme):]
    return ""


def caller_ref(register_principal):
    """This call's own attribution ref.

    Prefers the request-scoped identity, falling back to the
    registration-time principal, a process-level environment value.

    Why the fallback is kept rather than failing closed the way the
    session surface does: the WorkItem surface still has a private,
    local stdio call path (a hand connecting directly with no HTTP
    headers, so no request-scoped identity header exists at all). On
    that path the process-level principal is the correct answer — it's
    decided by deployment topology, never specified by the caller, and
    can't be forged. The session surface has no such path, so it can
    simply raise instead.
    """
    return _principal_ref(PC.current_or(None) or register_principal)


def _owned_by(manifest, owner):
    """Whether this WorkItem belongs to owner.

    The attribution key is created_by_ref, required by the schema. If a
    new call path ever produces a value this can't resolve, that
    WorkItem violates a current invariant and this fails closed rather
    than guessing an owner.
    """
    return _ref_owner(manifest.get("created_by_ref")) == owner


def _error(error):
    message = "WorkItem not found" if isinstance(error, WorkItemNotFound) else str(error)
    return {"ok": False, "error": {"code": error.code, "message": message}}


def _citizen_code(error):
    """Maps a citizen exception family to a workitem error code. Returns
None for anything unrecognized, leaving it to the caller's own fallback."""
    try:
        from domain import CitizenError, CitizenNotFound, ConflictError, InvariantError
    except Exception:                             # noqa: BLE001
        return None
    if isinstance(error, CitizenNotFound):
        return "not-found"
    if isinstance(error, ConflictError):
        return "conflict"
    if isinstance(error, (InvariantError, CitizenError)):
        return "validation"
    return None


def register(mcp, *, io, principal, role, service=None, tools=None):
    service_instance = service
    allowed = set(tools or PERSONA.WORKITEM_INTENTS)

    def expose(name):
        return mcp.tool() if name in allowed else (lambda fn: fn)

    def resolve_service():
        nonlocal service_instance
        if service_instance is None:
            service_instance = workitem_service.WorkItemService()
        return service_instance

    async def invoke(method, *args, **kwargs):
        try:
            return await io(getattr(resolve_service(), method), *args, **kwargs)
        except WorkItemError as error:
            return _error(error)
        except Exception as error:  # noqa: BLE001 -- do not expose filesystem/SQLite internals
            return {"ok": False, "error": {
                "code": "workitem-runtime-unavailable",
                "message": "WorkItem runtime is unavailable: %s" % type(error).__name__,
            }}

    async def invoke_citizen(name, **kwargs):
        """The citizen-facing counterpart of the generic invoke: calls a
        WorkItemManager operation, using the exact same outbound error
        contract.

        Used by hand-written facades — their underlying writes have
        already moved into the citizen layer, but the facade itself must
        stay in brain-mcp, since it does two things at once (an
        ownership gate, plus preserving an existing wire shape).

        Deliberately doesn't go through the generic reflector call path:
        that path would use the operation name as the mutation name in
        the audit log, while the facade is already wrapped one layer up
        in its own mutation-execution call — using the reflector's path
        too would mean one call producing two audit entries under two
        different names. The manifest registers this facade's own name,
        so that's what the audit log should record; the approval context
        is likewise managed by that outer layer.
        """
        import citizen_reflect as reflect                      # noqa: PLC0415
        from project.workitem.manager import WorkItemManager           # noqa: PLC0415
        try:
            fn = dict(WorkItemManager.methods())[name]
            args = reflect.coerce_args(WorkItemManager, fn, kwargs)
            return await io(WorkItemManager().invoke, name, **args)
        except Exception as error:  # noqa: BLE001
            # reuses the reflector's own outbound error shaping, which
            # translates a WorkItemError itself — the facade and the
            # reflector must produce identical error shapes, otherwise
            # the same failure looks different depending on which path
            # it came out through
            return _shape(error)

    @expose("workitem_get")
    async def workitem_get(workitem_ref: str, ctx: Optional[Context] = None) -> dict:
        """Read one of **your** WorkItems plus a bounded execution summary derived from its
        Backlog root graph and runtime events.

        Someone else's WorkItem returns the same `workitem-not-found` as a nonexistent one —
        no existence oracle.
        """
        result = await invoke("view", workitem_ref)
        if result.get("ok") is False:
            return result
        owner = _ref_owner(caller_ref(principal))
        manifest = result.get("workitem") or {}
        if owner and not _owned_by(manifest, owner):
            return _error(WorkItemNotFound(workitem_ref))
        return {"ok": True, **result}

    @expose("workitem_list")
    async def workitem_list(project_ref: Optional[str] = None,
                            ctx: Optional[Context] = None) -> dict:
        """List **your own** WorkItem business manifests; Task progress remains a derived
        projection.

        Scoped to the caller. Items with no resolvable owner violate the current write
        contract and therefore appear for nobody: guessing an owner is worse than showing nothing.
        """
        result = await invoke("list", project_ref)
        if result.get("ok") is False:
            return result
        owner = _ref_owner(caller_ref(principal))
        if owner:
            kept = [w for w in (result.get("items") or []) if _owned_by(w, owner)]
            dropped = len(result.get("items") or []) - len(kept)
            result = {**result, "items": kept}
            if dropped:
                # explicitly reports "N entries filtered out," never
                # silently — a diagnostic signal for an ownership
                # invariant or visibility issue
                result["filtered_not_mine"] = dropped
        return {"ok": True, **result}

    @expose("workitem_ledger")
    async def workitem_ledger(workitem_ref: str, expected_revision: int,
                              entries: Optional[List[Dict[str, Any]]] = None,
                              ack: Optional[List[int]] = None,
                              card_ref: Optional[str] = None,
                              approval_ref: Optional[str] = None,
                              approval_choice: Optional[str] = None,
                              approval_source: Optional[str] = None,
                              ctx: Optional[Context] = None) -> dict:
        """A concerns ledger: records, in the words a person originally wrote,
        what happened to each concern after a card was completed.

        This is the only summary in the whole chain written for a
        person to read. A work-signal result and card handoff data
        mainly serve the execution chain and can't substitute for a
        person reconciling their own concerns. So the discipline here is
        a vocabulary constraint, not "keep it simple": one_line's
        subject must be the user's own original words — implementation
        nouns like class names, file names, or library names are only
        allowed inside evidence_ref.

        A closed set of four states:
        met (this held), shifted (still holds, but cost or shape
        changed), broken (overturned by reality, routes back to
        planning), new (surfaced while working, unanticipated at the
        start).

        ref must anchor to an entry already present in the original
        intent — a success, constraint, premise, or not-this index, or
        the literal new (in which case verdict must also be new). An
        orphaned entry is rejected — that's exactly what this ledger
        exists to eliminate: a summary describing what the agent did
        rather than what the person cares about.

        Appending and acknowledging are two separate actions, and only
        one can happen per call: appending takes entries, with an
        optional default source card for the whole batch — replaying the
        same entry is idempotent. Acknowledging takes an array of ledger
        indices; only a broken entry can be acknowledged, and every
        other state raises an error rather than silently skipping —
        silently skipping would let someone believe they'd cleared a
        broken entry when it's still sitting in the queue.
        """
        if bool(entries) == bool(ack):
            return {"ok": False, "error": {
                "code": "bad_request",
                "message": "一次只做一件事:给 entries(追加)或 ack(标已处理),不能都给、也不能都不给",
            }}
        owner = _ref_owner(caller_ref(principal))
        current = await invoke("get", workitem_ref)
        if isinstance(current, dict) and current.get("ok") is False:
            return current
        if owner and not _owned_by(current, owner):
            return _error(WorkItemNotFound(workitem_ref))
        if entries:
            with MUTATION.optional_approval_context(
                    approval_ref, approval_choice, approval_source):
                result = await MUTATION.execute_async(
                    "workitem_ledger", invoke_citizen, "ledger_append",
                    workitem_ref=workitem_ref, entries=entries,
                    expected_revision=expected_revision, card_ref=card_ref)
        else:
            with MUTATION.optional_approval_context(
                    approval_ref, approval_choice, approval_source):
                result = await MUTATION.execute_async(
                    "workitem_ledger", invoke_citizen, "ledger_ack",
                    workitem_ref=workitem_ref, indexes=ack,
                    expected_revision=expected_revision)
        if isinstance(result, dict) and result.get("ok") is False:
            return result
        # the citizen's own write returns an ok/entry pair; the facade's
        # external wire shape stays unchanged, since this is an existing
        # API and moving the implementation shouldn't change it
        saved = result["entry"]
        return {"ok": True, "workitem": saved,
                "concerns": workitem_service.WorkItemService.concern_table(saved)}

    @expose("workitem_abandon")
    async def workitem_abandon(workitem_ref: str, reason: str,
                               approval_ref: Optional[str] = None,
                               approval_choice: Optional[str] = None,
                               approval_source: Optional[str] = None,
                               ctx: Optional[Context] = None) -> dict:
        """Re-declares the current state: every remaining unfinished card is
        voided, and the root converges to done.

        Used for "I got this done some other way" — what's needed isn't
        canceling five cards one at a time, it's one WorkItem-level
        action (the same answer a declarative orchestration system
        gives: don't undo, change the desired state, let the system
        converge).

        Afterward, this work item can be stamped complete — the root
        lands on done, not archived, deliberately: archived would make
        acceptance's own "root must be done" precondition permanently
        unsatisfiable, locking you inside a dead end of your own making.

        Not the same thing as canceling: cancellation means "this isn't
        happening" (the WorkItem moves to a terminal state, cockpit-
        exclusive); this means "this has been achieved, the remaining
        cards don't need doing."

        Voiding is an exit state, not deletion — history stays
        queryable, but there is no path back out of archived. reason is
        required: three months later, it's the only thing that can
        explain why these cards were never done."""
        with MUTATION.optional_approval_context(
                approval_ref, approval_choice, approval_source):
            result = await MUTATION.execute_async(
                "workitem_abandon", invoke, "abandon_plan", workitem_ref, reason,
                caller_ref(principal))
        return result if result.get("ok") is False else {"ok": True, **result}

    # four typed writes are now registered through the WorkItemManager
    # reflector instead of being hand-written here
    #
    # tool names and their input schemas are unchanged byte for byte —
    # accept/cancel/create keep identical parameter sets; update's old
    # patch blob becoming nine typed fields is a deliberately recorded
    # improvement, not an incidental drift.
    #
    # four tools stay hand-written in this file, each for its own
    # reason, not because migration is incomplete:
    #   get/list are read-only, marked planned status in the manifest,
    #     out of scope for this migration
    #   ledger is one tool doing two things (appending entries, or
    #     acknowledging with a receipt) — a deliberate facade shape,
    #     with the two typed writes underneath it marked internal
    #   abandon writes none of the WorkItem's own fields at all (it
    #     voids descendant cards and converges the root to done while
    #     the WorkItem itself stays active), so it doesn't fit any
    #     write kind at all
    #
    # all three hooks below are cross-cutting security boundaries
    # belonging to brain-mcp, never to the citizen:
    import citizen_reflect as reflect
    from project.workitem.manager import WorkItemManager

    def _guard(name, kwargs):
        """The ownership gate: editing something that isn't yours returns the
        same not-found error — never confirming existence to someone
        who shouldn't know it.

        A tenancy invariant, not a field constraint — the citizen's own
        generic check can't judge it, since it has no notion of who
        "you" are. workitem_create doesn't pass through this gate: at
        that point the thing doesn't exist yet, and ownership is decided
        by the injected creator reference instead.
        """
        ref = kwargs.get("workitem_ref")
        owner = _ref_owner(caller_ref(principal))
        if not ref or not owner:
            return
        try:
            from project.workitem.model import WorkItem
            manifest = WorkItem.get(ref).to_dict()
        except Exception:                     # noqa: BLE001 -- unreadable
        # is left to downstream error handling
            return
        if not _owned_by(manifest, owner):
            raise WorkItemNotFound(ref)

    def _shape(error):
        """Shapes an outbound error. The WorkItem surface's existing convention
        is to return a structured failure, never raise — changing that
        would mean changing the API's contract.

        Translates a citizen exception family into a workitem error code.
        The declaration layer's dependency surface is stdlib plus a YAML
        library only, so it can't import the workitem-specific error
        module and can only raise its own domain family; translation is
        this boundary's job, the same pattern used elsewhere to fix up
        rejections from four separate bus adapters.

        The consequence of skipping this translation isn't a crash, it's
        error-code degradation: a legitimate contract rejection (a
        conflict, a validation failure) would all get reported as a
        generic runtime-unavailable error — meaning "the service is
        down" to a caller, who'd retry pointlessly no matter how many
        times.
        """
        if isinstance(error, WorkItemError):
            return _error(error)
        citizen = _citizen_code(error)
        if citizen:
            return {"ok": False, "error": {"code": citizen, "message": str(error)}}
        # never leaks filesystem or database internals, the same
        # discipline the generic invoke path already follows
        return {"ok": False, "error": {
            "code": "workitem-runtime-unavailable",
            "message": "WorkItem runtime is unavailable: %s" % type(error).__name__,
        }}

    reflect.register_tools(
        mcp, WorkItemManager, io=io,
        only={n for n in ("workitem_create", "workitem_update",
                          "workitem_accept", "workitem_cancel") if n in allowed},
        inject={"created_by_ref": lambda: caller_ref(principal)},
        guard=_guard, on_error=_shape)
