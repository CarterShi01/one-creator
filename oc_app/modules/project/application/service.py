"""Concrete ProjectAPI implementation assembled with explicit ports."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from oc_app.modules.goal.api import GoalAPI

from . import commands
from .ports import ProjectRepository
from .binding import ProjectBindingApplication


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


@dataclass(slots=True)
class ProjectApplication:
    repository: ProjectRepository
    goal_api: GoalAPI
    clock: Callable[[], str] = utc_now
    context_storage: Any | None = None
    context_authorize: Callable[[str, bool], None] | None = None
    binding: ProjectBindingApplication | None = None
    knowledge: Any | None = None

    def list_projects(self) -> dict:
        rows = self.repository.projects()
        return {"count": len(rows), "projects": [row.model_dump(mode="json") for row in rows]}

    def get_project(self, slug: str) -> dict:
        return self.repository.project(slug).model_dump(mode="json")

    def upsert_project(
        self, *, slug: str, expected_revision: int | None = None, **changes: Any
    ) -> dict:
        return commands.upsert_project(
            self.repository,
            self.goal_api,
            slug=slug,
            expected_revision=expected_revision,
            now=self.clock(),
            **changes,
        )

    def create_project_with_binding(
        self, *, slug: str, root_fingerprint: str, machine_ref: str,
        target_id: str, expected_state_digest: str, request_digest: str,
        workflow_ref: str | None = None, **changes: Any,
    ) -> dict:
        """Create a Project and its required local binding intent together.

        The absolute path deliberately stays on the Agent machine.  Its
        inspected identity is required here, so a supported create operation
        can never produce a Project without a directory-binding workflow.
        """
        try:
            self.repository.project(slug)
        except KeyError:
            pass
        else:
            raise ValueError(f"Project {slug!r} already exists; revise it under CAS")
        binding = self._binding()
        binding.validate_intent(
            root_fingerprint=root_fingerprint, machine_ref=machine_ref,
            target_id=target_id, expected_state_digest=expected_state_digest,
            request_digest=request_digest, workflow_ref=workflow_ref,
        )
        candidate = commands.prepare_project(
            self.repository, self.goal_api, slug=slug, now=self.clock(),
            expected_revision=None, **changes,
        )
        ticket = binding.issue_create(
            project=candidate, root_fingerprint=root_fingerprint,
            machine_ref=machine_ref, target_id=target_id,
            expected_state_digest=expected_state_digest,
            request_digest=request_digest, workflow_ref=workflow_ref,
        )
        return {
            "ok": True, "slug": slug, "created": False,
            "state": "awaiting_local_binding", "revision": candidate.revision,
            "binding": ticket,
        }

    def revise_project(
        self, *, slug: str, expected_revision: int, **changes: Any
    ) -> dict:
        """Revise an existing Project; this boundary never creates one."""
        self.repository.project(slug)
        return self.upsert_project(
            slug=slug, expected_revision=expected_revision, **changes,
        )

    def transition_project(
        self, *, slug: str, expected_revision: int, to: str
    ) -> dict:
        return commands.transition_project(
            self.repository,
            slug=slug,
            expected_revision=expected_revision,
            to=to,
            now=self.clock(),
        )

    def replace_components(
        self, *, slug: str, components: dict, expected_revision: int
    ) -> dict:
        return commands.replace_components(
            self.repository,
            slug=slug,
            components=components,
            expected_revision=expected_revision,
            now=self.clock(),
        )

    def get_document_policy(self, *, slug: str) -> dict:
        project = self.repository.project(slug)
        if self.context_authorize is not None:
            self.context_authorize(slug, False)
        return {
            "project": slug, "revision": project.revision,
            "document_policy": project.document_policy.model_dump(mode="json"),
        }

    def replace_document_policy(
        self, *, slug: str, document_policy: dict, expected_revision: int,
    ) -> dict:
        if self.context_authorize is not None:
            self.context_authorize(slug, True)
        return commands.replace_document_policy(
            self.repository, slug=slug, document_policy=document_policy,
            expected_revision=expected_revision, now=self.clock(),
        )

    def resolve_document_target(self, *, slug: str, genre: str, path: str = "") -> dict:
        return self._context_store().resolve(slug, genre, path)

    def issue_binding(self, *, project_slug: str, root_fingerprint: str, machine_ref: str,
                      target_id: str, expected_state_digest: str, request_digest: str,
                      workflow_ref: str | None = None) -> dict:
        return self._binding().issue(
            project_slug=project_slug, root_fingerprint=root_fingerprint,
            machine_ref=machine_ref, target_id=target_id,
            expected_state_digest=expected_state_digest, request_digest=request_digest,
            workflow_ref=workflow_ref,
        )

    def get_binding_manifest(self, *, ticket: str) -> dict:
        return self._binding().manifest(ticket=ticket)

    def record_binding_receipt(self, *, ticket: str, receipt: dict) -> dict:
        return self._binding().receipt(ticket=ticket, receipt=receipt)

    def propose_knowledge(self, **command: Any) -> dict:
        return self._knowledge().propose(**command)

    def list_knowledge_promotions(self, **query: Any) -> dict:
        return self._knowledge().list(**query)

    def get_knowledge_promotion(self, promotion_id: str,
                                include_draft: bool = False) -> dict:
        return self._knowledge().get(promotion_id, include_draft=include_draft)

    def decide_knowledge_promotion(self, promotion_id: str, **command: Any) -> dict:
        return self._knowledge().decide(promotion_id, **command)

    def record_knowledge_promotion_receipt(self, promotion_id: str,
                                           **command: Any) -> dict:
        return self._knowledge().record_receipt(promotion_id, **command)

    def list_context(self, subject_ref: str, *, path: str = "", limit: int = 200) -> dict:
        slug = self._context_subject(subject_ref, write=False)
        return self._context_store().list(slug, path, limit=limit)

    def read_context(self, subject_ref: str, *, ref: str, byte_budget: int = 262_144) -> dict:
        slug = self._context_subject(subject_ref, write=False)
        return self._context_store().read(
            slug, self._context_path(slug, ref), byte_budget=byte_budget)

    def write_context(self, subject_ref: str, *, ref: str, body: str,
                      expected_etag: str | None = None) -> dict:
        slug = self._context_subject(subject_ref, write=True)
        return self._context_store().write(
            slug, self._context_path(slug, ref), body, expected_etag=expected_etag)

    def append_context(self, subject_ref: str, *, destination: str, body: str,
                       title: str | None = None, expected_etag: str | None = None) -> dict:
        slug = self._context_subject(subject_ref, write=True)
        return self._context_store().append(
            slug, self._context_path(slug, destination), body, title=title,
            expected_etag=expected_etag)

    def _context_subject(self, subject_ref: str, *, write: bool) -> str:
        value = str(subject_ref)
        if not value.startswith("project://"):
            raise ValueError("ProjectContext subject_ref must be a project:// ref")
        slug = value.removeprefix("project://")
        project = self.repository.project(slug)
        if self.context_authorize is not None:
            self.context_authorize(slug, write)
        if write and project.status == "archived":
            raise PermissionError(f"archived Project context is read-only: project://{slug}")
        return slug

    def _context_store(self):
        if self.context_storage is None:
            raise RuntimeError("ProjectContext storage is not configured")
        return self.context_storage

    def _binding(self) -> ProjectBindingApplication:
        if self.binding is None:
            raise RuntimeError("Project Binding is not configured")
        return self.binding

    def _knowledge(self):
        if self.knowledge is None:
            raise RuntimeError("Project Knowledge Promotion is not configured")
        return self.knowledge

    @staticmethod
    def _context_path(slug: str, ref: str) -> str:
        prefix = f"project://{slug}/context/"
        value = str(ref)
        if value.startswith(prefix):
            return value[len(prefix):]
        if "://" in value:
            raise PermissionError("context ref belongs to another subject")
        return value.strip("/")


__all__ = ["ProjectApplication", "utc_now"]
