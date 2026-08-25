#!/usr/bin/env python3
"""Read and normalize the project declaration layer.

The source is `project/core/<slug>.yaml`: one file per project, hand-written,
slow-changing, reviewable. This module does two things — read it in, and fill
defaults per the schema's semantics.

It never touches runtime state:
  · local_workdir / substrate / git_remote / remote_host are each hand's
    materialization output, not project attributes — the same project is a
    different path in a container than on Windows
  · memory / squad / cards / usage are runtime state owned by their OC App domains

The direction is always declaration → hand, one way. No hand-side target may write
back here.
"""
import os
import sys

import yaml

from oc_app.modules.goal.api import GoalDeclarationView
from oc_app.modules.team.api import TeamDeclarationView

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", "..", "..", ".."))
CORE = os.path.join(HERE, "data")
# Same source as the SLUG_RE in docs/design/team-memory-bus-sync.md §4.
SLUG_RE = r"^[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$"


def core_dir():
    return CORE


def load_labels():
    """Project's own closed-set domains. division is deliberately empty; see labels.yaml's defer_to."""
    p = os.path.join(CORE, "labels.yaml")
    return (yaml.safe_load(open(p, encoding="utf-8")) or {}).get("dimensions", {}) or {}


_team_view: TeamDeclarationView | None = None


def configure_team_view(view: TeamDeclarationView) -> None:
    """Inject Team's public typed declaration view at the composition edge."""
    global _team_view
    _team_view = view


def _team_labels():
    """Team's own labels, read through Team's public contract.

    There is only one org tree and Team owns it. It used to be a hand-kept
    closed set in `labels.yaml`, which could disagree with the profiles it was
    supposed to describe; deriving it from them removes that possibility.
    Returns None when Team is not importable, and the caller skips.
    """
    return _team_view.profile_descriptors() if _team_view is not None else None


def team_divisions():
    """The division domain: every division some profile declares."""
    profiles = _team_labels()
    if profiles is None:
        return None
    return {profile.division for profile in profiles if profile.division}


def team_project_axis():
    """The project-axis domain: every concrete project some profile is scoped to.

    `*` means "any project" and is not a member of the domain.
    """
    profiles = _team_labels()
    if profiles is None:
        return None
    return {profile.project for profile in profiles if profile.project != "*"}


def project_view(rec):
    """One declaration → its normalized view with defaults filled. Constructive: only
    declaration-layer fields are emitted, so runtime state cannot leak in."""
    r = rec or {}
    slug = r.get("slug")
    status = r.get("status") or "active"
    out = {
        "slug": slug,
        "title": r.get("title"),
        "category": r.get("category"),
        "area": r.get("area"),                        # owning area; a None here is reported by invariant 9
        "description": (r.get("description") or "").strip(),
        "exposure": r.get("exposure") or "private",   # defaults to private: a missing setting must not leak
        "goals": list(r.get("goals") or []),          # goals served; many-to-many and optional
        # Who takes part in this project; [] means only the owner sees it.
        # Membership is not ownership: being in members means you can see others'
        #   work under this project and create your own under it. Others' work is
        #   read-only to you, and no action is dispatched.
        "members": [str(m) for m in (r.get("members") or []) if str(m or "").strip()],
        "status": status,
    }
    # An archived declaration is a resolvable tombstone, not a live Board
    # target. Active/paused projects keep the historical slug default.
    if status != "archived":
        out["board"] = r.get("board") or slug
    if r.get("division"):
        out["division"] = r["division"]
    return out


def members_of(slug, core=None):
    """One project's member list; `[]` when the project or its members are absent.

    The only read point for "who can see this project". Deliberately lists people
    from the project side rather than projects from the person side: a project is
    the reviewed object, lives in the repo and carries an exposure field, so who has
    access is a property of the project.
    """
    for project in load_projects(core):
        if project.get("slug") == str(slug or ""):
            return list(project.get("members") or [])
    return []


def projects_for_member(user, core=None):
    """The project slugs a user can see: the reverse index of members, computed at read
    time.

    No second truth is stored; it derives entirely from members.
    """
    who = str(user or "")
    if not who:
        return []
    return sorted(p["slug"] for p in load_projects(core)
                  if who in (p.get("members") or []) and p.get("slug"))


def load_raw(core=None):
    """Read every declaration file → [(filename stem, dict)], sorted by stem. No
    normalization, no validation; those belong to validate."""
    d = core or CORE
    rows = []
    if not os.path.isdir(d):
        return rows
    for fn in sorted(os.listdir(d)):
        if not fn.endswith(".yaml") or fn == "labels.yaml":
            continue
        p = os.path.join(d, fn)
        rows.append((fn[:-5], yaml.safe_load(open(p, encoding="utf-8")) or {}))
    return rows


def load_projects(core=None):
    """Every project's normalized view, sorted by slug. The only read point for all
    downstream consumers."""
    return [project_view(rec) for _stem, rec in load_raw(core)]


def slugs(core=None):
    return set(p["slug"] for p in load_projects(core) if p.get("slug"))


def active_slugs(core=None):
    """Projects eligible for live selection/routing; archived tombstones stay out."""
    return set(p["slug"] for p in load_projects(core)
               if p.get("slug") and p.get("status") != "archived")


def public_slugs(core=None):
    """Projects with exposure=public. The public side's project list is an export of
    this set, not a separate declaration."""
    return set(p["slug"] for p in load_projects(core) if p.get("exposure") == "public")


if REPO not in sys.path:
    sys.path.insert(0, REPO)
_goal_view: GoalDeclarationView | None = None


def configure_goal_view(view: GoalDeclarationView) -> None:
    global _goal_view
    _goal_view = view


def load_goals():
    """Goal-owned normalized declarations used by cross-domain validation."""
    return _goal_view.load_goals() if _goal_view is not None else None


def goal_sets():
    """(all slugs, active slugs, stopped slugs, 0).

    With the goal layer unreachable, (None, None, None, None) and callers skip.

    The fourth element is always 0: budget lives on areas, not goals. The 4-tuple
    is kept so existing call sites' unpacking does not change; for quotas use
    `area_sets()`.

    Stopped means `status ∈ {done, dropped}`: a running project under one means
    declaration and reality have come apart.
    """
    gs = load_goals()
    if gs is None:
        return None, None, None, None
    alls = set(g.get("slug") for g in gs if g.get("slug"))
    act = set(g["slug"] for g in gs if g.get("slug") and g.get("status") == "active")
    stopped = set(g["slug"] for g in gs
                  if g.get("slug") and g.get("status") in ("done", "dropped"))
    return alls, act, stopped, 0


def load_areas():
    """Area-owned normalized declarations used by cross-domain validation."""
    return _goal_view.load_areas() if _goal_view is not None else None


def area_sets():
    """(all slugs, active slugs, archived slugs, sum of active budgets).

    With the area layer unreachable, (None, None, None, None) and callers skip.

    The quota lives here: a goal has an end, and a quota on something with an end
    is meaningless.
    """
    ars = load_areas()
    if ars is None:
        return None, None, None, None
    alls = set(a.get("slug") for a in ars if a.get("slug"))
    act = set(a["slug"] for a in ars if a.get("slug") and a.get("status") == "active")
    arch = set(a["slug"] for a in ars if a.get("slug") and a.get("status") == "archived")
    bsum = sum(int(a.get("budget") or 0) for a in ars if a.get("status") == "active")
    return alls, act, arch, bsum
