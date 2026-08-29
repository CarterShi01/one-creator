"""Contexture Team ops declaration backed only by TeamAPI."""

from contexture import Role, Tool

from ..system_status import ManagedUnitStatus


class ListRoster(Tool):
    def __init__(self): super().__init__(name="list-roster", read_only=True, description="Return all typed Team profile projections.")
    async def invoke(self) -> dict: return self.channels.team_api.list_roster()

class GetRole(Tool):
    def __init__(self): super().__init__(name="get-role", read_only=True, description="Read one typed Team profile projection.")
    async def invoke(self, name: str) -> dict: return self.channels.team_api.get_role(name)

class ListResources(Tool):
    def __init__(self): super().__init__(name="list-resources", read_only=True, description="List skills, connectors and recommended plugins used by Team profiles.")
    async def invoke(self, kind: str = "") -> dict: return self.channels.team_api.list_resources(kind)

class ScopeRoster(Tool):
    def __init__(self): super().__init__(name="scope-roster", read_only=True, description="Filter profiles by a Team selector.")
    async def invoke(self, selector: str) -> dict: return self.channels.team_api.scope_roster(selector)

class ListHands(Tool):
    def __init__(self): super().__init__(name="list-hands", read_only=True, description="List declared execution runtimes for Team profiles.")
    async def invoke(self) -> dict: return self.channels.team_api.list_hands()

class GetSquad(Tool):
    def __init__(self): super().__init__(name="get-squad", read_only=True, description="Read one Project's enabled Team resources.")
    async def invoke(self, project: str) -> dict: return self.channels.team_api.get_squad(project)

class SetSquad(Tool):
    def __init__(self): super().__init__(name="set-squad", description="Idempotently change one Project's enabled Team resources.")
    async def invoke(self, project: str, kind: str = "profile", enable: list[str] | None = None,
                     disable: list[str] | None = None) -> dict:
        return self.channels.team_api.set_squad(project, kind, enable=enable, disable=disable)

class CreateDraft(Tool):
    def __init__(self): super().__init__(name="create-draft", description="Propose a Team declaration change for review.")
    async def invoke(self, kind: str, title: str, reason: str, name: str, target_scope: str,
                     body: str, effect: str = "", project: str = "one-creator") -> dict:
        return self.channels.team_api.create_draft(kind=kind, title=title, reason=reason,
            name=name, target_scope=target_scope, body=body, effect=effect, project=project)

class ListDrafts(Tool):
    def __init__(self): super().__init__(name="list-drafts", read_only=True, description="List Team declaration proposals by status.")
    async def invoke(self, status: str = "pending") -> dict: return self.channels.team_api.list_drafts(status)

class GetDraft(Tool):
    def __init__(self): super().__init__(name="get-draft", read_only=True, description="Read one complete Team declaration proposal.")
    async def invoke(self, draft_id: str) -> dict: return self.channels.team_api.get_draft(draft_id)

class DecideDraft(Tool):
    def __init__(self): super().__init__(name="decide-draft", description="Founder decision on a Team declaration proposal; application remains a PR.")
    async def invoke(self, draft_id: str, decision: str, note: str | None = None) -> dict:
        return self.channels.team_api.decide_draft(draft_id=draft_id, decision=decision, note=note)


class Ops(Role):
    def __init__(self) -> None:
        super().__init__(name="ops", description="Typed roster queries, runtime Squad selection and declaration DraftDecision.",
            instructions="Profiles remain code declarations. Squad is runtime state; an approved draft authorises a PR but never edits declarations at runtime.",
            tools=[ListRoster(), GetRole(), ListResources(), ScopeRoster(), ListHands(),
                   GetSquad(), SetSquad(), CreateDraft(), ListDrafts(), GetDraft(), DecideDraft(),
                   ManagedUnitStatus("team/ops", name="collector-status")])


__all__ = ["Ops"]
