"""Compile authenticated Action targets before a Gateway run is created."""

import os
import re

import object_scope
import storage_port

_SLUG = r"[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?"
_PROJECT = re.compile(r"^project://(%s)$" % _SLUG)
_GOAL = re.compile(r"^goal://(%s)$" % _SLUG)
_WORKITEM = re.compile(r"^workitem://%s/wi_[a-z0-9](?:[a-z0-9._-]{0,126}[a-z0-9])?$" % _SLUG)


def _object_db_path():
    """Honor the isolated legacy Object DB seam without creating new truth.

    Production obtains the path from Storage's declared catalog.  Tests which
    wire the old ObjectRows port explicitly provide ``OC_OBJECT_DB_PATH``;
    passing it through preserves the one database during the cutover.
    """
    return os.environ.get("OC_OBJECT_DB_PATH") or None


def compile_target(target_ref, *, receiver="assistant", budget=12):
    """Resolve one Context-enabled target under the request principal and compile it."""
    target = str(target_ref or "").strip()
    principal = storage_port.principal()

    project_match = _PROJECT.fullmatch(target)
    if project_match:
        slug = project_match.group(1)
        object_scope.require_project(principal, slug)
        from oc_app.domains.project.infrastructure import ObjectDbProjectRepository
        from oc_app.domains.project.use_cases import compile_project_context
        subject = ObjectDbProjectRepository(_object_db_path()).project(slug)
        context = compile_project_context(subject, receiver=receiver, budget=budget)
        kind = "project"
    else:
        goal_match = _GOAL.fullmatch(target)
        if goal_match:
            slug = goal_match.group(1)
            object_scope.require_goal(principal, slug)
            from oc_app.domains.goal.infrastructure import ObjectDbGoalRepository
            from oc_app.domains.goal.use_cases import compile_goal_context
            subject = ObjectDbGoalRepository(_object_db_path()).goal(slug)
            context = compile_goal_context(subject, receiver=receiver, budget=budget)
            kind = "goal"
        elif _WORKITEM.fullmatch(target):
            project = target[len("workitem://"):].split("/", 1)[0]
            object_scope.require_project(principal, project)
            from oc_app.domains.workitem.infrastructure import ObjectDbWorkItemRepository
            from oc_app.domains.workitem.use_cases import compile_workitem_context
            subject = ObjectDbWorkItemRepository(_object_db_path()).item(target)
            context = compile_workitem_context(subject, receiver=receiver, budget=budget)
            kind = "workitem"
        else:
            raise KeyError("action target not found")

    from oc_app.models.context_pack import session_envelope
    return session_envelope(subject={"ref": target, "kind": kind}, context=context)
