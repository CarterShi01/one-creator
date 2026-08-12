"""Raw tool primitives for the founder console.

Write/housekeeping primitives moved out of the hand surface, keeping
their old names. Nearly all are registered for the cockpit orchestrator
only (a conditional registration in the server, plus a call-time
fallback here) — they exist as a manual fallback for the founder
console. On the happy path, a hand updates Backlog/lease state through
the work-signal channel via Brain Execution; housekeeping likewise only
ever runs through a declared Brain intent — there is no fallback path
through the old Hermes kanban/bridge.

Three exceptions: card cancellation and card commenting have already
moved onto the hand surface (a non-happy-path addition), and card
unblocking has too (unblocking once a human-in-the-loop item has been
resolved). The first two are justified by create/cancel symmetry — if
you can create something, you should be able to void it, otherwise a
person is locked inside their own mistake; the third is justified by the
requirement that whichever surface answers a pending human-in-the-loop
item must be able to resume the same card that raised it. These tool
bodies deliberately carry no extra persona early-exit of their own — the
boundary is enforced by the server's registration gate and its tool-set
intersection, not by the tool body. Don't casually add an early-exit
back in — that would leave the surface open while the tool still
silently refuses.

Note: the underlying helpers are always exported from their own modules
and called directly elsewhere without going through MCP at all — this
module only wraps a subset of them as MCP tools; removing a wrapper here
doesn't affect those native call paths.

"""
import kanban_tools as K
import memory_tools as M
import mutation_contract as MUTATION
import persona as PERSONA
import principal_ctx as PC
import project_scope as P
from mcp.server.fastmcp import Context


def _override_trace(board, task_id, reason, outcome="canceled"):
    """Override paper trail: reasoning lands on the card, an index entry
    lands in Records.

    ## Why this exists

    The difference between a healthy escape hatch and a broken system
    is whether a deviation gets recorded. The classic cautionary example
    is a workflow tool's manual "mark success" — you're telling the DAG
    the task succeeded when it didn't, but the UI always shows that it
    was manually marked. An override capability that leaves no trace
    degrades into pure decoration.

    ## Why the reasoning doesn't go into Records' evidence-refs field

    Records is a metadata-only receipt index; its evidence-scheme set is
    a closed list accepting only scheme-shaped references, never free
    text. Reasoning is free text. So it splits into two places, each
    where it belongs:

      - reasoning goes to the card's own comment, visible right where a
        person is looking — the same reason card commenting and card
        cancellation were opened onto the hand surface together;
      - the index goes to Records, with the card's own ref as target.

    ## Why a failed paper trail doesn't roll back the action

    By the time this runs, the Backlog card has already been voided.
    A paper trail that fails to write is reported honestly as a failure,
    never inverted into making a successful void look like it failed —
    the same discipline used elsewhere for receipt-writing.
    """
    note = (reason or "").strip()
    trace = {}
    body = "【作废】理由:%s" % (note or "(未填 —— 三个月后没人知道这张卡为什么没做)")
    try:
        K.comment(task_id, body, board=board, author="override")
        trace["reason_on_card"] = True
    except Exception as error:  # noqa: BLE001
        trace["reason_on_card"] = False
        trace["reason_error"] = "%s: %s" % (type(error).__name__, str(error)[:120])
    try:
        import records_tools
        who = str(PC.current_or(None) or PERSONA.persona() or "unknown")
        records_tools.append(
            "override:%s:%s" % (board, task_id), "run", _utc_now(), who,
            ["kanban://%s/%s" % (board, task_id)], outcome,
            ["kanban://%s/%s" % (board, task_id)])
        trace["receipt"] = True
    except Exception as error:  # noqa: BLE001
        trace["receipt"] = False
        trace["receipt_error"] = "%s: %s" % (type(error).__name__, str(error)[:120])
    return trace


def _utc_now():
    import datetime
    return datetime.datetime.now(datetime.timezone.utc).isoformat(
        timespec="milliseconds").replace("+00:00", "Z")


def register(mcp, *, io, persona=None, tools=None):
    allowed = set(tools or PERSONA.DEMOTED)

    def expose(name):
        return mcp.tool() if name in allowed else (lambda fn: fn)

    @expose("kanban_complete")
    async def kanban_complete(task_id: str, result: str, summary: str | None = None,
                              expected_run_id: int | None = None,
                              project: str | None = None, board: str | None = None,
                              ctx: Context | None = None) -> dict:
        """Manual cockpit action: Finish a card (->done) and record the result.
        Pass expected_run_id so a superseded run's completion is
        atomically rejected. The happy path does this natively through
        the bridge; this exists as a founder-level fallback."""
        if not PERSONA.is_orchestrator():
            return PERSONA.denied("kanban_complete")
        sc = await P.resolve(ctx, project=project, board=board)
        if "error" in sc:
            return sc
        return await io(K.complete, task_id, result, summary=summary,
                        expected_run_id=expected_run_id, board=sc["board"])

    @expose("kanban_block")
    async def kanban_block(task_id: str, reason: str, expected_run_id: int | None = None,
                           project: str | None = None,
                           board: str | None = None, ctx: Context | None = None) -> dict:
        """Manual cockpit action: Block a card (->blocked) for human review, an
        irreversible action, or genuine uncertainty. Pass expected_run_id
        so a superseded run's block is atomically rejected — the same
        guard used by the complete action. The happy path uses a
        blocked work-signal instead; this exists as a founder-level
        fallback."""
        if not PERSONA.is_orchestrator():
            return PERSONA.denied("kanban_block")
        sc = await P.resolve(ctx, project=project, board=board)
        if "error" in sc:
            return sc
        return await io(K.block, task_id, reason, expected_run_id=expected_run_id, board=sc["board"])

    # removed: card-claiming was retired along with the old Hermes
    # kanban backend it depended on.
    #
    # before removal it was actually writing cross-backend: the default
    # backend was already the new one, but claiming had no implementation
    # on it, so the wildcard re-export never covered it — pressing this
    # tool wrote a ready-to-running transition into the old backend's own
    # database, while the board's actual card lived in the new backend.
    # No error, just a write landing somewhere nobody read it.
    #
    # there's no equivalent action on the new execution surface: "in
    # flight" is a lease concern now, card status itself doesn't change.
    # Claiming a card goes through the dispatch pull path instead — there
    # is no atomic ready-to-running transition to perform anymore

    @expose("kanban_comment")
    async def kanban_comment(task_id: str, body: str, project: str | None = None,
                             board: str | None = None, author: str = "claude-code",
                             ctx: Context | None = None) -> dict:
        """Appends a progress or decision note to a card as an audit trail entry.
        A hand's own inner loop reports through the normal work-report
        channel instead; this tool is the lowest-cost carrier for an
        override paper trail — zero structural risk, just appends text
        to a card.

        Also present on the hand surface (a non-happy-path addition),
        deliberately with no orchestrator-only early exit of its own —
        if only the cockpit could leave a paper trail, "deviation must be
        recorded" would only apply to the people who never deviate. The
        boundary is enforced by the registration gate and tool-set
        intersection, not by this tool body."""
        sc = await P.resolve(ctx, project=project, board=board)
        if "error" in sc:
            return sc
        return await io(K.comment, task_id, body, board=sc["board"], author=author)

    @expose("kanban_cancel")
    async def kanban_cancel(task_id: str, reason: str | None = None,
                            project: str | None = None,
                            board: str | None = None, ctx: Context | None = None) -> dict:
        """Voids a card (-> archived) — the board-side async-hand cancellation
        channel. Closes its run, so an in-flight hand's late-arriving
        completion is bounced by the run-id guard; dependents get
        recomputed. Doesn't kill any remote process — a hand notices
        through its own liveness polling and stops itself.

        Also present on the hand surface (a non-happy-path addition),
        justified by symmetry: a hand that can create a card should be
        able to void a card it created — otherwise a person is locked
        inside a mistake they just made. Deliberately no orchestrator-
        only early exit here either.

        This is voiding, not undo or rollback: archived is an exit
        state, not deletion — history stays queryable, but there is no
        path back out of archived. Never describe this to a user as
        "undo," since that sets an expectation of reversibility that
        doesn't exist. This doesn't deadlock downstream work — an
        archived parent no longer blocks its children, treated the same
        as done.

        The reason is (1) left as a comment on the card itself, visible
        to a person, and (2) indexed in Records. A hand should always
        fill it in — three months later, it's the only thing that can
        explain why this card never got done."""
        sc = await P.resolve(ctx, project=project, board=board)
        if "error" in sc:
            return sc
        r = await io(K.cancel, task_id, board=sc["board"])
        if isinstance(r, dict) and r.get("error"):
            return r
        trace = await io(_override_trace, sc["board"], task_id, reason)
        return {**(r if isinstance(r, dict) else {"result": r}), "override_trace": trace}

    # removed: the board-sweeping housekeeping tool. It was the cockpit
    # entry point for a sweep whose two responsibilities have no
    # equivalent on the new execution surface: reclaiming is now handled
    # automatically by lease TTL expiry inside a transaction, and
    # promoting doesn't exist at all anymore, since ready is a graph-
    # derived value computed on demand, not a stored state. Leaving a
    # button that does nothing when pressed is worse than no button

    # founder-console release surface
    # an earlier decision left these unimplemented, recorded as "Brain
    # side genuinely has no matching tool yet" — a functionality gap, not
    # a deliberate security decision, since the engine-side equivalent
    # had existed all along. Added here per the standing rule that a
    # functionality limitation with no deliberate rationale should be
    # removed rather than left standing. Distinct from claim, sweep, and
    # dependency-edge editing, each of which was individually reviewed
    # and deliberately not released — these were not
    @expose("kanban_unblock")
    async def kanban_unblock(task_id: str, reason: str | None = None,
                             expected_run_id: int | None = None,
                             project: str | None = None, board: str | None = None,
                             ctx: Context | None = None) -> dict:
        """Cockpit/bot action: Release a blocked card so its dependency graph can
        move again.

        Every entry in the "awaiting your yes" decision queue is a
        blocked card — this is the action that queue corresponds to.
        Once released, dependency recomputation decides whether it moves
        to ready or keeps waiting on a parent; the returned status
        reports which bucket it actually landed in, never pretending a
        hand is waiting the moment this is pressed. A stale response
        forbids an automatic retry — a person must re-decide after
        refreshing."""
        sc = await P.resolve(ctx, project=project, board=board)
        if "error" in sc:
            return sc
        return await io(K.unblock, task_id, reason=reason,
                        expected_run_id=expected_run_id, board=sc["board"])

    @expose("kanban_reassign")
    async def kanban_reassign(task_id: str, assignee: str,
                              expected_run_id: int | None = None,
                              project: str | None = None, board: str | None = None,
                              ctx: Context | None = None) -> dict:
        """Cockpit/bot action: Hand a card to a different role/hand.

        A running card is rejected: an in-flight hand still holds that
        run, so changing the assignee changes only the label, never the
        actual ownership. Reassigning requires canceling first or
        waiting for it to stop — the same reasoning behind not releasing
        card-claiming onto this surface."""
        if not PERSONA.is_orchestrator():
            return PERSONA.denied("kanban_reassign")
        sc = await P.resolve(ctx, project=project, board=board)
        if "error" in sc:
            return sc
        return await io(K.reassign, task_id, assignee,
                        expected_run_id=expected_run_id, board=sc["board"])

    # removed: setting card-level priority. Card-level priority was
    # retired entirely — see the four-point reasoning documented
    # elsewhere. In short: written but never read, while the axis that
    # actually drives sorting lives one layer up instead

    # board read tools
    # kept in the same module as the write primitives above, since they're
    # gated by the same lock (cockpit/bot only) — but these are read-only
    @expose("kanban_subgraph")
    async def kanban_subgraph(task_id: str, project: str | None = None,
                              board: str | None = None, limit: int = 500,
                              ctx: Context | None = None) -> dict:
        """Cockpit/bot action: Read one Card execution subgraph: the root card
        plus every ancestor it depends on. Metadata only — no body or
        comments. The frontend layers its rendering using the returned
        depth field, with no layout algorithm needed."""
        if not PERSONA.is_orchestrator():
            return PERSONA.denied("kanban_subgraph")
        sc = await P.resolve(ctx, project=project, board=board)
        if "error" in sc:
            return sc
        return await io(K.subgraph, task_id, board=sc["board"], limit=limit)

    @expose("kanban_card")
    async def kanban_card(task_id: str, project: str | None = None,
                          board: str | None = None, ctx: Context | None = None) -> dict:
        """Cockpit/bot action: Read ONE card's detail on demand, including its
        body and comments.

        This is the only exit point for a card's body: a snapshot is
        always metadata-only, and a card's full body can only ever be
        fetched on demand, used transiently. A constructive allowlist —
        fields such as worker context (meant for a hand, not a person),
        the creator saga marker, and internal routing skills are never
        exposed; whatever isn't explicitly picked doesn't exist on the
        way out.
        """
        if not PERSONA.is_orchestrator():
            return PERSONA.denied("kanban_card")
        sc = await P.resolve(ctx, project=project, board=board)
        if "error" in sc:
            return sc
        raw = await io(K.get, task_id, board=sc["board"])
        if not isinstance(raw, dict) or raw.get("error"):
            return raw
        # the source of run_id changed, but its meaning didn't: it's
        # still the guard handle a write action must pass back unchanged.
        #
        # before this change, run_id was read off a column belonging to
        # the old backend — and a card on the new backend has no such
        # field and shouldn't, since writing runtime facts into markdown
        # would conflict with the database. So it always came back None,
        # meaning the complete/block tools never got a real handle,
        # meaning the run-id guard silently spun with nothing to check —
        # and a spinning guard is silent: a late completion would be
        # written through as though nothing was wrong.
        #
        # the new authority is the lease mechanism; this is the read
        # point for it. No longer narrowed to an integer type either,
        # since lease verification compares by string form and treats
        # run_id as an opaque handle — filtering by integer type would
        # turn a legitimate string-form run into None
        obs = await io(K.card_observation, task_id, board=sc["board"])
        run_id = ((obs.get("card") or {}).get("run_id")
                  if isinstance(obs, dict) and not obs.get("error") else None)
        return {
            "id": str(raw.get("id")),
            "title": raw.get("title") or "",
            "status": raw.get("status"),
            "assignee": raw.get("assignee"),
            "run_id": run_id,
            "body": raw.get("body"),
            "result": raw.get("result"),
            "parents": [{"id": str(p.get("id")), "result": p.get("result")}
                        for p in (raw.get("parents") or [])],
            "comments": [{"author": c.get("author"), "body": c.get("body")}
                         for c in (raw.get("comments") or [])],
            "attachments": [{"filename": a.get("filename"), "content_type": a.get("content_type"),
                             "size": a.get("size")} for a in (raw.get("attachments") or [])],
        }

    @expose("memory_write")
    async def memory_write(content: str, scope: str = "project", title: str | None = None,
                           project: str | None = None, board: str | None = None,
                           ctx: Context | None = None) -> dict:
        """Cockpit action: SAVE a note to personal memory. scope is project
        (the default, this project's own namespace) or global (cross-
        project). Never writes the curated MEMORY.md/USER.md files — the
        promotion step is deliberately left to a person. A hand's own
        learning flows through a separate deposit path instead, gated by
        a weekly reflection pass."""
        if not PERSONA.is_orchestrator():
            return PERSONA.denied("memory_write")

        async def _write():
            if scope == "global":
                return await io(M.write, content, scope="global", title=title)
            sc = await P.resolve(ctx, project=project, board=board)
            if "error" in sc:
                return sc
            return await io(M.write, content, scope="project", slug=sc["board"], title=title)

        return await MUTATION.execute_async("memory_write", _write)

    @expose("memory_ingest_adr")
    async def memory_ingest_adr(markdown: str, project: str | None = None,
                                board: str | None = None, ctx: Context | None = None) -> dict:
        """Cockpit action: Ingest ONE ADR's markdown into THIS project's memory,
        attaching a compact summary so the decision can be recalled even
        without a repo checkout present. Reads one ADR file's content
        passed in; call once per ADR."""
        if not PERSONA.is_orchestrator():
            return PERSONA.denied("memory_ingest_adr")

        async def _ingest():
            sc = await P.resolve(ctx, project=project, board=board)
            if "error" in sc:
                return sc
            return await io(M.ingest_adr, markdown, slug=sc["board"])

        return await MUTATION.execute_async("memory_ingest_adr", _ingest)
