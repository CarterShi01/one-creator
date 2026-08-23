"""Shared context child Role factory: structure, engine, and read tool."""

import asyncio
from types import SimpleNamespace

from oc_app.context import ContextEnvironment, compile_context
from oc_app.domains.goal.controllers.context_role import GoalContextRole
from oc_app.domains.goal.models.entities import Goal, default_goal_context
from oc_app.domains.goal.use_cases import compile_goal_context


def _goal() -> Goal:
    return Goal(slug="ship-release", area="product", title="Ship release",
                why="A real release lets outside users validate the product.", horizon="2026-Q4",
                success=["Outside users install the release without live help."], status="active",
                context=default_goal_context(), owner_ref="principal://founder", revision=1,
                created_at="2026-08-22T00:00:00Z", updated_at="2026-08-22T00:00:00Z")


def main() -> int:
    goal = _goal()

    # The engine compiles the same pack the domain projection does.
    direct = compile_goal_context(goal, budget=12)
    engined = compile_context(goal, compile_goal_context, ContextEnvironment(budget=12))
    assert engined == direct

    # The factory builds a `context` child Role holding a read tool and a write tool.
    role = GoalContextRole()
    assert role.name == "context" and type(role).__name__ == "GoalContextRole"
    tools = {tool.name: tool for tool in role.tools}
    assert set(tools) == {"goal-context", "update-goal-context"}
    assert tools["goal-context"].read_only is True
    assert tools["update-goal-context"].read_only is False

    # The read tool resolves its host through channels and compiles the bounded pack.
    read = tools["goal-context"]
    read.channels = SimpleNamespace(goal_repository=SimpleNamespace(goal=lambda key: goal))
    pack = asyncio.run(read.invoke(key="ship-release", budget=12))
    assert pack == direct

    print("oc_app context child Role: factory shape, shared engine, and bounded read tool pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
