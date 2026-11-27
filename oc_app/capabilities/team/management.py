"""Team management: ordinary Tools and Skills directly under the ``team`` root.

They read the Team and govern changes through drafts the person approves. They
used to sit under the ``team/ops/{inspect,govern}`` Roles; they kept their seed
node ids when they moved, so bindings copied from them still resolve.
"""

from contexture import Skill, Tool

from oc_app.capabilities.access import services
from oc_app.capabilities.change_operation_results import committed_owner_result
from contexture.usage import Subjects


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
                "A Team change is one oc.team-graph-draft/2 YAML document with base_revision and "
                "1-10 operations: add_role/update_role/add_skill/update_skill. A business Role does "
                "not need an execution Hand. Exact existing native node IDs are required for updates. "
                "Legacy oc.team-graph-draft/1 single-operation documents remain supported. "
                "A draft changes nothing until the person approves it. Approval reviews "
                "the exact change, then commits and publishes it; record a decision only when the "
                "person made it."
            ))


class ListRoster(Tool):
    def __init__(self): super().__init__(name="list-roster", read_only=True, description="Return accepted business Roles; assignable Profiles are a subset, never infer a Hand for generic methods.")
    async def invoke(self) -> dict: return services(self).team_api.list_roster()


class GetRole(Tool):
    def __init__(self): super().__init__(name="get-role", read_only=True, description="Read one accepted business Role and its native graph_version.reference; use that exact capability ref to open methods.")
    async def invoke(self, name: str) -> dict: return services(self).team_api.get_role(name)


class ListResources(Tool):
    def __init__(self): super().__init__(name="list-resources", read_only=True, description="List the Skills and plugins Team members use; suggested external tools are on each member (get-role).")
    async def invoke(self, kind: str = "") -> dict: return services(self).team_api.list_resources(kind)


class ScopeRoster(Tool):
    def __init__(self): super().__init__(name="scope-roster", read_only=True, description="Filter accepted business Roles by a Team selector; execution Profiles remain an assignable subset.")
    async def invoke(self, selector: str) -> dict: return services(self).team_api.scope_roster(selector)


class ListHands(Tool):
    def __init__(self): super().__init__(name="list-hands", read_only=True, description="List declared execution runtimes for Team Profiles.")
    async def invoke(self) -> dict: return services(self).team_api.list_hands()


class CreateDraft(Tool):
    def __init__(self): super().__init__(name="create-draft", description=(
        "Propose a Team change for the person to decide; nothing changes until they accept it. body is "
        "one oc.team-graph-draft/2 YAML document: schema, base_revision (native revision string), "
        "operations (1-10 closed objects). Operations: add_role requires role (stable key), description, "
        "instructions; optional title/project/tags/compatible_harnesses, never hand. update_role requires "
        "role, node_id, description; optional instructions/title. add_skill requires role, skill, description, "
        "instructions, and role_node_id unless the Role was added earlier in this same draft. update_skill "
        "requires role, node_id, description; optional instructions/title/skill. One draft becomes one "
        "exact reviewed native transaction. The old /1 format remains supported: schema "
        "(oc.team-graph-draft/1), op, profile "
        "(the member's name), description (one line), instructions (the full text after the change; "
        "required for add_skill and add_profile). add_skill and update_skill also take skill (the "
        "ability's name); add_profile also takes hand (a name from list-hands) and may take project (a "
        "slug); bind_tool takes tool and binding_of (an existing Tool ref) and no instructions. Names "
        "are lowercase letters, digits and hyphens. op is add_skill | update_skill | add_profile | "
        "update_profile | bind_tool. For a skill op pass name = the skill, target_scope = resource, "
        "kind = skill; for a profile op pass name = the member, target_scope = role, kind = role. "
        "title, reason and effect are what the person reads when deciding."))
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
    @committed_owner_result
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

    @committed_owner_result
    async def invoke(self, draft_id: str) -> dict:
        return services(self).team_api.dispatch_draft_graph(draft_id=draft_id)


class DraftGraphStatus(Tool):
    def __init__(self):
        super().__init__(name="draft-graph-status", read_only=True, description="Read Team approval/outbox and exact native commit/release/observation receipts; historical observation is not a live worker-adoption claim.")

    async def invoke(self, draft_id: str) -> dict:
        return services(self).team_api.draft_graph_status(draft_id=draft_id)


def management_skills() -> list[Skill]:
    return [InspectTeam(), GovernTeam()]


def management_tools() -> list[Tool]:
    return [ListRoster(), GetRole(), ListResources(), ScopeRoster(), ListHands(),
            CreateDraft(), ListDrafts(), GetDraft(), DecideDraft(), ReviewDraftGraph(),
            DispatchDraftGraph(), DraftGraphStatus()]

# Which business objects each call touches, for the usage ledger (Contexture ADR 026).
_MEMBER = Subjects.template("team://role/{name}")
GetRole.subjects = _MEMBER
CreateDraft.subjects = _MEMBER


__all__ = ["management_skills", "management_tools"]
