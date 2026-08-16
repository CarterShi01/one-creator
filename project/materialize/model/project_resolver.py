#!/usr/bin/env python3
"""Read and normalize the project declaration layer.

The source is `project/core/<slug>.yaml`: one file per project, hand-written,
slow-changing, reviewable. This module does two things — read it in, and fill
defaults per the schema's semantics.

It never touches runtime state:
  · local_workdir / substrate / git_remote / remote_host are each hand's
    materialization output, not project attributes — the same project is a
    different path in a container than on Windows
  · memory / squad / cards / usage are horizontally synced runtime state and
    belong to brain-mcp

The direction is always declaration → hand, one way. No hand-side target may write
back here.
"""
import os

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = HERE                                    # walk up to project/, depth-independent
while os.path.basename(PROJECT) != "project" and PROJECT != os.path.dirname(PROJECT):
    PROJECT = os.path.dirname(PROJECT)
REPO = os.path.dirname(PROJECT)
CORE = os.path.join(PROJECT, "core")

# Same source as the SLUG_RE in docs/briefs/team-memory-bus-sync-draft-design.md §4.
SLUG_RE = r"^[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$"


def core_dir():
    return CORE


def load_labels():
    """Project's own closed-set domains. division is deliberately empty; see labels.yaml's defer_to."""
    p = os.path.join(CORE, "labels.yaml")
    return (yaml.safe_load(open(p, encoding="utf-8")) or {}).get("dimensions", {}) or {}


def team_divisions():
    """There is only one org tree: the division domain is read from team's labels, never
    copied here."""
    p = os.path.join(REPO, "team", "core", "labels.yaml")
    if not os.path.isfile(p):
        return None                                   # team/ absent (bare checkout): the caller skips
    dims = (yaml.safe_load(open(p, encoding="utf-8")) or {}).get("dimensions", {}) or {}
    return set((dims.get("division", {}) or {}).get("values", []) or [])


def team_project_axis():
    """The hand-copied project roster inside team's labels (the project-axis domain).

    It is maintained separately and is therefore a second truth, which
    validate_projects reconciles against this layer.
    """
    p = os.path.join(REPO, "team", "core", "labels.yaml")
    if not os.path.isfile(p):
        return None
    dims = (yaml.safe_load(open(p, encoding="utf-8")) or {}).get("dimensions", {}) or {}
    vals = (dims.get("project", {}) or {}).get("values", []) or []
    return set(v for v in vals if v != "*")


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


# ── The goal declaration layer; this is its only read point on the project side ──
# The goal loader lives here rather than having its own stack because two
#   downstream consumers need it, and goal builds no materialize architecture of
#   its own (it materializes to no hand). One shared read point is one less place
#   to drift than two copies of the same YAML parsing.

GOAL_CORE = os.path.join(REPO, "goal", "core")


def load_goals():
    """Every goal declaration, in file order.

    Returns None (not []) when goal/ is absent, so callers skip invariants 9-12
    rather than concluding there are zero goals. The two differ: the goal layer not
    existing yet is allowed and CI stays green; declaring zero goals is an error.

    `why` and `success` are stripped, as description is elsewhere: YAML's `>`
    folded scalar leaves a trailing newline that would otherwise reach the derived
    view and the snapshot.
    """
    p = os.path.join(GOAL_CORE, "goals.yaml")
    if not os.path.isfile(p):
        return None
    doc = yaml.safe_load(open(p, encoding="utf-8")) or {}
    out = []
    for g in doc.get("goals", []) or []:
        g = dict(g or {})
        if "why" in g:
            g["why"] = (g.get("why") or "").strip()
        if "success" in g:
            g["success"] = [str(s).strip() for s in (g.get("success") or [])]
        out.append(g)
    return out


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
    """Every area declaration, in file order.

    Returns None (not []) when areas.yaml is absent, the same distinction
    load_goals makes: the layer not existing yet is allowed, declaring zero areas
    is an error.

    `why` and `standard` are stripped, as in load_goals.
    """
    p = os.path.join(GOAL_CORE, "areas.yaml")
    if not os.path.isfile(p):
        return None
    doc = yaml.safe_load(open(p, encoding="utf-8")) or {}
    out = []
    for a in doc.get("areas", []) or []:
        a = dict(a or {})
        for k in ("why", "standard"):
            if k in a:
                a[k] = (a.get(k) or "").strip()
        if "objects" in a:
            a["objects"] = [str(o).strip() for o in (a.get("objects") or [])]
        out.append(a)
    return out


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
