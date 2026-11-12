"""The `agent` root: one place to ask about the Agents connected to this OC.

It composes; it owns no data. Registration and reachability stay with Work,
schedules and external connections stay with Resident, identity stays with
Account. This Role only names where each fact lives and offers the actions a
person asks for.
"""
from __future__ import annotations

from contexture import Role

from .actions import action_skills


class AgentRole(Role):
    def __init__(self) -> None:
        super().__init__(
            name="agent",
            description="See which Agents are connected to OC, what each can do and what each runs; not Tasks.",
            instructions=(
                "An Agent is a person's own assistant connected to OC over MCP. OC records what "
                "Agents report and never starts, schedules or controls them. Reachability and the "
                "Tasks an Agent holds are read with work/dispatch-status; an Agent declares itself "
                "with work/claim/register-agent. Scheduled work an Agent runs on its own platform "
                "and the external services it reaches are recorded under resident. Open `inventory` "
                "to record what this Agent is and runs, and `overview` to tell the person about all "
                "connected Agents."
            ),
            skills=action_skills(),
        )


__all__ = ["AgentRole"]
