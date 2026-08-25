"""Concrete ProjectIntentAPI over repository and ProjectAPI ports."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from oc_app.modules.project.api import ProjectAPI

from ..domain.graph import ask_context, dream_packet, graph_errors, graph_view, query_graph
from .commands import create_node, patch_node, replace_links, transition_node
from .ports import ProjectIntentRepository


@dataclass(slots=True)
class ProjectIntentApplication:
    repository: ProjectIntentRepository
    project_api: ProjectAPI
    actor_ref: Callable[[], str]
    clock: Callable[[], str]

    def _project_exists(self, project_ref: str) -> bool:
        try:
            self.project_api.get_project(project_ref.removeprefix("project://"))
        except (KeyError, ValueError):
            return False
        return True

    def get_node(self, node_ref: str) -> dict:
        return self.repository.node(node_ref).model_dump(mode="json")

    def read_graph(self, project: str) -> dict:
        return graph_view(project, self.repository.nodes(project))

    def validate_graph(self, project: str) -> dict:
        errors = graph_errors(project, self.repository.nodes(project))
        return {
            "ok": not errors,
            "project_ref": f"project://{project.removeprefix('project://')}",
            "errors": errors,
        }

    def query_graph(self, project: str, **query: Any) -> dict:
        return query_graph(project, self.repository.nodes(project), **query)

    def ask_context(self, project: str) -> dict:
        return ask_context(project, self.repository.nodes(project))

    def dream_graph(self, project: str) -> dict:
        return dream_packet(project, self.repository.nodes(project))

    def create_node(self, **command: Any) -> dict:
        return create_node(
            self.repository,
            created_by_ref=self.actor_ref(),
            now=self.clock,
            project_exists=self._project_exists,
            **command,
        )

    def patch_node(self, **command: Any) -> dict:
        return patch_node(self.repository, now=self.clock, **command)

    def replace_links(self, **command: Any) -> dict:
        return replace_links(self.repository, now=self.clock, **command)

    def transition_node(self, **command: Any) -> dict:
        return transition_node(self.repository, now=self.clock, **command)


__all__ = ["ProjectIntentApplication"]
