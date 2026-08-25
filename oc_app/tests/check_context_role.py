"""Fine-grained Goal context capability: structure and bounded read tool."""

import asyncio
from types import SimpleNamespace

from oc_app.capabilities.goal.context_role import GoalContextRole
from oc_app.modules.goal.domain import Goal, default_goal_context
from oc_app.modules.goal.application import compile_goal_context
from oc_app.modules.goal.application import GoalApplication


def _goal() -> Goal:
    return Goal(slug="ship-release", area="product", title="Ship release",
                why="A real release lets outside users validate the product.", horizon="2026-Q4",
                success=["Outside users install the release without live help."], status="active",
                context=default_goal_context(), owner_ref="principal://founder", revision=1,
                created_at="2026-08-22T00:00:00Z", updated_at="2026-08-22T00:00:00Z")


def main() -> int:
    goal = _goal()

    # Application owns the bounded projection; the capability is only its door.
    direct = compile_goal_context(goal, budget=12)

    # The factory builds a `context` child Role holding a read tool and a write tool.
    role = GoalContextRole()
    assert role.name == "context" and type(role).__name__ == "GoalContextRole"
    tools = {tool.name: tool for tool in role.tools}
    assert set(tools) == {"goal-context", "update-goal-context"}
    assert tools["goal-context"].read_only is True
    assert tools["update-goal-context"].read_only is False

    # The read tool resolves its host through channels and compiles the bounded pack.
    read = tools["goal-context"]
    read.channels = SimpleNamespace(
        goal_api=GoalApplication(SimpleNamespace(goal=lambda key: goal))
    )
    pack = asyncio.run(read.invoke(key="ship-release", budget=12))
    assert pack == direct

    print("oc_app Goal context capability: shape and bounded application read pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
