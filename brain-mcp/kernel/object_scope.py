"""Apply owner, membership, and visibility guards inside the center database.

Callers supply an authenticated principal from the request boundary. Object APIs
never accept an owner chosen by an MCP argument.
"""

from __future__ import annotations

import contextlib

import object_store


def principal_ref(value):
    """Normalize an authenticated principal into its stable identity."""
    text = str(value or "").strip().lower()
    if not text:
        raise ValueError("authenticated principal is required")
    return text if text.startswith("principal://") else "principal://%s" % text


def visible_projects(principal, *, path=None):
    """Return projects visible through ownership, membership, or public exposure."""
    actor = principal_ref(principal)
    with contextlib.closing(object_store.connect(path)) as connection:
        rows = connection.execute(
            """SELECT DISTINCT p.slug
                 FROM project p
            LEFT JOIN project_member m ON m.project=p.slug AND m.principal_ref=?
                WHERE p.owner_ref=? OR m.principal_ref IS NOT NULL OR p.exposure='public'
             ORDER BY p.slug""", (actor, actor)).fetchall()
    return [row[0] for row in rows]


def require_project(principal, project, *, write=False, path=None):
    """Fail closed when a project is absent or outside the authenticated scope."""
    actor = principal_ref(principal)
    with contextlib.closing(object_store.connect(path)) as connection:
        row = connection.execute(
            """SELECT p.owner_ref, p.exposure,
                      EXISTS(SELECT 1 FROM project_member m
                              WHERE m.project=p.slug AND m.principal_ref=?) AS member
                 FROM project p WHERE p.slug=?""", (actor, project)).fetchone()
    if row is None:
        raise KeyError("project not found")
    allowed = row["owner_ref"] == actor if write else (
        row["owner_ref"] == actor or bool(row["member"]) or row["exposure"] == "public")
    if not allowed:
        raise KeyError("project not found")
    return project


def require_goal(principal, goal, *, path=None):
    """Goals are private structured objects and remain owner-scoped."""
    actor = principal_ref(principal)
    with contextlib.closing(object_store.connect(path)) as connection:
        row = connection.execute("SELECT owner_ref FROM goal WHERE slug=?", (goal,)).fetchone()
    if row is None or row["owner_ref"] != actor:
        raise KeyError("goal not found")
    return goal


def require_workitem(principal, workitem_ref, *, write=False, path=None):
    """Resolve WorkItem access through its owning Project scope."""
    with contextlib.closing(object_store.connect(path)) as connection:
        row = connection.execute("SELECT project FROM workitem WHERE ref=?",
                                 (workitem_ref,)).fetchone()
    if row is None:
        raise KeyError("workitem not found")
    require_project(principal, row["project"], write=write, path=path)
    return workitem_ref
