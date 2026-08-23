"""Goal's `context` child Role — built from the shared factory."""

from __future__ import annotations

from oc_app.context import ContextSpec, make_context_role

from ..use_cases import compile_goal_context
from .tools.commands import UpdateGoalContext


GOAL_CONTEXT_SPEC = ContextSpec(
    domain="goal",
    fetch=lambda channels, key: channels.goal_repository.goal(key),
    compile_fn=compile_goal_context,
    write_tool=UpdateGoalContext,
)

GoalContextRole = make_context_role(GOAL_CONTEXT_SPEC)

__all__ = ["GOAL_CONTEXT_SPEC", "GoalContextRole"]
