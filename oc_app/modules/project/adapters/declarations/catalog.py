#!/usr/bin/env python3
"""Read and normalize the project declaration layer.

The source is `project/core/<slug>.yaml`: one file per project, hand-written,
slow-changing, reviewable. This module does two things — read it in, and fill
defaults per the schema's semantics.

It never touches runtime state:
  · local_workdir / substrate / git_remote / remote_host are each hand's
    materialization output, not project attributes — the same project is a
    different path in a container than on Windows
  · resources / tasks / usage are runtime state owned by their OC App domains

The direction is always declaration → hand, one way. No hand-side target may write
back here.
"""
import os
import sys

import yaml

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


def team_role_names():
    """Every Role name available for mandatory Project Type resolution."""
    profiles = _team_labels()
    if profiles is None:
        return None
    return {profile.name for profile in profiles}


def project_view(rec):
    """One declaration → its normalized view with defaults filled. Constructive: only
    declaration-layer fields are emitted, so runtime state cannot leak in."""
    r = rec or {}
    slug = r.get("slug")
    status = r.get("status") or "active"
    out = {
        "slug": slug,
        "title": r.get("title"),
        "parent": r.get("parent"),
        "types": sorted(set(str(value) for value in (r.get("types") or []))),
        "tags": sorted(set(str(tag) for tag in (r.get("tags") or []))),
        "description": (r.get("description") or "").strip(),
        "exposure": r.get("exposure") or "private",   # defaults to private: a missing setting must not leak
        "status": status,
    }
    return out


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
