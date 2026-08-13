"""brain-mcp - domains/work/workitem_dispatch: resolving a card's owner.

## What this module solves

The dispatch loop needs to dispatch cards by owner, but a Backlog card
carries no owner field of its own. A card's execution truth lives in
the work storage unit; ownership comes from the WorkItem in the
runtime-db principal instead. So a chain is needed to trace back from
"a card" to "whose work this is."

## Resolution chain, falling back level by level, each with its own justification

    1. the card's board -> that board is a WorkItem's own execution
       board -> read that WorkItem's creator reference -> owner   (the main path)
    2. the board is a project board (legacy cards, or a temporary card
       not tied to any work item) -> the project has exactly one member
       -> attributed to them                                       (only when unambiguous)
    3. neither resolves -> unowned (returns None)

## Why case 3 is "unowned" rather than "attributed to the founder"

Attributing to the wrong person never raises an error — it just quietly
lets A do B's work; failing to dispatch at all gets noticed and
reported. So when ownership can't be resolved, nothing is dispatched,
and the response carries an explicit unattributed hint — made visible,
rather than quietly landing on someone.

This is the same criterion as the lease mechanism's own fail-closed
reversal described elsewhere.

## Caching

The board-to-owner mapping gets queried many times within one dispatch
call, once per card. This memoizes within a single call only, never
across requests — a cross-request cache would need to handle
invalidation, and ownership does change (backfilled, project membership
changes) — stale ownership is far more dangerous than being a little
slower.

"""
import os
import re
import sys

from ports import PortSet

_HERE = os.path.dirname(os.path.abspath(__file__))
_BRAIN = _HERE
while _BRAIN != os.path.dirname(_BRAIN) and not os.path.isfile(os.path.join(_BRAIN, "_paths.py")):
    _BRAIN = os.path.dirname(_BRAIN)
if _BRAIN not in sys.path:
    sys.path.insert(0, _BRAIN)
import _paths  # noqa: F401,E402

# a live board's shape: project/wi_<id>-<slug>, one board per work item,
# a two-segment form on the new backend. A bare single-segment slug is a
# project scope, never a card board.
#
# a real correctness gap found during a closeout review: this pattern
# used to match only a single segment, matching the old backend's own
# board-naming shape. A board on the new backend is always the two-
# segment form, so the single-segment pattern never matches anything at
# all — the two functions below that depend on it always evaluate false,
# so every work-item execution board falls through into the project-
# board branch instead, and that branch defaults to visible whenever no
# members are declared. One-board-per-work-item was supposed to fail
# closed (invisible when ownership can't be resolved), but silently
# degraded into visible to everyone instead. This wasn't introduced by
# this change — it's a visibility regression that existed since the
# default backend was switched, only found now during this closeout
# review. A fresh cutover keeps no legacy mixed-shape boards; a board
# must satisfy either the project-slug shape or the work-item-unit shape
# exactly
_WI_BOARD = re.compile(
    r"^[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?/"
    r"wi_[a-z0-9][a-z0-9._-]*-[a-z0-9][a-z0-9-]*$", re.I)
_PORTS = PortSet(project_members=lambda slug: [])


def register_project_members(fn):
    _PORTS.configure(project_members=fn)


def register_role_hand(fn):
    _PORTS.configure(role_hand=fn)


def _ref_owner(ref):
    text = str(ref or "")
    for scheme in ("principal://", "agent://"):
        if text.startswith(scheme):
            return text[len(scheme):]
    return ""


class OwnerResolver:
    """An ownership resolver scoped to one dispatch call, with its own
memoization."""

    def __init__(self, store=None, members_of=None):
        self._store = store
        self._members_of_raw = members_of or _project_members
        self._cache = {}
        # memoizes the member list within a single call, the same
        # criterion used for the board-to-owner cache above: queried many
        # times within one call, while a cross-request cache would need
        # invalidation handling, and stale ownership is far more
        # dangerous than being a little slower.
        #
        # this isn't an optional optimization, it's functional: a board-
        # listing function queries visibility once per board, and the
        # project-board path re-reads and re-parses every project
        # declaration on each call. Measured against 51 boards, a board-
        # listing view went from millisecond-scale to roughly 13 seconds
        # — past a preflight health-check's own 12-second timeout,
        # presenting as an unreachable endpoint and skipping every e2e
        # scenario depending on it wholesale. Caught only by a full e2e
        # run, invisible to unit tests, where the member-lookup stub is a
        # pure function and never slow
        self._members_cache = {}
        self._owner_index = None

    def _members_of(self, slug):
        key = str(slug or "")
        if key not in self._members_cache:
            self._members_cache[key] = self._members_of_raw(key) or []
        return self._members_cache[key]

    def _workitem_store(self):
        if self._store is None:
            from workitem_object_store import WorkItemObjectStore
            self._store = WorkItemObjectStore()
        return self._store

    def _board_owner_index(self):
        """An index from board ref to owner, listing every WorkItem exactly once
        per call.

        This used to do a full store listing on every single board
        query — invisible with one board, but a board-listing view
        queries ownership once per board: measured against 51 boards,
        that's 51 full listings, roughly 13 seconds for a single call —
        past a preflight health check's own 12-second timeout, presenting
        as an unreachable endpoint and skipping every e2e scenario
        depending on it wholesale.

        This is a regression only a full e2e run could ever catch: a
        unit test's store stub returns two records, so listing it 51
        times is still millisecond-scale — a complexity problem that
        never shows up on a small fixture.
        """
        if self._owner_index is None:
            index = {}
            try:
                listing = self._workitem_store().list()
                for manifest in listing.get("items") or []:
                    ref = str(((manifest.get("runtime") or {}).get("board_ref")) or "")
                    if ref:
                        index[ref] = _ref_owner(manifest.get("created_by_ref"))
            except Exception:  # noqa: BLE001  unreadable means unresolvable, not a crash
                index = {}
            self._owner_index = index
        return self._owner_index

    def _owner_via_workitem(self, board):
        """Maps a live board to its WorkItem's owner. Returns an empty string
when not found."""
        return self._board_owner_index().get("kanban://%s" % board, "")

    def owner_of_board(self, board):
        """Maps a board to an owner id; returns an empty string when unresolvable."""
        key = str(board or "")
        if key in self._cache:
            return self._cache[key]

        owner = ""
        if _WI_BOARD.match(key):
            owner = self._owner_via_workitem(key)
        else:
            # case two: a project board — attributed only when the
            # project has exactly one member. Deliberately never guesses
            # with two or more members: guessing wrong crosses wires
            # between people; not guessing only costs "nobody's claimed
            # this card, go take a look"
            members = self._members_of(key)
            if len(members) == 1:
                owner = members[0]
        self._cache[key] = owner
        return owner

    def visible(self, board, viewer):
        """Whether a viewer can see whatever is on this board.

        A different question from resolving an owner. An earlier
        decision explicitly separated the two: owner (exclusive) decides
        who can edit, cancel, or claim; visibility (shareable) decides
        who can see. So the read path uses this function; the write path
        uses owner resolution instead.

        Three tiers:

            1. a live wi_* board — a runtime resource, one board per
               work item. Visible only when ownership resolves and
               matches the viewer; unresolvable means invisible
               (fail-closed, the same direction as dispatching nothing
               on an unresolvable case).
            2. a project board — a declaration-time container.
               If members is declared, visible only when the viewer is
               among them (explicit shared visibility). If members is
               not declared, visible.
            3. an anonymous viewer (empty) is never visible, in either case.

        ### Case two's "visible when undeclared" is deliberate, not an oversight

        The underlying principle is that declaration-time defaults to
        unpartitioned, while runtime belongs to a person. An unset
        members field means this project was never partitioned at all —
        not "partitioned with an empty member set." Reading an unset
        field as an empty set would make every legacy project board
        disappear for everyone (measured today: zero out of five
        declared projects had members set) — mistaking a gap in the
        declaration layer for a rejection.

        Anyone wanting project-board isolation writes members into that
        project's declaration — one declaration, effective immediately.
        That reversibility, "declaring is what partitions it," is
        exactly why defaulting to visible is safe here.
        """
        who = str(viewer or "").strip()
        if not who:
            return False
        key = str(board or "")
        if not key:
            return False
        if _WI_BOARD.match(key):
            return self.owner_of_board(key) == who
        members = self._members_of(key) or []
        return (not members) or (who in members)

    def split(self, cards, viewer):
        """Splits cards into mine and unattributed. Someone else's card goes
into neither list — not appearing is how it's excluded."""
        mine, orphan = [], []
        for card in cards or []:
            board = (card or {}).get("board") or (card or {}).get("project") or ""
            owner = self.owner_of_board(board) if board else ""
            if not owner:
                orphan.append(card)
            elif owner == viewer:
                mine.append(card)
            # else: belongs to someone else — silently dropped, joins
            # neither list
        return mine, orphan


def _project_members(slug):
    """A project's declared members. Returns an empty list when the
    declaration layer is unreadable — unresolvable, never guessed.

    Reads through the registry's own members lookup rather than its
    general read function, since that function returns None whenever a
    project isn't materialized on this hand, while membership is a
    declaration-layer fact independent of materialization. Using the
    general read function would make a machine that hasn't materialized
    a project judge it as having zero members, misattributing its cards
    as unowned.
    """
    try:
        return (_PORTS.get("project_members") or (lambda _slug: []))(str(slug or "")) or []
    except Exception:  # noqa: BLE001
        return []


def _role_hand(role):
    role_hand = _PORTS.get("role_hand")
    if role_hand is not None:
        return role_hand(role)
    module = sys.modules.get("team_tools")
    if module is not None and hasattr(module, "role_hand"):
        return module.role_hand(role)
    return None


def resolve(cards, viewer, store=None, members_of=None):
    """A convenience entry point: builds a resolver and splits in one call."""
    return OwnerResolver(store=store, members_of=members_of).split(cards, viewer)


def filter_by_executor(cards, executor):
    """Filters cards by their assignee's executor.

    Used by a runner to avoid grabbing cards belonging to a different
    execution substrate (another coding agent, or a human). A plain
    dispatch call passes no executor, preserving existing dispatch
    behavior unchanged.
    """
    value = str(executor or "").strip()
    if not value:
        return list(cards or []), 0
    kept = []
    dropped = 0
    for card in cards or []:
        role = str((card or {}).get("assignee") or "").strip()
        if role and _role_hand(role) == value:
            kept.append(card)
        else:
            dropped += 1
    return kept, dropped


def can_see(board, viewer, store=None, members_of=None):
    """A convenience entry point: whether a viewer can see this board — the
read side; see the resolver's own visibility check."""
    return OwnerResolver(store=store, members_of=members_of).visible(board, viewer)
