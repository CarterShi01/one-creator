from contexture import Role, Tool

from .commands import UpsertTeamResource, UpsertTeamRole
from ..use_cases import resources, role, roster_views, scoped_roster
from ..infrastructure import squad
from .. import drafts


def _project_scope(tool: Tool, project: str) -> str:
    slug = str(project or "").removeprefix("project://")
    caller = tool.channels.caller()
    if not caller.founder and slug not in caller.allowed_projects:
        raise PermissionError("caller is not scoped to this project Team selection")
    return slug


class ListRoster(Tool):
    def __init__(self) -> None: super().__init__(name="list-roster", description="List resolved Team roles.", read_only=True)
    async def invoke(self) -> dict:
        rows = roster_views(self.channels.team_repository); return {"count": len(rows), "roles": rows}


class GetRole(Tool):
    def __init__(self) -> None: super().__init__(name="get-role", description="Read one resolved Team role.", read_only=True)
    async def invoke(self, name: str) -> dict: return role(self.channels.team_repository, name)


class ListResources(Tool):
    def __init__(self) -> None: super().__init__(name="list-resources", description="List scoped Team capability resources.", read_only=True)
    async def invoke(self, project: str | None = None, hand: str | None = None) -> dict:
        rows = resources(self.channels.team_repository, project, hand); return {"count": len(rows), "resources": rows}


class ScopeRoster(Tool):
    def __init__(self) -> None: super().__init__(name="scope-roster", description="Narrow Team roles by selector.", read_only=True)
    async def invoke(self, selector: str) -> dict:
        rows = scoped_roster(self.channels.team_repository, selector); return {"count": len(rows), "roles": rows}


class GetSquad(Tool):
    def __init__(self) -> None: super().__init__(name="get-squad", description="Read a project's Team runtime selection.", read_only=True)
    async def invoke(self, project: str) -> dict: return squad.get(_project_scope(self, project))


class SetSquad(Tool):
    def __init__(self) -> None: super().__init__(name="set-squad", description="Idempotently modify a project's Team runtime selection.")
    async def invoke(self, project: str, kind: str = "profile", enable: list[str] | None = None,
                     disable: list[str] | None = None) -> dict:
        return squad.set(_project_scope(self, project), kind, enable, disable)

class CreateDraft(Tool):
    def __init__(self): super().__init__(name="create-draft", description="Submit a Team declaration proposal for founder review.")
    async def invoke(self, kind: str, title: str, reason: str, name: str, target_scope: str, body: str, effect: str = "", project: str = "one-creator") -> dict:
        return drafts.create(kind=kind, title=title, reason=reason, name=name, target_scope=target_scope, body=body, effect=effect, source="cockpit", created_by=self.channels.caller().principal_id, project=project)
class ListDrafts(Tool):
    def __init__(self): super().__init__(name="list-drafts", description="List Team declaration proposals by status.", read_only=True)
    async def invoke(self, status: str = "pending") -> dict: return drafts.list_(status=status)
class GetDraft(Tool):
    def __init__(self): super().__init__(name="get-draft", description="Read one Team declaration proposal with its complete body.", read_only=True)
    async def invoke(self, draft_id: str) -> dict: return drafts.get(draft_id)
class DecideDraft(Tool):
    def __init__(self): super().__init__(name="decide-draft", description="Founder approves, dismisses, or requests revision of one Team proposal.")
    async def invoke(self, draft_id: str, decision: str, note: str | None = None) -> dict:
        caller = self.channels.caller(); return drafts.decide(self.channels.team_declaration_repository, draft_id=draft_id, decision=decision, decided_by=caller.principal_id, founder=caller.founder, note=note)


class TeamRole(Role):
    def __init__(self) -> None:
        super().__init__(name="team", description="Read and declare Team role routing and capability declarations.",
                         instructions="Role and Resource YAML remain separate authorities. Host approval/audit wraps writes; the writer validates the complete declaration document and refreshes derived projections.",
                         tools=[ListRoster(), GetRole(), ListResources(), ScopeRoster(), GetSquad(), SetSquad(),
                                UpsertTeamRole(), UpsertTeamResource(), CreateDraft(), ListDrafts(), GetDraft(),
                                DecideDraft()])
