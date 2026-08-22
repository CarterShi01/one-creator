"""Cockpit adapter for the observed-activity panorama.

Named `activity_panorama` rather than `activity` for a structural reason, not a
stylistic one: brain-mcp imports flat, so every module name here competes with
every other name on the path — including the repository's `activity/` package.
A file called `activity.py` shadows that package outright, and the failure looks
like the citizen having vanished. Infra hit exactly this and had to be loaded
under a private alias; the cheaper fix is not to create the collision.

Distinct from `adapters/runners.py`, which feeds the pre-existing `runners`
section in the Runner's own vocabulary. This one answers the wider question —
who is where, doing what, and which directories are working without being OC
projects — and it does so by asking the Activity domain rather than assembling a
second projection here. The join is the domain's; this module only picks the
principal and clips the size.

Nothing here decides freshness. `known: false` already means "we cannot say", and
re-deriving it from timestamps at the panel layer would be a second opinion on
the one question this data exists to answer honestly.
"""
import os

import _repo


def panorama(principal=None, limit=200):
    _repo.ensure_brain_mcp()
    import activity_runtime as A

    owner = str(principal or os.environ.get("OC_MCP_PRINCIPAL") or "founder")
    A.configure()
    # This adapter feeds the Cockpit snapshot, so reaching directly into the
    # legacy ActivityManager here would leave one real production read path
    # outside the cutover even though the MCP facade already uses the new
    # repository and projections.  Keep host-owned principal/runtime facts,
    # but route the domain query through the same bridge as activity_query.
    import oc_app_bridge
    with A.as_principal(owner):
        view = oc_app_bridge.activity_query(view="panorama")
        candidates = oc_app_bridge.activity_query(view="candidates")
    seats = list(view.get("seats") or [])[:limit]
    return {
        "at": view.get("at"),
        "seats": seats,
        "projects": list(view.get("projects") or [])[:limit],
        "candidates": list(candidates.get("candidates") or [])[:limit],
        "unknown_seats": int(view.get("unknown_seats") or 0),
    }
