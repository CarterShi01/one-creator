"""The `agent` root: one place to ask about the Agents connected to this OC.

It mostly composes: registration and reachability stay with Work, schedules
and external connections stay with Resident, identity stays with Account. What
an Agent writes here is its session records (upload, reviewed plan, approval)
and its own self-description page (what it can do, what it is connected to),
both kept by the Agent module.
"""
from __future__ import annotations

from contexture import Role, Tool

from oc_app.capabilities.access import services
from oc_app.capabilities.change_operation_guidance import CHANGE_OPERATION_GUIDANCE

from .actions import action_skills
from .sessions import PROTOCOL, session_tools


class ReadSelfDescription(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="read-self-description", read_only=True,
            description=(
                "Read your own self-description page (what you can do, what you are connected to) "
                "and its etag; another Agent's with its client_id."
            ),
        )

    async def invoke(self, client_id: str = "") -> dict:
        return services(self).agent_self_api.read(client_id=client_id)


class WriteSelfDescription(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="write-self-description",
            description=(
                "Replace your own self-description page with two short Markdown lists: skills (what you "
                "can do) and connections (the tools and services you are connected to). Pass the etag "
                "you read as expected_etag. Never include schedules, secrets or tokens."
            ),
        )

    async def invoke(self, skills: str, connections: str, expected_etag: str = "") -> dict:
        return services(self).agent_self_api.write(
            skills=skills, connections=connections, expected_etag=expected_etag,
        )


class AgentRole(Role):
    def __init__(self) -> None:
        super().__init__(
            name="agent",
            description="See which Agents are connected to OC, what each can do and runs, and archive their sessions; not Tasks.",
            instructions=(
                "An Agent is a person's own assistant connected to OC over MCP. OC records what "
                "Agents report and never starts, schedules or controls them. Reachability and the "
                "Tasks an Agent holds are read with work/dispatch-status; an Agent declares itself "
                "with work/claim/register-agent. What an Agent can do and what it is connected to "
                "is its own self-description page: read it with read-self-description and replace "
                "it with write-self-description. Scheduled work an Agent runs on its own platform "
                "is recorded under automation/reports. Open `inventory` to record what this Agent is and "
                "runs. " + PROTOCOL + CHANGE_OPERATION_GUIDANCE
            ),
            skills=action_skills(),
            tools=[ReadSelfDescription(), WriteSelfDescription(), *session_tools()],
        )


__all__ = ["AgentRole"]
