"""Every action of the five first-level resources, for clients that show buttons."""
from __future__ import annotations

from .actions import Action
from .agent.actions import ACTIONS as AGENT_ACTIONS
from .automation.actions import ACTIONS as AUTOMATION_ACTIONS
from .project.actions import ACTIONS as PROJECT_ACTIONS
from .team.actions import ACTIONS as TEAM_ACTIONS
from .work.actions import ACTIONS as WORK_ACTIONS

ACTIONS: tuple[Action, ...] = (
    *AGENT_ACTIONS, *PROJECT_ACTIONS, *TEAM_ACTIONS, *WORK_ACTIONS, *AUTOMATION_ACTIONS,
)


class ActionCatalog:
    """Read-only list of actions; it holds no state and performs nothing."""

    def list_actions(self, module: str = "") -> dict:
        wanted = str(module or "").strip()
        rows = [action.public() for action in ACTIONS if not wanted or action.module == wanted]
        return {"actions": rows, "count": len(rows)}


__all__ = ["ACTIONS", "ActionCatalog"]
