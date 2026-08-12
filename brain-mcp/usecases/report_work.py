"""Use cases for worker reports and run signals.

## The card's terminal state is now written directly by the hand, no longer through a bridge

There is currently no bridge or Provider dispatcher. **The hand's
signal is the card-close action itself**: the hand holds the
`work.runtime-db` lease, calls `verify`, and writes the Backlog terminal
state through Brain.

What moved over isn't just "call complete" -- it's also two behaviors
from the old bridge that were **deliberately designed** and must not
disappear along with the mechanism itself:

  1. `failed` -> blocks with reason `external hand failed: ...`, handed
     back for human review (not silently dropped).
  2. When `done` is reported with **no handoff attached at all**, a
     **self-describing placeholder** is written along with an auditable
     event. The old placeholder value was "done (external hand)," which
     a downstream subtask would read as the upstream's real output
     (since a subtask has no other way to learn anything about its
     upstream besides the parent handoff) -- that amounted to
     **silently fabricating information**.
"""

import os

import kanban_tools as K
import pending as PENDING
import principal_ctx as PC

# The placeholder written into the card's result when the hand
# reports done with no handoff attached at all (this becomes a
# downstream subtask's parent-handoff). It must be **self-describing**:
# it states plainly "there is no handoff here," so a downstream reader
# knows to look elsewhere rather than infer what the upstream actually
# did from it.
MISSING_HANDOFF = (
    "⚠️ 上游外部手未回传交接(work_signal 只报了 done,未带 result/summary)。"
    "本段**不是**上游产出,不要据此推断上游做了什么;"
    "需要上游信息请查本卡的 run 日志/附件/评论,或问创始人。"
)

TERMINAL = {"done", "blocked", "failed"}


def _holder(viewer):
    """The holder for this call. **The shape must match `pull_next`'s
    exactly** -- `work_lease.holder_key()` computes its key from the
    `user/hand` pair, and any mismatch between the two would make the
    same person get treated as two different holders, causing a hand to
    be unable to write to the very card it just claimed."""
    if not viewer:
        return None
    return {"user": viewer, "hand": os.environ.get("OC_HAND_LABEL") or "?"}


async def _flag_missing_handoff(io, task_id, run_id, board):
    """Records "hand completed but wrote no handoff" as an auditable
    OUTBOX event.

    Why record an event instead of rejecting completion: the work was
    **genuinely** finished; rejecting it would punish the wrong thing,
    and would escalate a "handoff quality problem" into "the card is
    stuck." So completion proceeds normally, but the degradation is
    made **visible** -- discoverable through `events_since` /
    `board_digest` / the cockpit. Best-effort, and must never block
    completion.
    """
    try:
        await io(K.emit_event, task_id, "status",
                 payload={"handoff": "missing",
                          "note": "手报 done 未带 result/summary,下游 parent-handoff 已降级为占位符"},
                 run_id=run_id, board=board)
    except Exception:  # noqa: BLE001 -- a failed record must not block closing the card
        pass


async def signal(io, scope_visible, task_id, run_id, sig, result=None, summary=None,
                 reason=None, question=None, options=None, kind=None, source=None,
                 request_id=None, resume=None, tool_call=None, project=None, board=None,
                 ctx=None):
    sc, err = await scope_visible(io, ctx, project, board, "work_signal")
    if err:
        return err
    asked = None
    if sig == "blocked" and str(question or "").strip():
        req = PENDING.build_request(
            request_id=request_id or f"{task_id}:{run_id}",
            card=task_id, board=sc["board"], run_id=run_id,
            kind=kind or "input", question=question, options=options,
            tool_call=tool_call, source=source or "hand", resume=resume)
        await io(K.comment, task_id, PENDING.request_body(req),
                 board=sc["board"], author="oc-hitl")
        asked = req["request_id"]
        reason = reason or ("hitl:%s:%s" % (req["kind"], req["question"][:180]))

    r = await io(K.signal, task_id, run_id, sig, result=result, summary=summary,
                 reason=reason, board=sc["board"])

    # -- terminal state: the hand closes the card directly through Brain --
    #
    # **The lease is not released here.** The card-close action itself
    #    releases the lease as part of reaching a terminal state (inside
    #    `complete`/`block`). This used to have an unconditional
    #    `LEASE.release(board, task_id)` call -- harmless under the old
    #    model (where the lease was only advisory), but **under the
    #    current model the lease is the sequencing point**: releasing it
    #    the moment a signal arrives, before the card actually reaches a
    #    terminal state, opens a window where another hand could claim
    #    the card out from under it.
    if sig in TERMINAL and isinstance(r, dict) and not r.get("error"):
        holder = _holder(PC.current_or(None))
        if sig == "done":
            handoff, summary_out = result, summary
            if not str(result or "").strip() and not str(summary or "").strip():
                handoff = MISSING_HANDOFF          # self-describing placeholder, so a downstream reader can't misread it
                await _flag_missing_handoff(io, task_id, run_id, sc["board"])
            term = await io(K.complete, task_id, handoff or summary_out,
                            summary=summary_out, expected_run_id=run_id,
                            board=sc["board"], holder=holder)
        else:
            why = reason or sig
            if sig == "failed":
                # failure is handed back for human review, never silently dropped.
                why = "external hand failed: %s" % why
            term = await io(K.block, task_id, why, expected_run_id=run_id,
                            board=sc["board"], holder=holder)
        if isinstance(term, dict):
            r = dict(r)
            r["terminal"] = term
            # A close rejected by the lease guard (a late-arriving
            # signal) must **surface as an error**, not just report
            # "signal delivered" -- otherwise the hand would think its
            # work was accepted while the card actually remains held by
            # someone else.
            if not term.get("ok"):
                r["ok"] = False
                r["stale"] = term.get("stale", True)
                r["reason"] = term.get("reason") or term.get("error")

    if asked and isinstance(r, dict):
        r = dict(r)
        r["pending_request_id"] = asked
    return r


async def report(io, scope_visible, card, kind, need=None, crosses=None,
                 suggest_role=None, target_project=None, body=None, by="claude-code",
                 run_id=None, project=None, board=None, ctx=None):
    sc, err = await scope_visible(io, ctx, project, board, "work_report")
    if err:
        return err
    payload = {}
    if need:
        payload["need"] = need
    if body:
        payload["body"] = body
    idem = f"{card}:discovery:{(need or '')[:80]}" if kind == "discovery" else None
    return await io(K.emit_event, card, kind, payload=payload, by=by, crosses=crosses,
                    suggest_role=suggest_role, target_project=target_project,
                    idempotency_key=idem, run_id=run_id, board=sc["board"])
