"""brain-mcp - app/dispatch: the team write/orchestration surface for the
control-center mode.

Two tools, sharing the same surface since a recent decision:
  - committing a plan into cards: any hand can initiate it, since
    planning happens before or outside of claiming a card, never on the
    execution path itself — the single-writer rule stays intact,
    brain-mcp remains the sole writer, what changed is only who can
    request it.
  - discussion: became synchronous and moved onto the hand surface.
    It went from an asynchronous control action that created a
    discussion card to something that runs entirely within the current
    conversation and returns only a memo — the criterion that used to
    exclude it (occupying attention outside this conversation) no
    longer applies. It's now the "convene" facet of the asking command,
    not a standalone command.

Worker-hand blindness stays intact: the first half of blindness (not
seeing the whole board) is independently guarded by a runtime check
elsewhere, with no dependency on this surface's membership logic.
team's own read-only consult surface (a resource hub) has already moved
into its own module. A thin L3 wrapper adapter layer, never touching
the underlying CLI dependency directly.

"""
import importlib.util as _ilu
import os as _os

import persona as PERSONA
from mcp.server.fastmcp import Context

# these imports were removed together once discussion became
# synchronous — they previously served only the discussion-card write
# action itself (board resolution, visibility checking, card body
# serialization). Without creating a card, there's no longer a "which
# board does this write to" question, so what those gates guarded no
# longer exists; keeping the imports around would only make someone
# think they're still doing something

_DRIVER = None


def _discuss_driver():
    """Lazily loads the discussion driver.

    Its filename contains a hyphen, so a plain import statement would be
    a syntax error — it can only be loaded dynamically by path. Laziness
    is required here: import time shouldn't drag the driver's own
    dependencies into every server startup — it needs no external
    provider at import time, but does need the provider binary once it
    actually runs, and server assembly on a bare host shouldn't fail
    just because of that.
    """
    global _DRIVER
    if _DRIVER is None:
        path = _os.path.join(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))),
                             "offline", "dispatch", "oc-discuss.py")
        spec = _ilu.spec_from_file_location("oc_discuss_driver", path)
        module = _ilu.module_from_spec(spec)
        spec.loader.exec_module(module)
        _DRIVER = module
    return _DRIVER


def register(mcp, *, io, persona=None, tools=None):
    """Registers by surface. Both plan-commit and discussion are now on the
    hand surface.

    The tools parameter is kept and must still be passed: the two tools
    happen to share a surface right now, but "happen to share" isn't a
    structural fact — dropping this parameter would revert "the surface
    is decided by the caller's own closed set" back to "the whole group
    moves together," so the next time either tool's surface changes, it
    would silently drag the other one along. This is exactly the shape
    an earlier decision split the two tools apart to prevent.
    """
    allowed = set(tools if tools is not None else (PERSONA.PLAN_INTENTS | PERSONA.TEAM_INTENTS))

    def expose(name):
        return mcp.tool() if name in allowed else (lambda fn: fn)

    @expose("team_commit")
    async def team_commit(subtasks: list[dict], goal: str | None = None,
                          workitem_ref: str | None = None,
                          root_assignee: str | None = None,
                          planner_ref: str | None = None,
                          project: str | None = None, board: str | None = None,
                          ctx: Context | None = None) -> dict:
        """Makes this work's execution graph exist — commits a finalized,
        decomposed plan into board cards. Brain remains the board's sole
        writer.

        subtasks is a list of items each carrying `title`, optional
        `body`, optional `assignee`, and optional `depends_on` containing
        zero-based indices into this same list (`dependencies` and
        `parents` are accepted aliases); assignee is automatically validated and rewritten
        against a real profile. planner_ref declares which planner you
        are, written into this work's own provenance field.

        Landing on the board always requires a WorkItem. Two usage
        modes, chosen naturally by which parameters are passed: passing
        an existing work item's ref commits onto that work's own
        execution graph declaratively — creates a subgraph if none
        exists, extends it if one does, and raises explicitly on a
        terminal state rather than silently doing nothing; passing none
        instead creates a new WorkItem first (with its root card) using
        the given goal, then decomposes underneath it.

        There are no more free-floating cards — a card committed outside
        a WorkItem is invisible to work-item listing, and a business
        view would silently under-report ongoing work. To work without
        landing on the board at all, simply don't call this tool — the
        criterion is still whether crossing that boundary is warranted.

        Any hand can call this, since planning happens before or outside
        of claiming a card, never on the execution path itself."""
        import plan_work
        return await plan_work.run(io, subtasks, goal=goal, workitem_ref=workitem_ref,
                                   root_assignee=root_assignee, planner_ref=planner_ref,
                                   project=project, board=board, ctx=ctx)

    @expose("team_discuss")
    async def team_discuss(question: str, panel: list[str] | None = None,
                           chair: str = "team-discuss", rounds: int = 4,
                           mode: str = "state_machine",
                           project: str | None = None, board: str | None = None,
                           ctx: Context | None = None) -> dict:
        """Convenes multiple profiles to synchronously debate one topic for a
        round — the discussion surface. A chair moderates while real
        profiles in the panel take turns speaking through the CLI,
        converging into a consensus/disagreement/recommendation memo
        returned directly.

        This is the "convene" facet of the asking command's fifth
        perspective, not a standalone command.

        ## Synchronous, no card created — the core of this change

        Historically this was asynchronous: creating a discussion card,
        routed through a dispatcher and a bridge to the driver. That
        asynchrony was never something discussion itself needed — it was
        the cost of borrowing an external provider's own worker
        lifecycle at the time. discuss() itself is a pure function,
        stating in its own docstring that it only produces a memo and
        transcript, never writing any board structure. Once board
        authority moved off that provider, there was no reason left to
        keep paying that cost — the loop lost nothing, only the card
        around it disappeared.

        This also means it no longer needs a board at all: without
        creating a card, there's no "which board does this write to"
        question anymore, so the scope check and resolution step were
        removed along with it, since they only ever guarded the
        card-creation write action.

        ## Who can call this: the hand surface

        The criterion narrowed from "borrowing another profile's
        attention is a control action" to "does this occupy attention
        outside the current conversation." In synchronous form, convening
        three roles for four rounds of debate has exactly the same
        structural impact as a hand thinking through four rounds itself:
        no board write, no worker slot occupied, budget spent in front of
        a person and interruptible. So the orchestrator-only gate was
        removed.

        The cost is real, though visible: one convene call is roughly an
        opening plus one round of speaking and one termination check per
        round, plus a synthesis pass. The asking command's own
        documentation states plainly that this step is optional, with
        self-directed thinking as the default.
        """
        if not (question or "").strip():
            return {"error": "empty question"}
        panel = [str(p) for p in (panel or ["architect", "security"]) if str(p or "").strip()]
        if not panel:
            return {"error": "empty panel"}
        try:
            out = await io(_discuss_driver().discuss, question.strip(), panel,
                           chair=chair, rounds=rounds, mode=mode)
        except Exception as error:  # noqa: BLE001 — a failed discussion
        # shouldn't interrupt the whole asking flow
            return {"error": "discuss failed: %s: %s" % (type(error).__name__, str(error)[:200])}
        return {"discussion": "done (sync)", "panel": panel, "chair": chair,
                "rounds_run": out.get("rounds_run"), "stop_reason": out.get("stop_reason"),
                "memo": out.get("memo"), "transcript": out.get("transcript"),
                "note": "纪要只在本次返回里,**不落卡**(/ask 零存储)。要留下走 /learn 或 /do。"}
