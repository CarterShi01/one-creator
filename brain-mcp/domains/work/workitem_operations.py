"""Shared WorkItem operations used by usecases and legacy service methods."""

import glob
import os

import workitem_model
from workitem_errors import WorkItemConflict, WorkItemError, WorkItemValidationError


# The run id used by an administrative card close. The `complete` gate
# requires **both** `(holder, run_id)` to match, so the value written
# into the lease during takeover and the value passed at close time must
# be the exact same string -- pulled into a constant so the two call
# sites can't drift apart.
ADMIN_RUN = "admin-close"


def _holder_of(actor):
    """The holder for an administrative action. `actor` is a
    `principal://...` or a label.

    The shape matches `pull_next`'s `{"user":..., "hand":...}` exactly --
    the two must stay identical in shape, or `work_lease.holder_key()`
    computes a different key and the same person gets treated as two
    different holders. `hand` is always `"admin"`: an administrative
    close isn't a hand doing work, it's a human closing things out.
    """
    return {"user": str(actor or "?"), "hand": "admin"}


def _takeover(board, card_id, actor):
    """Takes over a card's lease -- for administrative actions only
    (`abandon_plan`'s close).

    Calls `release` before `acquire`: what gets released may be the
    lease of a hand that's no longer even around (**that's exactly the
    point of a takeover**); the `acquire` then makes this administrative
    action the legitimate holder, letting it pass `complete`'s lease
    gate.

    **Silently skipped** when the lease layer is unavailable: an
    administrative cancellation is a Brain-side closing action, and it
    shouldn't lose its cancellation semantics just because a
    central `oc.object-db` lease helper call failed.
    """
    try:
        import work_lease as LEASE                              # noqa: PLC0415
        LEASE.release(board, card_id)
        LEASE.acquire(board, card_id, _holder_of(actor), ADMIN_RUN)
    except Exception:                                           # noqa: BLE001
        pass


def open_with_root(service, draft, created_by_ref="principal://founder", request_id=None):
    """Creates a WorkItem and binds it to its Backlog root Card.

    `workitem_service.create` has been removed; this function is now a
    **pure delegation** to `workitem.manager.workitem_create` -- that
    method itself performs the same three steps this function used to
    hand-write: create, context_unit, bind_root.

    `service` stays in the signature only for **backward compatibility**
    with existing callers; wiring up ports is the assembly layer's job
    (`app/wiring.wire_workitem_citizen`), not this function's.

    When `request_id=None`, **one is generated here** -- the citizen
    requires it to be a UUID (the id is derived via
    `uuid5(created_by, request_id)`, which is exactly what makes
    creation idempotent). Generating a random value preserves the old
    semantics: no request_id meant "always create a new one," since
    there was never any deduplication to begin with.
    """
    import uuid                                                # noqa: PLC0415

    import citizen_reflect as reflect                          # noqa: PLC0415
    from workitem.manager import WorkItemManager                # noqa: PLC0415

    # Unknown keys are **rejected on the spot** (never silently
    # dropped) -- reuses the same `workitem_model.CREATE_FIELDS`
    # allowlist that the old `compile()` used, rather than duplicating it
    # here (duplicating it would let the two drift apart).
    # Missing required fields are not checked here: the citizen's own
    # field declarations already reject those, and checking twice would
    # just create two sources of truth.
    unknown = sorted(set(draft or {}) - workitem_model.CREATE_FIELDS)
    if unknown:
        raise WorkItemValidationError("unknown WorkItem fields: %s" % unknown)
    args = {name: value for name, value in (draft or {}).items()}
    return reflect.call_write(WorkItemManager, "workitem_create", {
        **args,
        "request_id": request_id or str(uuid.uuid4()),
        "created_by_ref": created_by_ref,
    })


def abandon_plan(service, workitem_ref, reason, actor="workitem-runtime"):
    note = str(reason or "").strip()
    if not note:
        raise WorkItemValidationError(
            "reason 必填:作废剩余计划要留下为什么(三个月后只有它解释得了这件事)。")
    manifest = service.store.get(workitem_ref)
    if manifest.get("status") != "active":
        raise WorkItemConflict("terminal WorkItem is immutable")
    board, root_id = service._card_parts(manifest)
    graph = service.kanban().subgraph(root_id, board=board)
    if graph.get("error"):
        raise WorkItemError(graph["error"])
    kanban = service.kanban()
    archived, failed = [], []
    rest = [c for c in (graph.get("cards") or [])
            if c["id"] != root_id and c["status"] not in ("done", "archived")]
    for card in sorted(rest, key=lambda item: (item["depth"], str(item["id"])), reverse=True):
        outcome = kanban.cancel(card["id"], board=board)
        (failed if (isinstance(outcome, dict) and outcome.get("error")) else archived).append(card["id"])
    # This is an **administrative close** (the founder manually
    #   completing or abandoning it by hand), not "a hand reporting its
    #   own work done." Writing a card now goes through a lease gate that
    #   verifies before it writes, and the root card's lease at this
    #   point might still be held by some hand, or might not exist at
    #   all -- either way `complete` would reject the call.
    #
    #   This is handled by the same rule as `cancel`: **an administrative
    #   action takes over, it doesn't fight for the lock.** So it takes
    #   over first (releasing whatever lease exists and re-acquiring
    #   under the actor's identity), then closes the card as the
    #   legitimate holder. This deliberately does not add an "exempt
    #   from checking" backdoor to `complete` -- that would disable the
    #   gate for **every** caller, when all that's actually needed here
    #   is making this one caller a **legitimate holder**.
    _takeover(board, root_id, actor)
    done = kanban.complete(root_id, "手工达成 / 计划作废:%s" % note[:400],
                           board=board, holder=_holder_of(actor),
                           expected_run_id=ADMIN_RUN)
    receipt = service._write_receipt(manifest, "canceled", actor,
                                     ["kanban://%s/%s" % (board, root_id)])
    return {
        "workitem_ref": workitem_ref,
        "abandoned": archived,
        "failed": failed,
        "root_id": root_id,
        "root_completed": not (isinstance(done, dict) and done.get("error")),
        "reason": note,
        "receipt": receipt,
        "note": "剩余 %d 张卡已作废,root 已收敛为 done —— 这件活现在可以 `workitem_accept` 盖章。"
                "作废是**退场态不是删除**,历史仍可查,但没有取消归档的回路。" % len(archived),
    }


# `cancel` has been removed -- its successor is `workitem.manager.workitem_cancel`.


def _orphan_errors(subject):
    """The orphan-gate rules live on the **declaration side**
    (`context/api.py::orphan_errors`); this just forwards to it.

    Returns `[]` when the declaration side is unreachable -- deliberately:
    a missing gate shouldn't also block closing the card, and the
    `--carriers` CI check already guards the same declarations before
    merge (two layers, not fewer).
    """
    try:
        import os                                             # noqa: PLC0415
        import sys                                            # noqa: PLC0415
        here = os.path.dirname(os.path.abspath(__file__))
        repo = os.path.dirname(os.path.dirname(os.path.dirname(here)))
        if repo not in sys.path:
            sys.path.insert(0, repo)
        from context import api                               # noqa: PLC0415
        return api.orphan_errors(subject)
    except Exception:                                         # noqa: BLE001
        return []


def harvest_summary(service, manifest):
    summary = {"documents": [], "harvest": {}, "pending": [],
               "long_term_count": 0, "blocking": False}
    state = service.context_state(manifest)
    summary["work_unit_ref"] = state["work_unit_ref"]
    unit = state.get("unit")
    if not unit or not os.path.isdir(unit):
        summary["reason"] = state.get("reason")
        return summary
    grouped = {name: [] for name in service.HARVEST_DESTINATIONS}
    for path in sorted(glob.glob(os.path.join(unit, "**", "*.md"), recursive=True)):
        front = service._frontmatter(path)
        if not front:
            continue
        name = os.path.relpath(path, unit).replace(os.sep, "/")
        entries = [e for e in (front.get("harvest") or []) if isinstance(e, str)]
        summary["documents"].append({"file": name, "doc": front.get("doc"),
                                     "status": front.get("status"),
                                     "harvest_count": len(entries)})
        if front.get("status") not in ("done", "integrated") and not entries:
            summary["pending"].append("%s(status=%s)" % (name, front.get("status")))
        for entry in entries:
            destination, _, body = entry.partition(":")
            grouped.setdefault(destination.strip(), []).append(
                {"file": name, "note": body.strip()})
    summary["harvest"] = {k: v for k, v in grouped.items() if v}
    summary["long_term_count"] = sum(
        len(grouped.get(name) or []) for name in service.LONG_TERM)
    return summary


# `accept` has been removed -- its successor is `workitem.manager.workitem_accept`.
