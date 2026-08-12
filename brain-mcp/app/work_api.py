"""brain-mcp - work_api: the unified hand-intent surface for execution.

Claim a card, read its context, report your own status, then handle
alive-checks/incremental changes/discoveries. Each intent is a thin
wrapper over brain-side execution plus the storage-backed WorkItem,
backlog, and lease layers, never touching a provider's own native
kanban. CC/Codex typically enter through the work command; an
explicitly-started role handling an OC card uses the same surface too.
A hand never writes board control state directly - work_signal is
verified against the lease and landed by the brain.
"""
import datetime as DT

import kanban_tools as K
import mutation_contract as MUTATION
import pending as PENDING
import principal_ctx as PC
import project_scope as P
import reachability as REACH
import scope as SCOPE
import viewer as VIEWER
import work_lease as LEASE
import workitem_boards as BOARDS
import workitem_dispatch as DISPATCH
from mcp.server.fastmcp import Context


# a correction: three values that once appeared here were never actually
# produced by any write point - that was leftover vocabulary from an
# earlier era, and the outbox's actual write points always emitted a
# different set of kinds from the start. The real closed set is the
# outbox's own kind list plus signal (which goes through a different
# call that isn't gated by that same check, but is still a real kind
# that gets written and must not be omitted). note is newly added, see below
_CHANGE_EVENT_KINDS = frozenset({
    "status", "done", "fail", "blocked", "discovery", "signal", "note",
})


def _pickup_boards(project_board, viewer):
    """Derives this project/owner's backlog unit boards from the WorkItem
authority.

    The backlog has no single project-level board; when the WorkItem or
    runtime store is unreadable, this must fail closed and return empty,
    never fabricating a fallback address. Kept as a thin helper, a seam
    for use-case injection.
    """
    try:
        return BOARDS.pickup_boards(project_board, owner=viewer)
    except Exception:  # noqa: BLE001 -- address guesses are worse than a disclosed empty scan.
        return [], False, 0


def _now_iso():
    return DT.datetime.now(DT.timezone.utc).isoformat().replace("+00:00", "Z")


def _short(text, limit=180):
    msg = " ".join(str(text or "").split())
    return msg[:limit] + ("…" if len(msg) > limit else "")


def _event_summary(item):
    kind = str(item.get("kind") or "")
    payload = item.get("payload") if isinstance(item.get("payload"), dict) else {}
    if kind == "signal":
        sig = str(payload.get("sig") or "").strip()
        if sig == "done":
            return _short(payload.get("result") or "done")
        if sig in ("blocked", "failed"):
            return _short(payload.get("reason") or sig)
        return _short(sig or "signal")
    if kind == "blocked":
        return _short((payload or {}).get("reason") or "blocked")
    if kind == "discovery":
        return _short((payload or {}).get("need") or (payload or {}).get("body") or "discovery")
    if kind == "status":
        return _short((payload or {}).get("note") or "status update")
    if kind == "note":
        return _short("%s: %s" % (payload.get("edge") or "note", payload.get("preview") or ""))
    return kind


# the resumption layer, stitching a fact back into a running executor.
#
# resumption comes in two forms, and keeping them separate matters, or a
# capability gets mistaken for a fact: warm resumption means a live
# session still exists, so a response is sent back and the agent
# continues from where it paused - best effort, and it fails often. Cold
# resumption means the session is gone; the next time an executor claims
# this card, the answer is already present as a comment in its own
# context-building path (the most recent entries). This is free - a
# side benefit of using the board as the carrier, not something
# deliberately designed.
#
# so a warm-resumption failure is never an error - cold resumption always
# backstops it. The return value only states honestly what happened;
# silently degrading would make a person think the agent is still running.
#
# registered by source, never hardcoding a specific executor: adding a
# new executor means adding one function plus one registration line, with
# zero changes needed to the caller. This used to be named and structured
# around one specific protocol - exactly the one thing that failed the
# "can this be extended later" test

async def _resume_acp(io, req, option, text):
    """A live run over the ACP protocol: responds back to the gateway."""
    out = {"attempted": True, "ok": False, "reason": None}
    resume = req.get("resume") if isinstance(req.get("resume"), dict) else {}
    run_id = str(resume.get("gateway_run_id") or "")
    target = str(resume.get("request_id") or req.get("request_id") or "")
    if not run_id or not target:
        out["reason"] = "no-resume-handle"
        return out
    try:
        import gateway_client                   # noqa: PLC0415 — lazy import,
        # so this still runs with no gateway configured
        run = await io(gateway_client.get_run, run_id)
        status = str((run or {}).get("status") or "").lower() if isinstance(run, dict) else ""
        if status in ("done", "failed", "canceled", "cancelled", "error", ""):
            out["reason"] = "live-run-gone:%s" % (status or "unknown")
            return out
        if req.get("kind") == "permission":
            # the one and only place an ACP kind is translated into a gateway
            # choice. An untranslatable value is stated plainly, never
            # quietly downgraded — silently turning an always-allow into a
            # one-time allow would make a person believe they granted
            # permanent access when they actually granted a single use
            choice = PENDING.to_gateway_choice((option or {}).get("kind"))
            if not choice:
                out["reason"] = "no-gateway-mapping:%s" % (option or {}).get("kind")
                return out
            with MUTATION.approval_context(
                    approval_ref="%s/%s" % (run_id, target),
                    approval_choice=choice,
                    approval_source="work-respond:acp"):
                await io(gateway_client.respond_approval, run_id, target, choice)
        else:
            await io(gateway_client.respond_clarify, run_id, target, text or "")
        out["ok"] = True
    except Exception as error:  # noqa: BLE001 — see above: a warm-
    # resumption failure is never an error
        out["reason"] = "%s: %s" % (type(error).__name__, error)
    return out


async def _resume_cold(io, req, option, text):
    """An executor with no warm channel at all — a human-driven CC/Codex hand,
or any unregistered source.

    Does nothing on purpose — the answer is already recorded as a
    comment, and the next context read carries it naturally. Written out
    explicitly so this path reads as deliberate, not like a missing branch.
    """
    return {"attempted": False, "ok": True, "reason": "cold-resume-via-card-context"}


RESUME_ADAPTERS = {"acp": _resume_acp}


async def _resume(io, req, option, text):
    return await RESUME_ADAPTERS.get(str(req.get("source") or ""), _resume_cold)(
        io, req, option, text)


def is_stale_request(item, live_run):
    """Whether a pending item is stale — belonging to a run that has since
been superseded.

    The gap this closes: someone unblocking a card directly through an
    external tool, one that still carries an unanswered pending item,
    leaves no resolved marker behind, so that question stays permanently
    unanswered. Later, when the same card becomes blocked again for an
    entirely different reason, the old question resurfaces from the dead,
    and a person could read it and act on something long since irrelevant.

    The criterion uses run id, creating no new state at all: a different
    run means the card has been reassigned, meaning the old interaction's
    question is already meaningless. Run id is an existing kanban
    primitive, so this filter is free.

    Either side being unavailable means never judged stale — when it
    can't be determined, showing one extra item is preferable to silently
    swallowing one that's genuinely still waiting on a person.
    """
    mine, live = item.get("run_id"), live_run
    if mine is None or live is None:
        return False
    return str(mine) != str(live)


async def _visible_boards(io, boards, viewer):
    """Narrows a set of boards by visibility. No identity means no narrowing at all.

    The same rule used for the claim gate and the snapshot's own
    visibility check elsewhere: on the no-identity path (local private-
    side stdio, or an unattributed token), there is no second user, and
    filtering unconditionally would leave a single-user deployment seeing
    nothing at all. This exact failure mode had already been documented
    once, and two newly landed tools replayed it anyway — a visibility
    check on a null identity always returning false meant an unauthenticated
    call silently returned empty, appearing as "nothing needs you right
    now" when the truth was "I don't know who you are, so you get nothing."
    A journey-level end-to-end test caught this directly: the count was
    always zero.
    """
    if not viewer:
        return list(boards)
    out = []
    for name in boards:
        if await io(DISPATCH.can_see, name, viewer):
            out.append(name)
    return out


async def scope_visible(io, ctx, project, board, tool):
    """Resolves a project and judges visibility. Returns a tuple of the scope
and any error.

    Why these four tools had no ownership gate at all until now: the
    claim tool has always dispatched by owner, making it easy to assume
    everything downstream was covered too - but reading context, signaling,
    checking alive status, and reporting all fetch directly by task id.
    Knowing a card's id alone was enough to read someone else's card body
    or signal on their behalf. This path never goes through the whole-
    board view, so persona blindness doesn't block it either - an
    isolation gap entirely independent of that mechanism.

    Why this uses a general visibility check rather than a strict owner
    check: the write path should by rights check owner exclusively, but a
    project board today can't actually resolve an owner - a helper
    deliberately refuses to guess when membership isn't exactly one
    person, and in practice, none of the declared projects had a members
    field set at all. Requiring owner directly would lock the entire
    existing flow. There's also already a real gate on the write path:
    signaling requires a run id, and a run id can only come from the
    claim tool, which is already owner-filtered. So this unifies on
    visibility for now, closing the "knowing the id is enough" gap; once
    projects actually declare members, the write path can be tightened to
    owner-only without breaking anyone.
    """
    sc = await P.resolve(ctx, project=project, board=board)
    if "error" in sc:
        return None, sc
    # the gate has exactly one implementation elsewhere - a single cross-
    # cutting rule replaced dozens of per-surface closed sets, and being
    # singular means never copying it here. This only adapts the shape of
    # the result
    err = await SCOPE.check(io, sc["board"], tool)
    return (None, err) if err else (sc, None)


def register(mcp, *, io, persona=None):
    @mcp.tool()
    async def work_next(project: str | None = None, board: str | None = None,
                        executor: str | None = None,
                        ctx: Context | None = None) -> dict:
        """Claims work: lists cards currently waiting on an external hand, plus
        their run id. These cards are already claimed by the bridge
        (status=running), so they are not in the ready queue — pick one,
        do it, poll work_alive(run_id) to check for cancellation, and
        finish with work_signal(run_id, 'done', result). You do not claim
        the card yourself (the bridge holds the run). The run id comes
        from this tool and threads through work_signal/work_alive.

        Every card carries a board, and it must be passed back unchanged
        to the three calls that follow: work_context, work_signal, and
        work_alive. A card may live on its own dedicated board, not the
        project board — omitting board would look for it on the project
        board and find nothing."""
        import pull_next
        return await pull_next.run(io, _pickup_boards, project=project, board=board,
                                   executor=executor, ctx=ctx, K_mod=K, PC_mod=PC,
                                   P_mod=P, REACH_mod=REACH, VIEWER_mod=VIEWER,
                                   LEASE_mod=LEASE, BOARDS_mod=BOARDS,
                                   DISPATCH_mod=DISPATCH)


    @mcp.tool()
    async def work_context(task_id: str, fetch: str | None = None, project: str | None = None,
                           board: str | None = None, ctx: Context | None = None) -> dict:
        """Reads a card's complete native worker context (the context field
        holds title, body, past attempts, parent-card handoff, role
        history, and comments - matching exactly what a native worker
        receives) plus structured fields and an attachment list. Read
        before acting. To fetch an attachment's actual content (text
        decoded, binary base64-encoded), pass fetch=<filename> — a remote
        hand can't read the brain host's stored path directly, so
        brain-mcp reads it on the hand's behalf and streams it through
        MCP, capped at 2MB. project is auto-detected or can be passed explicitly."""
        sc, err = await scope_visible(io, ctx, project, board, "work_context")
        if err:
            return err
        if fetch:
            return await io(K.attachment_get, task_id, fetch, board=sc["board"])
        return await io(K.get, task_id, board=sc["board"])

    @mcp.tool()
    async def work_signal(task_id: str, run_id: int, sig: str, result: str | None = None,
                          summary: str | None = None, reason: str | None = None,
                          question: str | None = None, options: list | None = None,
                          kind: str | None = None, source: str | None = None,
                          request_id: str | None = None, resume: dict | None = None,
                          tool_call: dict | None = None,
                          project: str | None = None,
                          board: str | None = None, ctx: Context | None = None) -> dict:
        """As an external hand, signals that you are finished with this run:
        sig='done' with result and summary, 'blocked' with a reason, or
        'failed' with a reason. The bridge, which holds the card's own
        native run, then performs native completion — you never write
        card state yourself. run_id is the one work_next gave you; poll
        work_alive(run_id) in the meantime to check for cancellation.
        blocked means "I genuinely can't proceed" (missing information,
        wrong environment, needing the founder to choose a direction),
        never a risk approval.

        When sig='done', both result and summary must be included - this
        is the sole channel for information to travel between cards:
        result is a one-line delivery conclusion (a PR link, an artifact,
        an outcome) for a person scanning the board; summary is the
        handoff written for a downstream child card, and it is the only
        upstream information that child's own worker ever sees (chat
        context is deliberately never carried over, a child card starts
        with a fresh context). So never write something like "done" -
        write what downstream genuinely needs: what changed, the key
        decisions and their reasoning, any constraints or pitfalls left
        behind, and where to pick up next. Skip it, and downstream can
        only guess or re-read the code from scratch; an empty summary
        raises no error, it only silently distorts things downstream.
        Omitting summary falls back to using result as the handoff;
        omitting both leaves downstream seeing only a placeholder saying
        no handoff was returned, and logs a warning event.

        When sig='blocked', include a question if you want a person to
        answer directly from their inbox: the brain turns it into a
        structured pending item, answerable from either the CLI or the
        cockpit (read via one tool, answered via another). Omitting
        question falls back to the old behavior: a bare reason, leaving a
        person to go unblock it manually.

        The shape deliberately mirrors an existing protocol rather than
        inventing a new one: kind='permission' carries an options list,
        each with an optionId/name/kind, kind being one of four standard
        values; omitting options falls back to a default closed set, and
        an optional tool_call summary describes what it wants to do.
        kind='input' (the default) asks for free text (including a hand
        saying "I'm stuck, I need something from you"). source marks the
        executor (hand by default, or acp); resume is opaque information
        an executor uses to continue on its own. The format and state
        machine have exactly one implementation on the brain side - a
        hand should never hand-assemble its own marker."""
        import report_work
        return await report_work.signal(
            io, scope_visible, task_id, run_id, sig, result=result, summary=summary,
            reason=reason, question=question, options=options, kind=kind, source=source,
            request_id=request_id, resume=resume, tool_call=tool_call,
            project=project, board=board, ctx=ctx)

    @mcp.tool()
    async def work_pending(project: str | None = None, board: str | None = None,
                           limit: int = 50, ctx: Context | None = None) -> dict:
        """Lists pending items currently waiting on a person, across boards,
        filtered to your own and excluding already-answered ones.

        This is the same read endpoint shared by the CLI and the cockpit
        - one source of truth (a storage work unit's backlog card and
        comments), with two interaction trigger points, hand and cockpit.

        Executor-agnostic: whether a pending item was raised by a live
        run over the ACP protocol or by a human-driven hand, the shape is
        identical; source only affects whether answering it also relays a
        response back to a live run, never how you read or display it.

        The shape mirrors ACP: each item carries a request id, a kind
        (permission or input), the question, an options list, an
        optional tool-call summary, the card, the board, and when it was
        asked. Answered through a separate response tool (permission
        answers with an option id, input answers with text)."""
        sc, err = await scope_visible(io, ctx, project, board, "work_pending")
        if err:
            return err
        if VIEWER.is_anonymous():
            return VIEWER.deny("work_pending")
        viewer = PC.current_or(None)
        boards, truncated, dropped = await io(_pickup_boards, sc["board"], viewer)

        visible = await _visible_boards(io, boards, viewer)
        items, cap = [], max(1, min(int(limit or 50), 200))
        for board_name in visible:
            for card in await io(K.blocked_cards, board=board_name):
                comments = await io(K.comments_of, card.get("id"), board=board_name)
                found, _resolved = PENDING.parse(comments)
                # this card's own current run id, used below to filter out stale pending items
                obs = await io(K.card_observation, card.get("id"), board=board_name)
                # the key is run_id, not current_run_id — the latter is a raw
                # column name, and both backends' card observation map it
                # to run_id on the way out. Using the wrong key here reads
                # None, and the staleness check fails open on None, so
                # this filter would never actually take effect
                live_run = (obs.get("card") or {}).get("run_id") if isinstance(obs, dict) else None
                for item in found:
                    if is_stale_request(item, live_run):   # see that
                    # function's own docstring for the criterion and why
                        continue
                    item = dict(item)
                    item["board"] = board_name          # trusts the board it was
                    # actually found on, never the body text
                    item["card"] = card.get("id")
                    item["card_title"] = card.get("title")
                    item["assignee"] = card.get("assignee")
                    items.append(item)
        items.sort(key=lambda x: (str(x.get("asked_at") or ""), str(x.get("card") or "")))
        # boards reports what was actually scanned, never the candidate set
        # — reporting candidates would imply everything had been checked
        out = {"project": sc["board"], "board": sc["board"], "boards": visible,
               "count": len(items[:cap]), "pending": items[:cap],
               "truncated": bool(truncated or len(items) > cap)}
        if out["truncated"]:
            # a silent truncation would look exactly like "nothing needs you,"
            # the hardest kind of failure to trace back
            out["truncated_note"] = (
                f"活板数超上限少扫 {dropped} 块" if truncated else
                f"待人项超过 {cap} 条,只回了最早的那些")
        return out

    @mcp.tool()
    async def work_respond(task_id: str, request_id: str, option_id: str | None = None,
                           text: str | None = None, project: str | None = None,
                           board: str | None = None, ctx: Context | None = None) -> dict:
        """Answers a pending item — the one shared response entry point for both
        a hand and the cockpit, its shape mirroring the same protocol.

        kind='permission' passes an option id, which must be one of the
        options the request itself offered — never guessed, never
        defaulted, since a wrong guess could amount to approving a
        shell-capable agent to install something. kind='input' passes text.

        This tool dispatches internally by source, and a caller never
        needs to know which executor is involved: an ACP source with a
        still-live run relays the response back to the gateway so it can
        continue (the option kind translated at that layer); otherwise,
        only the answer is recorded, to be durably resumed by the runner
        later or picked up by a person. Either way, the answer lands on
        the board first — that's the single source of truth — before anything unblocks."""
        import respond_pending
        return await respond_pending.run(io, scope_visible, _resume, _now_iso, task_id,
                                         request_id, option_id=option_id, text=text,
                                         project=project, board=board, ctx=ctx)

    @mcp.tool()
    async def work_alive(task_id: str, run_id: int, project: str | None = None,
                         board: str | None = None, ctx: Context | None = None) -> dict:
        """As a working hand, polls whether your run is still alive — the hand-
        side half of the cancellation channel. Called at inner-loop
        checkpoints; alive=False means your run has been superseded
        (canceled or re-split), so stop — a further signal call would be
        bounced anyway."""
        sc, err = await scope_visible(io, ctx, project, board, "work_alive")
        if err:
            return err
        return await io(K.check_run, task_id, run_id, board=sc["board"])

    @mcp.tool()
    async def work_changes(since: str, limit: int = 100, project: str | None = None,
                           board: str | None = None, ctx: Context | None = None) -> dict:
        """Reads changes since one ISO timestamp across the boards relevant to
        this work scope.

        Used for "you told me to wait last turn, I'm back to continue" -
        seeing blocked/done/discovery plus new card content in one call,
        without having to check every card by hand.

        A correction: "new content on a card" used to call a function
        that had been deliberately left unimplemented in the card-
        semantics backend (free-form comments have been replaced by
        structured relationships, and calling it would only raise).
        Replaced with reading the note event that writing notes or
        appending a finding already emits, on the same event stream and
        the same criterion used for every other change — not restoring an
        old comment-reading capability, but wiring "a card has new
        content" into the change-detection mechanism that already exists,
        so it's no longer "some changes are visible, others aren't."
        """
        sc, err = await scope_visible(io, ctx, project, board, "work_changes")
        if err:
            return err
        if VIEWER.is_anonymous():
            return VIEWER.deny("work_changes")
        viewer = PC.current_or(None)
        boards, truncated, dropped = await io(_pickup_boards, sc["board"], viewer)

        visible = await _visible_boards(io, boards, viewer)

        per_board = max(20, min(int(limit or 100), 100))
        changes = []
        hit_cap = False
        for board_name in visible:
            events = await io(K.events_after, since, board=board_name, limit=per_board,
                              kinds=_CHANGE_EVENT_KINDS)
            if len(events) >= per_board:
                hit_cap = True

            card_ids = sorted({str(item.get("card") or "") for item in events if item.get("card")})
            titles = {}
            for card_id in card_ids:
                obs = await io(K.card_observation, card_id, board=board_name)
                titles[card_id] = ((obs.get("card") or {}).get("title")
                                   if isinstance(obs, dict) else None)

            for item in events:
                card_id = str(item.get("card") or "")
                kind = item.get("kind")
                payload = item.get("payload") if isinstance(item.get("payload"), dict) else {}
                if kind == "note":
                    # the shape matches the old comment entry exactly — no
                    # consumer needs to change, only where this content
                    # comes from changed (the event stream, not
                    # re-calling an already-unimplemented function)
                    changes.append({
                        "kind": "comment",
                        "board": board_name,
                        "card": card_id,
                        "title": titles.get(card_id),
                        "at": item.get("created_at"),
                        "summary": _short("%s: %s" % (payload.get("edge") or "note",
                                                       payload.get("preview") or "")),
                        "author": payload.get("by"),
                    })
                    continue
                changes.append({
                    "kind": "event",
                    "event_kind": kind,
                    "board": board_name,
                    "card": card_id,
                    "title": titles.get(card_id),
                    "at": item.get("created_at"),
                    "summary": _event_summary(item),
                })

        changes.sort(key=lambda item: (str(item.get("at") or ""), str(item.get("board") or ""),
                                       str(item.get("card") or ""), str(item.get("kind") or "")))
        sliced = changes[:max(1, int(limit or 100))]
        out = {
            "project": sc["board"], "via": sc["via"], "board": sc["board"],
            "boards": visible, "since": since, "now": _now_iso(),
            "count": len(sliced), "changes": sliced,
            "truncated": bool(truncated or hit_cap or len(changes) > len(sliced)),
        }
        if out["truncated"]:
            note = []
            if truncated:
                note.append(f"活板数超过上限 {BOARDS.PICKUP_BOARD_LIMIT},少扫 {dropped} 块")
            if hit_cap or len(changes) > len(sliced):
                note.append("增量结果按 limit 截断")
            out["truncated_note"] = "；".join(note)
        return out

    @mcp.tool()
    async def work_report(card: str, kind: str, need: str | None = None, crosses: str | None = None,
                          suggest_role: str | None = None, target_project: str | None = None,
                          body: str | None = None, by: str = "claude-code", run_id: int | None = None,
                          project: str | None = None, board: str | None = None,
                          ctx: Context | None = None) -> dict:
        """An inner-loop outbox report. While working a card in the inner loop,
        write only facts about that card itself; the brain surfaces
        these events for the cockpit and downstream roles to consume.
        The rule: when scope stays within this card, stay in the inner
        loop, never report, just do the work; when scope crosses a role
        or project boundary, report with kind='discovery' and a
        suggested role or target project for the brain to route; done,
        fail, and blocked are self-reported events. run_id is the value
        work_next gave you, scoped to that run. The inner loop never
        changes board structure — it only emits events. kind is one of
        status/done/fail/blocked/discovery."""
        import report_work
        return await report_work.report(
            io, scope_visible, card, kind, need=need, crosses=crosses,
            suggest_role=suggest_role, target_project=target_project, body=body,
            by=by, run_id=run_id, project=project, board=board, ctx=ctx)
