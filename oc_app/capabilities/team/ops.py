"""Contexture-native Team Ops tree over the Team API."""

from contexture import Role, Skill, Tool

from oc_app.capabilities.access import services


class InspectTeam(Skill):
    def __init__(self) -> None:
        super().__init__(name="inspect-team",
            description="Read the declared Team as one Role / Skill / Tool capability tree.",
            instructions="Read the current members and their Skills before proposing any Team change.")


class GovernTeam(Skill):
    def __init__(self) -> None:
        super().__init__(name="govern-team-change",
            description="Create a Team change draft, preview it, and record the person's decision; approval publishes it.",
            instructions=(
                "A Team change is a draft whose body is one oc.team-graph-draft/1 YAML document "
                "(op add_skill, update_skill, add_profile, update_profile or bind_tool); other bodies "
                "are refused. A draft changes nothing until the person approves it. Approval reviews "
                "the exact change, then commits and publishes it; record a decision only when the "
                "person made it."
            ))


class ListRoster(Tool):
    def __init__(self): super().__init__(name="list-roster", read_only=True, description="Return all typed Team Profile projections.")
    async def invoke(self) -> dict: return services(self).team_api.list_roster()


class GetRole(Tool):
    def __init__(self): super().__init__(name="get-role", read_only=True, description="Read one typed Team Profile projection.")
    async def invoke(self, name: str) -> dict: return services(self).team_api.get_role(name)


class ListResources(Tool):
    def __init__(self): super().__init__(name="list-resources", read_only=True, description="List the Skills and plugins Team members use; suggested external tools are on each member (get-role).")
    async def invoke(self, kind: str = "") -> dict: return services(self).team_api.list_resources(kind)


class ScopeRoster(Tool):
    def __init__(self): super().__init__(name="scope-roster", read_only=True, description="Filter Profiles by a Team selector.")
    async def invoke(self, selector: str) -> dict: return services(self).team_api.scope_roster(selector)


class ListHands(Tool):
    def __init__(self): super().__init__(name="list-hands", read_only=True, description="List declared execution runtimes for Team Profiles.")
    async def invoke(self) -> dict: return services(self).team_api.list_hands()


class CreateDraft(Tool):
    def __init__(self): super().__init__(name="create-draft", description=(
        "Propose a Team change for the person to decide. body is one oc.team-graph-draft/1 YAML "
        "document: schema, op (add_skill | update_skill | add_profile | update_profile | bind_tool), "
        "profile, description, plus skill / hand / instructions as the op needs."))
    async def invoke(self, kind: str, title: str, reason: str, name: str,
                     target_scope: str, body: str, effect: str = "",
                     project: str = "") -> dict:
        return services(self).team_api.create_draft(
            kind=kind, title=title, reason=reason, name=name,
            target_scope=target_scope, body=body, effect=effect, project=project)


class ListDrafts(Tool):
    def __init__(self): super().__init__(name="list-drafts", read_only=True, description="List Team declaration proposals by status.")
    async def invoke(self, status: str = "pending") -> dict: return services(self).team_api.list_drafts(status)


class GetDraft(Tool):
    def __init__(self): super().__init__(name="get-draft", read_only=True, description="Read one complete Team declaration proposal.")
    async def invoke(self, draft_id: str) -> dict: return services(self).team_api.get_draft(draft_id)


class DecideDraft(Tool):
    def __init__(self): super().__init__(name="decide-draft", description=(
        "Record the person's decision on one draft: approve, dismiss or revise. Approving reviews the "
        "draft's exact change first when needed, then commits and publishes it; pass reviewed_digest "
        "to approve exactly the review you showed the person."))
    async def invoke(self, draft_id: str, decision: str,
                     note: str | None = None, reviewed_digest: str = "",
                     approval_ref: str = "", release_approval_ref: str = "") -> dict:
        # approval_ref / release_approval_ref serve an operator's native graph
        # host that does not mint approvals itself; OC's own Team mints them.
        command = {"draft_id": draft_id, "decision": decision, "note": note}
        if reviewed_digest or approval_ref or release_approval_ref:
            command.update(reviewed_digest=reviewed_digest, approval_ref=approval_ref,
                           release_approval_ref=release_approval_ref)
        return services(self).team_api.decide_draft(**command)


class ReviewDraftGraph(Tool):
    def __init__(self):
        super().__init__(name="review-draft-graph", description=(
            "Preview the exact Team change one draft would make and its review digest, to show the "
            "person before they decide. Leave proposal_id empty."))

    async def invoke(self, draft_id: str, proposal_id: str = "") -> dict:
        return services(self).team_api.review_draft_graph(draft_id=draft_id, proposal_id=proposal_id)


class DispatchDraftGraph(Tool):
    def __init__(self):
        super().__init__(name="dispatch-draft-graph", description="Explicitly dispatch or recover an approved exact Graph outbox under current policy. Commit/requested/observed remain separate; this never prepares a deployment or claims worker adoption.")

    async def invoke(self, draft_id: str) -> dict:
        return services(self).team_api.dispatch_draft_graph(draft_id=draft_id)


class DraftGraphStatus(Tool):
    def __init__(self):
        super().__init__(name="draft-graph-status", read_only=True, description="Read Team approval/outbox and exact native commit/release/observation receipts; historical observation is not a live worker-adoption claim.")

    async def invoke(self, draft_id: str) -> dict:
        return services(self).team_api.draft_graph_status(draft_id=draft_id)


class Inspect(Role):
    def __init__(self) -> None:
        super().__init__(name="inspect", description="Read the Team members, their Skills and runtimes.",
            instructions="Open this Role when you need the current declared Team shape.",
            skills=[InspectTeam()], tools=[ListRoster(), GetRole(), ListResources(),
                                          ScopeRoster(), ListHands()])


class Govern(Role):
    def __init__(self) -> None:
        super().__init__(name="govern", description="Draft, preview, and decide Team changes.",
            instructions=("Create a draft, preview its exact change, and decide it only as the person "
                          "decided; approval commits and publishes the change."),
            skills=[GovernTeam()], tools=[CreateDraft(), ListDrafts(), GetDraft(),
                                         DecideDraft(), ReviewDraftGraph(), DispatchDraftGraph(), DraftGraphStatus()])


class TeamOps(Role):
    def __init__(self) -> None:
        super().__init__(name="ops",
            description="Internal Role for inspecting and governing Team itself.",
            instructions=("This is a system meta-Role, not an assignable Profile. The Team changes only "
                          "through a draft the person approves; approval publishes it."),
            children=[Inspect(), Govern()])


__all__ = ["TeamOps"]
