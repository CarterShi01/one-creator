"""Every action of the five first-level resources, for clients that show buttons."""
from __future__ import annotations

from .actions import KINDS, TARGETS, Action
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

    def list_actions(self, module: str = "", target: str | None = None, kind: str = "agent") -> dict:
        """Actions a client may show, in declaration order.

        ``target`` narrows to one place: ``""`` the module's collection, or one
        object kind; omitted means every place. ``kind`` defaults to ``agent``
        so a client that predates direct actions never gets a button it would
        copy an empty sentence from; a ribbon asks for ``all``.
        """
        wanted = str(module or "").strip()
        place = None if target is None else str(target).strip()
        if place is not None and place not in TARGETS:
            raise ValueError(f"target must be one of {TARGETS}")
        if kind not in (*KINDS, "all"):
            raise ValueError("kind must be agent, direct or all")
        rows = [action.public() for action in ACTIONS
                if action.available
                and (not wanted or action.module == wanted)
                and (place is None or action.target == place)
                and (kind == "all" or action.kind == kind)]
        return {"actions": rows, "count": len(rows)}


__all__ = ["ACTIONS", "ActionCatalog"]
