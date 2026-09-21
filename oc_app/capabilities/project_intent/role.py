"""Project Intent graph Contexture capability."""

from contexture import Role, Tool

from oc_app.capabilities.access import services
from oc_app.modules.project_intent.api import ProjectIntentAPI


def _api(tool: Tool) -> ProjectIntentAPI:
    return services(tool).project_intent_api


class GetIntentNode(Tool):
    def __init__(self) -> None:
        super().__init__(name="get-intent-node", description="Read a Project Intent node by stable ref.", read_only=True)

    async def invoke(self, node_ref: str) -> dict:
        return _api(self).get_node(node_ref)


class ReadIntentGraph(Tool):
    def __init__(self) -> None:
        super().__init__(name="read-intent-graph", description="Read a Project Intent graph and its deterministic errors.", read_only=True)

    async def invoke(self, project: str) -> dict:
        return _api(self).read_graph(project)


class ValidateIntentGraph(Tool):
    def __init__(self) -> None:
        super().__init__(name="validate-intent-graph", description="Validate one Project Intent graph without repair.", read_only=True)

    async def invoke(self, project: str) -> dict:
        return _api(self).validate_graph(project)


class QueryIntentGraph(Tool):
    def __init__(self) -> None:
        super().__init__(name="query-intent-graph", description="Read a bounded Project Intent subgraph.", read_only=True)

    async def invoke(
        self,
        project: str,
        start_refs: list[str] | None = None,
        kinds: list[str] | None = None,
        states: list[str] | None = None,
        depth: int = 1,
    ) -> dict:
        return _api(self).query_graph(
            project,
            start_refs=start_refs,
            kinds=kinds,
            states=states,
            depth=depth,
        )


class AskIntentContext(Tool):
    def __init__(self) -> None:
        super().__init__(name="ask-intent-context", description="Read deterministic normative material for a Project Intent Ask.", read_only=True)

    async def invoke(self, project: str) -> dict:
        return _api(self).ask_context(project)


class DreamIntentGraph(Tool):
    def __init__(self) -> None:
        super().__init__(name="dream-intent-graph", description="Produce propose-only Project Intent graph findings.", read_only=True)

    async def invoke(self, project: str) -> dict:
        return _api(self).dream_graph(project)


class CreateIntentNode(Tool):
    def __init__(self) -> None:
        super().__init__(name="create-intent-node", description="Create one Project Intent node with request-id identity.")

    async def invoke(
        self,
        project_ref: str,
        kind: str,
        title: str,
        request_id: str | None = None,
        body: str | None = None,
        truth: str | None = None,
        refinement_mode: str | None = None,
        ordinal: int | None = None,
    ) -> dict:
        return _api(self).create_node(
            project_ref=project_ref,
            kind=kind,
            title=title,
            request_id=request_id,
            body=body,
            truth=truth,
            refinement_mode=refinement_mode,
            ordinal=ordinal,
        )


class PatchIntentNode(Tool):
    def __init__(self) -> None:
        super().__init__(name="patch-intent-node", description="CAS-update mutable semantics of a proposed Project Intent node.")

    async def invoke(
        self,
        node_ref: str,
        expected_revision: int,
        title: str | None = None,
        body: str | None = None,
        truth: str | None = None,
        refinement_mode: str | None = None,
        ordinal: int | None = None,
    ) -> dict:
        return _api(self).patch_node(
            node_ref=node_ref,
            expected_revision=expected_revision,
            title=title,
            body=body,
            truth=truth,
            refinement_mode=refinement_mode,
            ordinal=ordinal,
        )


class ReplaceIntentLinks(Tool):
    def __init__(self) -> None:
        super().__init__(name="replace-intent-links", description="CAS-replace explicit typed links on one Project Intent node.")

    async def invoke(
        self,
        node_ref: str,
        expected_revision: int,
        refined_by: list[str] | None = None,
        constrained_by: list[str] | None = None,
        supported_by: list[str] | None = None,
        conflicts_with: list[str] | None = None,
        supersedes: list[str] | None = None,
    ) -> dict:
        return _api(self).replace_links(
            node_ref=node_ref,
            expected_revision=expected_revision,
            refined_by=refined_by,
            constrained_by=constrained_by,
            supported_by=supported_by,
            conflicts_with=conflicts_with,
            supersedes=supersedes,
        )


class TransitionIntentNode(Tool):
    def __init__(self, name: str, target: str, description: str, *, needs_replacement: bool = False) -> None:
        super().__init__(name=name, description=description)
        self._target = target
        self._needs_replacement = needs_replacement

    async def invoke(
        self,
        node_ref: str,
        expected_revision: int,
        replacement_ref: str | None = None,
    ) -> dict:
        if self._needs_replacement and replacement_ref is None:
            raise ValueError("supersede requires replacement_ref")
        return _api(self).transition_node(
            node_ref=node_ref,
            to=self._target,
            expected_revision=expected_revision,
            replacement_ref=replacement_ref,
        )


class ProjectIntentRole(Role):
    def __init__(self) -> None:
        super().__init__(
            name="project-intent",
            description="Manage a Project's normative decisions, constraints, links and review states.",
            instructions=(
                "Treat graph errors as evidence, never silently repair graph truth. "
                "Writes require approval and the revision read."
            ),
            tools=[
                GetIntentNode(), ReadIntentGraph(), QueryIntentGraph(), ValidateIntentGraph(),
                AskIntentContext(), DreamIntentGraph(), CreateIntentNode(), PatchIntentNode(),
                ReplaceIntentLinks(),
                TransitionIntentNode("accept-intent-node", "accepted", "Accept a graph-valid proposed node."),
                TransitionIntentNode("reject-intent-node", "rejected", "Reject a proposed node."),
                TransitionIntentNode("archive-intent-node", "archived", "Archive a terminal or proposed node."),
                TransitionIntentNode(
                    "supersede-intent-node",
                    "superseded",
                    "Mark an accepted node superseded by an accepted replacement.",
                    needs_replacement=True,
                ),
            ],
        )


__all__ = ["ProjectIntentRole"]
