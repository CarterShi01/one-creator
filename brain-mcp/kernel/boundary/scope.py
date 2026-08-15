"""brain-mcp - kernel/boundary/scope: **the gate that runs before touching
any runtime resource**.

## One rule, one implementation

This module replaced 32 separate per-surface closed sets with **a
single cross-cutting rule**. Being one rule means it must have exactly
one implementation -- otherwise it's the same truth copied a second
time, and this time a copying mistake costs you **cross-tenant leakage**.

Every board-scoped intent tool (`recall_board` / `work_*` /
`team_commit` / `learn_deposit` / `team_discuss` ...) calls `check()`
right after resolving the board and before actually doing anything.

## Two checks, in an order that must not change

    1. Unrecognized identity -> `anonymous` (the public-network surface
       lands here when there's no credential). **Never falls back to
       process-level or the founder.**
    2. Board not visible -> `board-not-found`.

Check 2 **deliberately returns the same answer as "this board doesn't
exist"** -- being able to distinguish "there's no such board" from
"there is one, but you can't see it" is itself an information leak
(same discipline as `workitem_api`'s workitem-not-found rule).

## Why the write path also uses "visibility" instead of checking owner directly

The write path was originally supposed to check owner (exclusive
access). But **project boards can't determine an owner today**
(`owner_of_board` deliberately refuses to guess when member count != 1,
and in practice, of 5 declared projects, 0 have written `members`), so
enforcing owner directly would lock the entire existing workflow.

So it's unified on visibility for now -- that already closes the real
hole (**knowing a board name/card number would otherwise let you drop
cards onto someone else's board, or read their cards**); once project
declarations actually populate `members`, the write path can be
tightened to owner-only, and at that point tightening it won't lock
anyone out unfairly. This ordering is a **capability limitation, not a
matter of will** -- written down here so nobody mistakes it for an
oversight later.
"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import viewer as VIEWER  # noqa: E402

_RESOLVERS = {}


def register(kind, fn):
    _RESOLVERS[kind] = fn


def _resolver(kind):
    fn = _RESOLVERS.get(kind)
    if fn is None:
        raise RuntimeError("scope resolver %r 未注入 —— 检查 app/wiring.py" % kind)
    return fn


def not_visible(board):
    """The **same** answer for both invisible and nonexistent."""
    return {"error": "board-not-found", "board": board,
            "reason": "没有这块板,或它不归你(两种情况刻意给同一个回答)。"}


def viewer():
    """Return the already-normalized caller for a use case that must pass
    identity into a worker-thread domain operation after :func:`check`.

    Context variables deliberately are not ambient authority inside those
    domain workers; the authorized identity crosses that boundary explicitly.
    """
    return VIEWER.resolve()


async def check(io, board, tool):
    """Can this board be touched? Yes -> `None`; no -> an error dict the caller can return directly."""
    who = VIEWER.resolve()
    if not who:
        return VIEWER.deny(tool)
    if not await io(_resolver("can_see"), board, who):
        return not_visible(board)
    return None


def check_sync(board, tool):
    """Synchronous version (for call sites not on an async path). Semantics are identical to `check`."""
    who = VIEWER.resolve()
    if not who:
        return VIEWER.deny(tool)
    if not _resolver("can_see")(board, who):
        return not_visible(board)
    return None
