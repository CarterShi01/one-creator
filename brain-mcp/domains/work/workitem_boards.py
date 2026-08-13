"""Selects active WorkItems' Backlog unit boards, scoped by project and
owner.

The current contract: Backlog only has two-segment project/unit boards
— there is no single-segment project fallback board. This module
derives the card-scanning set from active WorkItems in the runtime
store, and provides a board-to-project mapping; it never owns Backlog's
own ground truth.

The following "why" section documents the problem as it existed before
a later fix — it describes historical evidence, not a compatibility
path still in effect.

## Why this module exists

Once board granularity became one board per WorkItem, board count
stopped tracking project count and started tracking "how many pieces of
work have ever been created historically." The old backend had no
primitive at all for deleting or archiving a board (verified across the
whole repo): accepting or canceling only archived the cards, the board
directory stayed behind, and a board-listing call would list it forever.

Before this module existed, four projection fan-outs plus a five-minute
housekeeping cron all consumed that unbounded listing directly. Left
unfixed, every snapshot build and every five-minute sweep would iterate
over every board belonging to work that had already finished — cost
growing linearly with history, and never shrinking back down.

So this module returns only live boards: boards of WorkItems still in
an active status, plus project boards (where legacy WorkItem cards live,
and where temporary cards belonging to no work item live too). A
terminal WorkItem's board never enters this set — the only honest
compensation available without a real deletion primitive: the board
can't be deleted, but nothing enumerates it anymore either.

## Boundary — don't misuse this

- This is not "which boards exist." For that, an unbounded listing
  function is still the right tool.
- This is "which boards should be scanned." The two stopped being
  equivalent once board granularity changed; conflating them re-adds
  the exact cost this module exists to remove.

"""

import _repo


def _open_store():
    _repo.ensure_brain_mcp()
    from workitem_object_store import WorkItemObjectStore
    return WorkItemObjectStore()


def _board_slug(manifest):
    """Converts a kanban ref into its project/unit board string; discarded
if the shape doesn't match."""
    ref = str((manifest.get("runtime") or {}).get("board_ref") or "")
    if not ref.startswith("kanban://"):
        return None
    slug = ref[len("kanban://"):]
    return slug or None


# a live-boards function was removed once the underlying wound it
# compensated for was fixed at the source
#
# it was a compensation layer: the old backend had no primitive for
# deleting a board, so an unbounded listing would grow linearly with
# history and never shrink, and a separate "which boards are still
# alive" calculation existed to keep dead boards out of the hot path.
#
# on the new backend that wound disappeared at the source — closing a
# work item archives its entire unit directory, using an underscore-
# prefixed name a plain listing naturally excludes, so a board actually
# disappears, and the unbounded listing itself only ever lists live
# boards now. The thing being compensated for is gone, so the
# compensation should go too — leaving it in place would just make it a
# second, competing answer to "which boards should be scanned," and two
# competing answers eventually disagree.
#
# it also carried a real, previously undiscovered correctness gap,
# recorded here so nobody copies the pattern later: passing a project
# list looked like "get active boards scoped to a project," but that
# parameter was only ever stuffed into the result set — the function
# body went on to add every active-status WorkItem's board in
# unconditionally, with no project filtering ever actually applied. Two
# callers that believed they were scoped to one project were, as a
# result, continually scanning other projects' boards too, despite their
# own comments explicitly stating that another project's cards must
# never be mixed in. Both callers now use a properly project-scoped
# function over the same underlying data instead


def board_projects(store=None, limit=2000):
    """A mapping from board slug to project slug — which project a board
    belongs to.

    ## Why this is needed

    A dispatched card used to carry only a board field, and once board
    naming became an opaque id, neither a person nor the executing
    process could tell which project a card belonged to just by looking
    at it. A runner was left guessing from its own configured project
    list instead — something invented on the executor's side, not
    derived from the card itself. Whenever board and project didn't
    actually match, that guess silently mislabeled the card, and a
    mislabeled card means editing code in the wrong project's directory.

    Project is genuinely a property of a card — card leads to board
    leads to WorkItem leads to a project ref, an unbroken chain — it
    just had no consumer. This function wires that chain up.

    Returns an empty dict when unreadable, so a caller leaves the
    project field unset rather than filling it with a guess.
    """
    try:
        source = store or _open_store()
        listing = source.list()
    except Exception:  # noqa: BLE001
        return {}
    out = {}
    for manifest in list(listing.get("items") or [])[:max(1, int(limit))]:
        slug = _board_slug(manifest)
        ref = str(manifest.get("project_ref") or "")
        if slug and ref.startswith("project://"):
            out[slug] = ref[len("project://"):]
    return out


def workitem_for_board(board, store=None, limit=2000):
    """Return the one WorkItem whose persisted runtime owns this board."""
    wanted = str(board or "").removeprefix("kanban://")
    if not wanted:
        return None
    try:
        listing = (store or _open_store()).list(limit=max(1, int(limit)))
    except Exception:  # noqa: BLE001 -- callers must fail closed, never guess identity.
        return None
    matches = [manifest for manifest in listing.get("items") or []
               if _board_slug(manifest) == wanted]
    return dict(matches[0]) if len(matches) == 1 else None


def _ref_owner(ref):
    text = str(ref or "")
    for scheme in ("principal://", "agent://"):
        if text.startswith(scheme):
            return text[len(scheme):]
    return ""


# the maximum number of boards scanned per dispatch call. This cap is a
# cost guard, not a correctness guard — each board costs one connect
# plus one task-listing call, and having 50 pieces of work active
# simultaneously in one project would already be extremely unusual.
# Exceeding it keeps the most recently updated boards and reports the
# truncation explicitly — a silent truncation would present as "why
# didn't my card show up," one of the hardest failures to trace back
PICKUP_BOARD_LIMIT = 50


def pickup_boards(project_board, owner=None, store=None, limit=PICKUP_BOARD_LIMIT):
    """Which boards a dispatch call should scan, returning boards, whether
    truncated, and how many were dropped.

    ## What's included

        this project's own active-status project/unit boards, scoped to
        this caller

    ## Three boundaries, each with its own reason

    1. Scoped by project. A scoped work-dispatch command is inherently
       project-scoped; mixing in another project's work would both
       violate that semantics and make a substrate-reachability gate
       (which judges by project) meaningless.
    2. Scoped by owner — but only when an identity is present. On a path
       with no identity (a private local stdio connection, or an
       unattributed token), there's no second user to distinguish from,
       so filtering unconditionally would leave a single-user deployment
       unable to claim a single card — matching the dispatch gate's own
       established criterion exactly. This layer only saves scanning
       work, it isn't a security boundary — the real ownership gate
       still runs afterward on the merged result; the two are defense
       in depth, not substitutes for each other.
    3. An unreadable upstream returns empty and reports that the
       WorkItem couldn't be resolved. Backlog has no project-level
       board; fabricating a single-segment fallback would only make the
       backend's own split function reject it, or silently drop cards.
    """
    base = str(project_board or "").strip()
    try:
        source = store or _open_store()
        listing = source.list()
    except Exception:  # noqa: BLE001 -- an unreadable WorkItem falls
    # back to scanning only project boards, matching the pre-migration
    # behavior
        return [], False, 0

    want_project = "project://%s" % base if base else None
    who = str(owner or "").strip()
    candidates = []
    for manifest in listing.get("items") or []:
        if manifest.get("status") != "active":
            continue
        if want_project and str(manifest.get("project_ref") or "") != want_project:
            continue                                   # boundary one: scoped by project
        if who and _ref_owner(manifest.get("created_by_ref")) != who:
            continue                                   # boundary two:
            # owner-scoped, only when an identity is present
        slug = _board_slug(manifest)
        if not slug or slug == base:
            continue
        candidates.append((str(manifest.get("updated_at") or ""), slug))

    # most recently updated first — what a truncation should leave
    # behind is the work you're actually doing right now, not the oldest
    candidates.sort(key=lambda item: item[0], reverse=True)
    cap = max(1, int(limit))
    kept = [slug for _updated, slug in candidates[:cap]]
    dropped = max(0, len(candidates) - len(kept))
    return kept, dropped > 0, dropped


__all__ = ["board_projects", "pickup_boards", "PICKUP_BOARD_LIMIT"]
