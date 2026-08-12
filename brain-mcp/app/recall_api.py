"""brain-mcp - recall_api: cross-cutting, read-only recall.

Read-only recall across three surfaces: memory, notebook, and board.
Under the standing principle that a read-only recall with no side
effects can be called directly, and a hook also relies on this to
inject context. A thin L3 adapter wrapper around existing tools, never
touching the underlying CLI directly. Registered on both the hand
surface and the cockpit.

recall_board must be persona-aware, guarding worker-hand blindness: on
the hand surface, only a caller's own cards come back (the mine view,
the old my-work behavior); a whole-board view (any view other than
mine — listing, boards, or digest) is denied to anything but the
orchestrator — full-board visibility isn't given to a worker hand.

"""
import kanban_tools as K
import memory_tools as M
import notebook_tools as NB
import persona as PERSONA
import project_scope as P
import scope as SCOPE
import team_tools as TEAM
import viewer as VIEWER
import workitem_dispatch as DISPATCH
from mcp.server.fastmcp import Context


def _project_live_boards(project_board):
    """The boards this project should have scanned: its active WorkItems'
    boards plus the project board itself.

    Falls back to scanning only the project board when this can't be
    computed (the WorkItem store is unreachable) — under-reporting work
    is better than raising an error, but it must never silently widen to
    an unbounded listing instead, which would mix in another project's
    cards.

    ## Switched to a properly project-scoped function, fixing a real, pre-existing correctness gap along the way

    This used to call the old live-boards function with a project list
    passed in. But that function never actually filtered by project at
    all — the project list was only ever stuffed into the result set,
    while the function body went on to add every active-status
    WorkItem's board in unconditionally. In other words, the very
    comment above stating "must never mix in another project's cards"
    was, before this fix, being violated by the code sitting right
    beneath it.

    The replacement function is the one that actually narrows by
    project on the same underlying data, and passing no owner skips the
    second layer of narrowing — exactly the semantics needed here, and
    it already existed.
    """
    boards = [project_board]
    try:
        from workitem_boards import pickup_boards
        scanned, _truncated, _dropped = pickup_boards(project_board)
    except Exception:  # noqa: BLE001
        return boards
    return sorted(set(scanned) | {project_board})


def _mine_across_boards(roles, status, project_board, limit=50):
    """Fetches "cards assigned to me" per active board, then merges.

    Each board is queried separately for role-filtered cards, then
    merged and deduplicated by board name. truncated is reported
    honestly — showing a hand an incomplete list without saying so would
    let them believe they simply have no work left.
    """
    cards = []
    scanned = _project_live_boards(project_board)
    truncated = False
    for slug in scanned:
        got = K.list_for_roles(roles, status=status, board=slug, limit=limit)
        for card in got.get("cards") or []:
            if len(cards) >= limit:
                truncated = True
                break
            entry = dict(card)
            entry["board"] = slug          # a card now spans boards;
            # without its board name attached, it can't be located again
            cards.append(entry)
        if truncated:
            break
    return {"board": project_board, "boards_scanned": scanned, "roles": sorted(set(roles or [])),
            "status": status, "count": len(cards), "cards": cards, "truncated": truncated}


def _not_visible(board):
    """Returns the same response for "invisible" as for "doesn't exist" —
    its shape defined in exactly one place.

    This function only forwards; the gate has exactly one
    implementation. An earlier redesign replaced 32 separate checklists
    with a single cross-cutting rule, and since it's meant to be a
    single rule, it can't be reassembled a second time here. A dedicated
    selftest assertion specifically guards against a second place
    independently constructing a board-not-found response.
    """
    return SCOPE.not_visible(board)


def _boards_for(viewer):
    """Filters a board listing by visibility.

    A live wi_* board is a runtime resource, one per work item — filtered
    by ownership; a project board is a declaration-time container —
    shown whenever members is undeclared, meaning unpartitioned (the
    full criterion lives in an existing visibility check; not
    reimplemented here).

    current is filtered the same way: pointing at a board you can't see
    would itself reveal that it exists.
    """
    raw = K.boards() or {}
    resolver = DISPATCH.OwnerResolver()
    kept = [b for b in (raw.get("boards") or [])
            if resolver.visible(str((b or {}).get("slug") or ""), viewer)]
    current = raw.get("current")
    if current and not resolver.visible(str(current), viewer):
        current = None
    return {"current": current, "boards": kept}


def register(mcp, *, io, persona=None):
    @mcp.tool()
    async def recall_memory(query: str | None = None, scope: str = "auto", list: bool = False,
                            project: str | None = None, board: str | None = None,
                            ctx: Context | None = None) -> dict:
        """RECALL personal memory, read-only: global (who you are, preferences,
        cross-project conventions) plus accumulated notes for this
        project. Passing query searches; list=True lists what's
        available (global files, each project's own namespace, and the
        current project); passing neither reads the full text. scope is
        auto (sees both), global, or project. project is passed
        explicitly on the main path; if omitted, this falls back to
        working-directory detection, a deprecated path. Call this before
        deciding or acting.
        (Writing memory isn't on the hand surface: a hand's own learning
        flows back through a separate deposit path; writing memory
        directly is a founder-console action.)"""
        if list:
            sc = await P.resolve(ctx, project=project, board=board)
            return await io(M.list_, slug=sc.get("board"))
        slug = None
        if scope in ("auto", "project"):
            sc = await P.resolve(ctx, project=project, board=board)
            if "error" in sc and scope == "project":
                return sc
            slug = sc.get("board")
        if query:
            return await io(M.search, query, scope=scope, slug=slug)
        return await io(M.read, scope=scope, slug=slug)

    @mcp.tool()
    async def recall_notebook(query: str | None = None, path: str | None = None) -> dict:
        """RECALL the OC knowledge notebook, a plain-markdown knowledge base,
        read-only. Passing query searches cross-project accumulated
        knowledge and lessons; passing path reads one article, using a
        relative path from a query hit. Passing neither prompts to query
        first."""
        if path:
            return await io(NB.read, path)
        if query:
            return await io(NB.search, query)
        return {"error": "missing-arg", "hint": "传 query=… 搜,或 path=… 读某篇。"}

    @mcp.tool()
    async def recall_board(view: str = "mine", executor: str = "claude-code", status: str = "ready",
                           since_event_id: int = 0, project: str | None = None,
                           board: str | None = None, ctx: Context | None = None) -> dict:
        """RECALL board state, read-only, persona-aware, guarding worker-hand
        blindness.
        - view='mine' (default, available to both hand and cockpit):
          lists cards assigned to you (assignee's hand equals the
          executor) — a read-only query for a person picking a card;
          claiming and executing go through the dispatch loop and bridge
          instead, never an autonomous pull.
        - view='list' (cockpit only): lists the whole board by status
          (ready/blocked/running/done/triage; empty means all).
        - view='boards' (cockpit only): lists every board (= project)
          plus the current one.
        - view='digest' (cockpit only): a per-turn board refresh —
          current state plus changes since a given event id plus
          optional injectable text, a pull-based model.
        A whole-board view (list/boards/digest) called on the hand
        surface is denied — full-board visibility isn't given to a
        worker hand.

        Row-level ownership filtering runs as defense in depth alongside
        the persona gate above, not as a substitute for it: the persona
        gate decides whether this surface has a whole-board view at all;
        ownership filtering decides whether these particular rows are
        yours. The persona gate is planned to eventually be removed, at
        which point ownership filtering becomes the sole remaining rule
        — so it's added first and removed second, since the reverse
        order would leave a gap where neither gate is in effect."""
        if view != "mine" and not PERSONA.is_orchestrator():
            return PERSONA.denied("recall_board")
        # an unresolvable identity gets no runtime resource at all —
        # never falls back to a process-level or founder identity, since
        # an anonymous public-facing request can reach this path
        who = VIEWER.resolve()
        if not who:
            return VIEWER.deny("recall_board")
        # view=boards is a global operation (lists every board, matching
        # an older listing behavior) — not project-bound, so it returns
        # before project resolution runs; otherwise a bare client with
        # no roots and no project parameter would be blocked by
        # resolution with an error, unable to get a board list at all —
        # the root cause of a real, previously tracked bug
        if view == "boards":
            return await io(_boards_for, who)
        sc = await P.resolve(ctx, project=project, board=board)
        if "error" in sc:
            return sc
        # a single-board view (list/digest) only needs visibility judged
        # at board granularity — one board has exactly one owner. This
        # also happens to close a real leak: a board digest assembles
        # cards into an injectable text blob, and filtering the card
        # list afterward couldn't scrub that text — judging visibility
        # before entering means the text is never even generated
        if view in ("list", "digest") and not await io(DISPATCH.can_see, sc["board"], who):
            return _not_visible(sc["board"])
        if view == "mine":
            roles = TEAM.roles_for_hand(executor)
            # cross-board merging. Once board granularity changed from
            # one board per project to one board per work item, querying
            # only the project's own single board would leave a worker
            # hand able to claim zero cards, since all the actual work
            # lives on its own wi_* boards — the single most severe
            # functional break in that migration, fixed here by querying
            # every one of the project's active boards and merging the
            # results. Backlog only has two-segment project/unit boards;
            # there's no single-segment project fallback
            out = {"project": sc["board"], "executor": executor,
                   **(await io(_mine_across_boards, roles, status, sc["board"]))}
            # the mine view merges across multiple boards, so ownership
            # has to be judged card by card — board granularity can't
            # express it. Reuses the same split logic the dispatch gate
            # uses: someone else's card joins neither list — not
            # appearing is how it's excluded
            kept, orphan = await io(DISPATCH.resolve, out.get("cards") or [], who)
            out["cards"] = kept
            out["count"] = len(kept)
            if orphan:
                # follows the same convention as the dispatch loop:
                # states an ownership-invariant violation plainly, made
                # to stand out rather than passing quietly
                out["unattributed"] = len(orphan)
                out["unattributed_note"] = (
                    f"{len(orphan)} 张卡判不出归属,故不出现在任何人的清单里。"
                    "这表示新写入链违反 owner 不变式，需要修复写入源。")
            return out
        if view == "digest":
            return {"project": sc["board"], "via": sc["via"],
                    **(await io(K.board_digest, board=sc["board"], since_event_id=since_event_id))}
        # view == 'list' (or any whole-board status filter)
        st = None if status in ("all", "list", "") else status
        return {"project": sc["board"], "via": sc["via"],
                **(await io(K.list_cards, status=st, board=sc["board"]))}
