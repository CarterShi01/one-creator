"""Concrete ProjectIntentAPI over repository and ProjectAPI ports."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from oc_app.modules.project.api import ProjectAPI
from oc_app.platform.change_emission import emit_change
from oc_app.platform.resource_changes import ChangePublisher

from ..domain.graph import ask_context, dream_packet, graph_errors, graph_view, query_graph
from .commands import create_node, patch_node, replace_links, transition_node
from .ports import ProjectIntentRepository


@dataclass(slots=True)
class ProjectIntentApplication:
    repository: ProjectIntentRepository
    project_api: ProjectAPI
    actor_ref: Callable[[], str]
    clock: Callable[[], str]
    authorize_project: Callable[[str, str], None] | None = None
    changes: ChangePublisher | None = None

    def _changed(self, project: str, result: dict) -> dict:
        emit_change(self.changes, "project", f"project://{project.removeprefix('project://')}", outcome=result)
        return result

    def _authorize(self, project: str, action: str) -> str:
        slug = str(project or "").removeprefix("project://").strip()
        if not slug:
            raise ValueError("project is required")
        if self.authorize_project is not None:
            self.authorize_project(slug, action)
        return slug

    def _project_exists(self, project_ref: str) -> bool:
        try:
            self.project_api.get_project(project_ref.removeprefix("project://"))
        except (KeyError, ValueError):
            return False
        return True

    def get_node(self, node_ref: str) -> dict:
        node = self.repository.node(node_ref)
        self._authorize(node.project_ref, "read")
        return node.model_dump(mode="json")

    def read_graph(self, project: str) -> dict:
        slug = self._authorize(project, "read")
        return graph_view(slug, self.repository.nodes(slug))

    def validate_graph(self, project: str) -> dict:
        slug = self._authorize(project, "read")
        errors = graph_errors(slug, self.repository.nodes(slug))
        return {
            "ok": not errors,
            "project_ref": f"project://{slug}",
            "errors": errors,
        }

    def query_graph(self, project: str, **query: Any) -> dict:
        slug = self._authorize(project, "read")
        return query_graph(slug, self.repository.nodes(slug), **query)

    def ask_context(self, project: str) -> dict:
        slug = self._authorize(project, "read")
        return ask_context(slug, self.repository.nodes(slug))

    def dream_graph(self, project: str) -> dict:
        slug = self._authorize(project, "read")
        return dream_packet(slug, self.repository.nodes(slug))

    def create_node(self, **command: Any) -> dict:
        project_ref = str(command.get("project_ref") or "")
        self._authorize(project_ref, "create")
        result = create_node(
            self.repository,
            created_by_ref=self.actor_ref(),
            now=self.clock,
            project_exists=self._project_exists,
            **command,
        )
        return self._changed(project_ref, result)

    def patch_node(self, **command: Any) -> dict:
        node = self.repository.node(str(command.get("node_ref") or ""))
        self._authorize(node.project_ref, "update")
        result = patch_node(self.repository, now=self.clock, **command)
        return self._changed(node.project_ref, result)

    def replace_links(self, **command: Any) -> dict:
        node = self.repository.node(str(command.get("node_ref") or ""))
        self._authorize(node.project_ref, "update")
        result = replace_links(self.repository, now=self.clock, **command)
        return self._changed(node.project_ref, result)

    def transition_node(self, **command: Any) -> dict:
        node = self.repository.node(str(command.get("node_ref") or ""))
        self._authorize(node.project_ref, "approve")
        result = transition_node(self.repository, now=self.clock, **command)
        return self._changed(node.project_ref, result)


__all__ = ["ProjectIntentApplication"]
