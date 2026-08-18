"""Compile authenticated Action targets before a Gateway run is created."""

import re

import context_compiler
import object_scope
import storage_port
from goal.context import GoalContext
from goal.model import Goal
from project.context import ProjectContext
from project.model import Project
from project.workitem.context import WorkItemContext
from project.workitem.model import WORKITEM_REF, WorkItem

_SLUG = r"[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?"
_PROJECT = re.compile(r"^project://(%s)$" % _SLUG)
_GOAL = re.compile(r"^goal://(%s)$" % _SLUG)
_WORKITEM = re.compile(WORKITEM_REF)


def compile_target(target_ref, *, receiver="assistant", budget=12):
    """Resolve one Context-enabled target under the request principal and compile it."""
    target = str(target_ref or "").strip()
    principal = storage_port.principal()

    project_match = _PROJECT.fullmatch(target)
    if project_match:
        slug = project_match.group(1)
        object_scope.require_project(principal, slug)
        subject = Project.get(slug)
        protocol = ProjectContext()
    else:
        goal_match = _GOAL.fullmatch(target)
        if goal_match:
            slug = goal_match.group(1)
            object_scope.require_goal(principal, slug)
            subject = Goal.get(slug)
            protocol = GoalContext()
        elif _WORKITEM.fullmatch(target):
            project = target[len("workitem://"):].split("/", 1)[0]
            object_scope.require_project(principal, project)
            subject = WorkItem.get(target)
            protocol = WorkItemContext()
        else:
            raise KeyError("action target not found")

    return context_compiler.compile_session(
        protocol, subject, principal=principal, visibility="scoped",
        receiver=receiver, budget=budget,
        subject_projection={"ref": target, "kind": subject.scheme()})
