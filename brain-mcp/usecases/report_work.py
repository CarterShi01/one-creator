"""Use cases for worker reports and run signals."""

import kanban_tools as K
import pending as PENDING
import work_lease as LEASE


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
    LEASE.release(sc["board"], task_id)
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
