"""The roster: every declared business identity, as a tuple of classes.

There is no `Roster` object. In Contexture the roster *is* the `Team` role's
children, and `contexture_open("team")` returns it — a second object holding a
list would be a copy of something the tree already is.

`ROSTER` holds **classes, never instances**: importing this module constructs
nothing, and a node comes into existence only when `Team` calls one of them.
"""
from __future__ import annotations

from functools import cache

from .architect import Architect

#: Every declared profile. One class per identity.
ROSTER: tuple[type, ...] = (Architect,)


@cache
def placements() -> dict[str, tuple[str, tuple[str, ...]]]:
    """profile name -> (primary hand, ordered fallback hands).

    Read by work placement and by the plan-time assignee check, which need the
    roster without needing the disclosure tree. Building all of it costs a few
    milliseconds and is cached for the process.
    """
    return {
        profile.name: (profile.hand.name,
                       tuple(hand.name for hand in profile.fallback_hands))
        for profile in (factory() for factory in ROSTER)
    }


__all__ = ["ROSTER", "placements"]
