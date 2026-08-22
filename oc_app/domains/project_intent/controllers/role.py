"""Project Intent graph controllers.

The controller owns no MCP approval/scope policy.  A host supplies the
authenticated creator, clock, and Project repository through Channels; the
commands below own only Project Intent graph and CAS rules.
"""

from contexture import Role, Tool

from ..models.graph import ask_context, dream_packet, graph_errors, graph_view, query_graph
from ..use_cases import create_node, patch_node, replace_links, transition_node


def _project_exists(tool: Tool, project_ref: str) -> bool:
    try:
        tool.channels.project_repository.project(project_ref.removeprefix("project://"))
    except (KeyError, ValueError):
        return False
    return True


def _command_clock(tool: Tool):
    return tool.channels.project_intent_clock


class GetIntentNode(Tool):
    def __init__(self) -> None:
        super().__init__(name="get-intent-node", description="Read a Project Intent node by stable ref.", read_only=True)

    async def invoke(self, node_ref: str) -> dict:
        return self.channels.project_intent_repository.node(node_ref).model_dump(mode="json")


class ReadIntentGraph(Tool):
    def __init__(self) -> None:
        super().__init__(name="read-intent-graph", description="Read a Project Intent graph and its deterministic errors.", read_only=True)

    async def invoke(self, project: str) -> dict:
        nodes = self.channels.project_intent_repository.nodes(project)
        return graph_view(project, nodes)


class ValidateIntentGraph(Tool):
    def __init__(self) -> None:
        super().__init__(name="validate-intent-graph", description="Validate one Project Intent graph without repair.", read_only=True)

    async def invoke(self, project: str) -> dict:
        errors = graph_errors(project, self.channels.project_intent_repository.nodes(project))
        return {"ok": not errors, "project_ref": f"project://{project.removeprefix('project://')}", "errors": errors}


class QueryIntentGraph(Tool):
    def __init__(self) -> None:
        super().__init__(name="query-intent-graph", description="Read a bounded Project Intent subgraph.", read_only=True)

    async def invoke(self, project: str, start_refs: list[str] | None = None, kinds: list[str] | None = None,
                     states: list[str] | None = None, depth: int = 1) -> dict:
        return query_graph(project, self.channels.project_intent_repository.nodes(project), start_refs=start_refs,
                           kinds=kinds, states=states, depth=depth)


class AskIntentContext(Tool):
    def __init__(self) -> None:
        super().__init__(name="ask-intent-context", description="Read deterministic normative material for a Project Intent Ask.", read_only=True)

    async def invoke(self, project: str) -> dict:
        return ask_context(project, self.channels.project_intent_repository.nodes(project))


class DreamIntentGraph(Tool):
    def __init__(self) -> None:
        super().__init__(name="dream-intent-graph", description="Produce propose-only Project Intent graph findings.", read_only=True)

    async def invoke(self, project: str) -> dict:
        return dream_packet(project, self.channels.project_intent_repository.nodes(project))


class CreateIntentNode(Tool):
    def __init__(self) -> None:
        super().__init__(name="create-intent-node", description="Create one Project Intent node with request-id identity.")

    async def invoke(self, project_ref: str, kind: str, title: str, request_id: str | None = None,
                     body: str | None = None, truth: str | None = None,
                     refinement_mode: str | None = None, ordinal: int | None = None) -> dict:
        return create_node(
            self.channels.project_intent_repository, project_ref=project_ref, kind=kind, title=title,
            created_by_ref=self.channels.project_intent_created_by_ref, request_id=request_id,
            now=_command_clock(self), project_exists=lambda ref: _project_exists(self, ref), body=body,
            truth=truth, refinement_mode=refinement_mode, ordinal=ordinal)


class PatchIntentNode(Tool):
    def __init__(self) -> None:
        super().__init__(name="patch-intent-node", description="CAS-update mutable semantics of a proposed Project Intent node.")

    async def invoke(self, node_ref: str, expected_revision: int, title: str | None = None,
                     body: str | None = None, truth: str | None = None,
                     refinement_mode: str | None = None, ordinal: int | None = None) -> dict:
        return patch_node(self.channels.project_intent_repository, node_ref=node_ref,
                          expected_revision=expected_revision, now=_command_clock(self), title=title,
                          body=body, truth=truth, refinement_mode=refinement_mode, ordinal=ordinal)


class ReplaceIntentLinks(Tool):
    def __init__(self) -> None:
        super().__init__(name="replace-intent-links", description="CAS-replace explicit typed links on one Project Intent node.")

    async def invoke(self, node_ref: str, expected_revision: int, refined_by: list[str] | None = None,
                     constrained_by: list[str] | None = None, supported_by: list[str] | None = None,
                     conflicts_with: list[str] | None = None, supersedes: list[str] | None = None) -> dict:
        return replace_links(
            self.channels.project_intent_repository, node_ref=node_ref,
            expected_revision=expected_revision, now=_command_clock(self), refined_by=refined_by,
            constrained_by=constrained_by, supported_by=supported_by,
            conflicts_with=conflicts_with, supersedes=supersedes)


class TransitionIntentNode(Tool):
    def __init__(self, name: str, target: str, description: str, *, needs_replacement: bool = False) -> None:
        super().__init__(name=name, description=description)
        self._target = target
        self._needs_replacement = needs_replacement

    async def invoke(self, node_ref: str, expected_revision: int,
                     replacement_ref: str | None = None) -> dict:
        if self._needs_replacement and replacement_ref is None:
            # Keep the use-case error family, but reject omission before an
            # accidental transition can reach persistence.
            raise ValueError("supersede requires replacement_ref")
        return transition_node(
            self.channels.project_intent_repository, node_ref=node_ref, to=self._target,
            expected_revision=expected_revision, now=_command_clock(self),
            replacement_ref=replacement_ref)


class ProjectIntentRole(Role):
    def __init__(self) -> None:
        super().__init__(name="project-intent", description="Own the typed normative intent graph within a Project.",
                         instructions="Treat graph errors as evidence, never silently repair graph truth. Writes require a host approval/audit boundary and the revision read.",
                         tools=[GetIntentNode(), ReadIntentGraph(), QueryIntentGraph(), ValidateIntentGraph(), AskIntentContext(), DreamIntentGraph(),
                                CreateIntentNode(), PatchIntentNode(), ReplaceIntentLinks(),
                                TransitionIntentNode("accept-intent-node", "accepted", "Accept a graph-valid proposed node."),
                                TransitionIntentNode("reject-intent-node", "rejected", "Reject a proposed node."),
                                TransitionIntentNode("archive-intent-node", "archived", "Archive a terminal or proposed node."),
                                TransitionIntentNode("supersede-intent-node", "superseded", "Mark an accepted node superseded by an accepted replacement.", needs_replacement=True)])
