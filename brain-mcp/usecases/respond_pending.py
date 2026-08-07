"""Use case: respond to a pending human-in-the-loop request."""

import kanban_tools as K
import pending as PENDING
import principal_ctx as PC
import viewer as VIEWER


async def run(io, scope_visible, resume, now_iso, task_id, request_id,
              option_id=None, text=None, project=None, board=None, ctx=None):
    sc, err = await scope_visible(io, ctx, project, board, "work_respond")
    if err:
        return err
    if VIEWER.is_anonymous():
        return VIEWER.deny("work_respond")
    comments = await io(K.comments_of, task_id, board=sc["board"])
    found, _resolved = PENDING.parse(comments)
    req = next((i for i in found if str(i.get("request_id")) == str(request_id)), None)
    if req is None:
        return {"error": "no-such-pending-request", "task_id": task_id,
                "request_id": request_id,
                "hint": "它可能已被另一个面答过了。用 work_pending 重新取一次当前清单。"}
    bad = PENDING.validate_answer(req, option_id=option_id, text=text)
    if bad:
        return {"error": "invalid-answer", "detail": bad,
                "kind": req.get("kind"), "options": req.get("options")}
    option = PENDING.pick_option(req, option_id) if option_id else None

    relay = await resume(io, req, option, text)

    who = PC.current_or(None) or "unknown"
    await io(K.comment, task_id,
             PENDING.resolved_body({
                 "request_id": req["request_id"], "kind": req.get("kind"),
                 "option_id": option_id, "option_kind": (option or {}).get("kind"),
                 "text": (text or "")[:2000],
                 "by": who, "at": now_iso(),
                 "relay": relay,
             }), board=sc["board"], author="oc-hitl")
    unblocked = await io(K.unblock, task_id, board=sc["board"],
                         reason="hitl.resolved:%s" % req["request_id"])
    return {"ok": True, "request_id": req["request_id"], "kind": req.get("kind"),
            "option_id": option_id, "relayed": relay, "unblocked": unblocked}
