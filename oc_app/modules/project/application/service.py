"""Concrete ProjectAPI implementation assembled with explicit ports."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any
from urllib.parse import unquote

from . import commands
from .binding import ProjectBindingApplication
from .navigation import ManagedProjectNavigation
from .ports import ProjectRepository


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


@dataclass(slots=True)
class ProjectApplication:
    repository: ProjectRepository
    clock: Callable[[], str] = utc_now
    context_storage: Any | None = None
    resource_search: Any | None = None
    task_context: Any | None = None
    context_authorize: Callable[[str, bool], None] | None = None
    binding: ProjectBindingApplication | None = None
    knowledge: Any | None = None
    access_authorize: Callable[[str, str], None] | None = None
    authorize_create: Callable[[], None] | None = None
    visible_projects: Callable[[], set[str]] | None = None
    actor_ref: Callable[[], str] | None = None
    on_project_created: Callable[[Any], None] | None = None
    type_role_resolver: Callable[[list[str]], dict] | None = None
    navigation_producer: ManagedProjectNavigation | None = None

    def navigation_snapshot(self) -> dict:
        from .navigation import navigation_snapshot
        return navigation_snapshot(self)

    def review_navigation(self, *, idempotency_key: str, correlation_id: str,
                          expires_at: str) -> dict:
        if self.navigation_producer is None:
            raise ValueError("managed_project_navigation_unavailable")
        return self.navigation_producer.review(
            idempotency_key=idempotency_key, correlation_id=correlation_id, expires_at=expires_at,
        )

    def commit_navigation(self, review: dict, *, approval_ref: str) -> dict:
        if self.navigation_producer is None:
            raise ValueError("managed_project_navigation_unavailable")
        return self.navigation_producer.commit(review, approval_ref=approval_ref)

    def list_projects(self) -> dict:
        rows = self.repository.projects()
        if self.visible_projects is not None:
            visible = self.visible_projects()
            rows = [row for row in rows if row.slug in visible]
        return {"count": len(rows), "projects": [row.model_dump(mode="json") for row in rows]}

    def get_project(self, slug: str) -> dict:
        self._authorize(slug, "read")
        row = self.repository.project(slug)
        return row.model_dump(mode="json")

    def upsert_project(
        self, *, slug: str, expected_revision: int | None = None, **changes: Any
    ) -> dict:
        if expected_revision is None:
            if self.authorize_create is not None:
                self.authorize_create()
        else:
            self._authorize(slug, "update")
        changes = dict(changes)
        if expected_revision is None and self.actor_ref is not None:
            changes["owner_ref"] = self.actor_ref()
        candidate = commands.prepare_project(
            self.repository,
            slug=slug,
            expected_revision=expected_revision,
            now=self.clock(),
            **changes,
        )
        # Removing a Type is itself an operation on a typed Project. Resolve
        # the union of before/after Types so an update cannot evade the
        # current Type Role by deleting it in the candidate.
        operation_types = set(candidate.types)
        if expected_revision is not None:
            operation_types.update(self.repository.project(slug).types)
        type_roles = self._require_type_roles(sorted(operation_types))
        result = commands.persist_project(
            self.repository, candidate=candidate,
            expected_revision=expected_revision,
        )
        result["type_roles"] = type_roles["required_roles"]
        if expected_revision is None and self.on_project_created is not None:
            self.on_project_created(self.repository.project(slug))
        return result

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
        if self.authorize_create is not None:
            self.authorize_create()
        binding = self._binding()
        binding.validate_intent(
            root_fingerprint=root_fingerprint, machine_ref=machine_ref,
            target_id=target_id, expected_state_digest=expected_state_digest,
            request_digest=request_digest, workflow_ref=workflow_ref,
        )
        candidate = commands.prepare_project(
            self.repository, slug=slug, now=self.clock(),
            expected_revision=None, **changes,
        )
        if self.actor_ref is not None:
            candidate = candidate.model_copy(update={"owner_ref": self.actor_ref()})
        self._require_type_roles(candidate.types)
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
        self._authorize(slug, "update")
        self.repository.project(slug)
        return self.upsert_project(
            slug=slug, expected_revision=expected_revision, **changes,
        )

    def transition_project(
        self, *, slug: str, expected_revision: int, to: str
    ) -> dict:
        self._authorize(slug, "update")
        self._require_type_roles(self.repository.project(slug).types)
        return commands.transition_project(
            self.repository,
            slug=slug,
            expected_revision=expected_revision,
            to=to,
            now=self.clock(),
        )

    def get_document_policy(self, *, slug: str) -> dict:
        self._authorize(slug, "read")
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
        self._authorize(slug, "update")
        self._require_type_roles(self.repository.project(slug).types)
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
        self._authorize(project_slug, "update")
        self._require_type_roles(self.repository.project(project_slug).types)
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
        slug = str(command.get("project") or "").removeprefix("project://").strip()
        if slug:
            self._require_type_roles(self.repository.project(slug).types)
        return self._knowledge().propose(**command)

    def list_knowledge_promotions(self, **query: Any) -> dict:
        return self._knowledge().list(**query)

    def get_knowledge_promotion(self, promotion_id: str,
                                include_draft: bool = False) -> dict:
        return self._knowledge().get(promotion_id, include_draft=include_draft)

    def decide_knowledge_promotion(self, promotion_id: str, **command: Any) -> dict:
        self._require_promotion_type_roles(promotion_id)
        return self._knowledge().decide(promotion_id, **command)

    def record_knowledge_promotion_receipt(self, promotion_id: str,
                                           **command: Any) -> dict:
        self._require_promotion_type_roles(promotion_id)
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
        self._require_type_roles(self.repository.project(slug).types)
        return self._context_store().write(
            slug, self._context_path(slug, ref), body, expected_etag=expected_etag)

    def append_context(self, subject_ref: str, *, destination: str, body: str,
                       title: str | None = None, expected_etag: str | None = None) -> dict:
        slug = self._context_subject(subject_ref, write=True)
        self._require_type_roles(self.repository.project(slug).types)
        return self._context_store().append(
            slug, self._context_path(slug, destination), body, title=title,
            expected_etag=expected_etag)

    # Resource is the public product term. Context remains the storage
    # protocol and a short-lived compatibility operation name.
    def list_resources(self, subject_ref: str, *, path: str = "", limit: int = 200) -> dict:
        return self.list_context(subject_ref, path=path, limit=limit)

    def read_resource(self, subject_ref: str, *, ref: str,
                      byte_budget: int = 262_144,
                      tail_bytes: int = 0) -> dict:
        if type(byte_budget) is not int or not 0 <= byte_budget <= 1_048_576:
            raise ValueError("byte_budget must be an integer between 0 and 1048576")
        if type(tail_bytes) is not int or not 0 <= tail_bytes <= 1_048_576:
            raise ValueError("tail_bytes must be an integer between 0 and 1048576")
        if tail_bytes > byte_budget:
            raise ValueError("tail_bytes must not exceed byte_budget")
        slug = self._context_subject(subject_ref, write=False)
        task = self._task_resource(slug, ref)
        if task is None:
            value = self._context_store().read(
                slug, self._context_path(slug, ref),
                byte_budget=1_048_576 if tail_bytes else byte_budget,
            )
        else:
            if self.task_context is None:
                raise RuntimeError("Task Context Resource storage is unavailable")
            task_id, path = task
            value = self.task_context.read(
                slug, task_id, path,
                byte_budget=1_048_576 if tail_bytes else byte_budget,
            )
            value = {**value, "ref": ref, "kind": "document"}
        return self._tail_resource_view(value, tail_bytes) if tail_bytes else value

    @staticmethod
    def _tail_resource_view(value: dict, tail_bytes: int) -> dict:
        if value.get("kind") != "document" or not isinstance(value.get("content"), str):
            raise ValueError("tail_bytes is supported only for text documents")
        if value.get("truncated"):
            raise ValueError("Project Resource exceeds the maximum tail-read size")
        raw = value["content"].encode("utf-8")
        start = max(0, len(raw) - tail_bytes)
        content = raw[start:].decode("utf-8", errors="ignore")
        return {
            **value,
            "content": content,
            "truncated": start > 0,
            "view": {
                "mode": "tail",
                "start_byte": start,
                "end_byte": len(raw),
            },
        }

    def write_resource(self, subject_ref: str, *, ref: str, body: str,
                       expected_etag: str | None = None) -> dict:
        return self.write_context(
            subject_ref, ref=ref, body=body, expected_etag=expected_etag,
        )

    def upload_resource(self, subject_ref: str, *, ref: str, content: str,
                        encoding: str = "base64",
                        expected_etag: str | None = None) -> dict:
        slug = self._context_subject(subject_ref, write=True)
        self._require_type_roles(self.repository.project(slug).types)
        return self._context_store().upload(
            slug, self._context_path(slug, ref), content, encoding=encoding,
            expected_etag=expected_etag,
        )

    def append_resource(self, subject_ref: str, *, destination: str, body: str,
                        title: str | None = None,
                        expected_etag: str | None = None) -> dict:
        return self.append_context(
            subject_ref, destination=destination, body=body, title=title,
            expected_etag=expected_etag,
        )

    def mkdir_resource(self, subject_ref: str, *, path: str) -> dict:
        slug = self._context_subject(subject_ref, write=True)
        self._require_type_roles(self.repository.project(slug).types)
        return self._context_store().mkdir(slug, self._context_path(slug, path))

    def move_resource(self, subject_ref: str, *, source: str, target: str,
                      expected_etag: str) -> dict:
        slug = self._context_subject(subject_ref, write=True)
        self._require_type_roles(self.repository.project(slug).types)
        return self._context_store().move(
            slug, self._context_path(slug, source), self._context_path(slug, target),
            expected_etag=expected_etag,
        )

    def trash_resource(self, subject_ref: str, *, path: str,
                       expected_etag: str) -> dict:
        slug = self._context_subject(subject_ref, write=True)
        self._require_type_roles(self.repository.project(slug).types)
        return self._context_store().trash(
            slug, self._context_path(slug, path), expected_etag=expected_etag,
        )

    def restore_resource(self, subject_ref: str, *, collection: str,
                         trash_id: str) -> dict:
        slug = self._context_subject(subject_ref, write=True)
        self._require_type_roles(self.repository.project(slug).types)
        if collection not in {"notes", "resources", "product", "design", "adr",
                              "research", "runbook", "reference"}:
            raise ValueError("unsupported Project Resource collection")
        return self._context_store().restore(slug, collection, trash_id)

    def search_resources(self, query: str, *, project: str | None = None,
                         tag: str | None = None, limit: int = 20) -> dict:
        if not isinstance(query, str) or not query.strip() or len(query) > 2000 \
                or any(ord(char) < 32 for char in query):
            raise ValueError("query must contain 1..2000 characters without control characters")
        if type(limit) is not int or not 1 <= limit <= 100:
            raise ValueError("limit must be an integer between 1 and 100")
        visible = (
            set(self.visible_projects()) if self.visible_projects is not None
            else {row.slug for row in self.repository.projects()}
        )
        if project is not None:
            self._authorize(project, "read")
            self.repository.project(project)
            visible &= {project}
        if tag is not None:
            visible = {
                slug for slug in visible
                if tag in self.repository.project(slug).tags
            }
        if self.resource_search is None:
            raise RuntimeError("Project Resource search is not configured")
        hits = self.resource_search.find(query.strip(), projects=sorted(visible), limit=limit)
        return {"query": query.strip(), "mode": "semantic", "hits": hits, "count": len(hits)}

    def ingest_resource_adr(self, *, project: str, markdown: str) -> dict:
        frontmatter = self._adr_frontmatter(markdown)
        identifier = frontmatter.get("id")
        if not identifier:
            raise ValueError("ADR frontmatter requires id/title/status")
        statement = self._adr_y_statement(markdown)
        entry = (
            f"- ADR {identifier} [{frontmatter.get('status', '?')}] "
            f"{frontmatter.get('title', '')}"
            + (f" — {statement}" if statement else "")
        )
        subject = f"project://{project}"
        destination = "resources/memory/memory.md"
        try:
            current = self.read_resource(
                subject, ref=f"{subject}/context/{destination}",
                byte_budget=1_048_576,
            )
        except FileNotFoundError:
            body = "## ADRs(从 repo 吸收)\n" + entry
        else:
            if entry in str(current.get("content") or ""):
                return {
                    "ref": f"{subject}/context/{destination}", "project": project,
                    "adr": identifier, "title": frontmatter.get("title"),
                    "deduped": True, "appended_bytes": 0,
                }
            body = entry
        result = self.append_resource(subject, destination=destination, body=body)
        return {
            **result, "project": project, "adr": identifier,
            "title": frontmatter.get("title"), "deduped": False,
        }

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

    def _authorize(self, slug: str, action: str) -> None:
        if self.access_authorize is not None:
            self.access_authorize(slug, action)

    def _require_type_roles(self, types: list[str]) -> dict:
        if not types:
            return {
                "types": [], "required_roles": [],
                "unresolved_types": [], "complete": True,
            }
        if self.type_role_resolver is None:
            raise RuntimeError("Project Type Role resolver is unavailable")
        result = self.type_role_resolver(list(types))
        unresolved = list(result.get("unresolved_types") or [])
        if unresolved or not result.get("complete"):
            names = ", ".join(unresolved) or "unknown"
            raise ValueError(f"Project Type Role unresolved: {names}")
        return result

    def _require_promotion_type_roles(self, promotion_id: str) -> None:
        value = self._knowledge().get(promotion_id, include_draft=False)
        promotion = dict(value.get("promotion") or {})
        slug = str(promotion.get("project") or "")
        if not slug:
            raise RuntimeError("knowledge promotion does not identify its Project")
        self._require_type_roles(self.repository.project(slug).types)

    @staticmethod
    def _task_resource(slug: str, ref: str) -> tuple[str, str] | None:
        prefix = f"project://{slug}/work/tasks/"
        value = str(ref)
        if not value.startswith(prefix):
            if value.startswith("project://") and "/work/tasks/" in value:
                raise PermissionError("resource ref belongs to another Project")
            return None
        tail = value[len(prefix):]
        if "/context/" not in tail:
            raise ValueError("Task Resource ref requires a context document")
        task_id, path = tail.split("/context/", 1)
        if not task_id or not path:
            raise ValueError("Task Resource ref is incomplete")
        return task_id, unquote(path)

    @staticmethod
    def _adr_frontmatter(markdown: str) -> dict[str, str]:
        match = re.match(r"\s*---\n(.*?)\n---", str(markdown or ""), re.S)
        found: dict[str, str] = {}
        if not match:
            return found
        for line in match.group(1).splitlines():
            item = re.match(r'\s*([A-Za-z_]+):\s*"?([^"\n]+?)"?\s*$', line)
            if item and item.group(1) in {"id", "title", "status", "date"}:
                found[item.group(1)] = item.group(2).strip()
        return found

    @staticmethod
    def _adr_y_statement(markdown: str) -> str:
        match = re.search(
            r"^>\s*\*\*Y-statement[^*]*\*\*\s*[:：]?\s*(.+)$",
            str(markdown or ""), re.M,
        )
        return match.group(1).strip().rstrip("。").strip()[:300] if match else ""

    @staticmethod
    def _context_path(slug: str, ref: str) -> str:
        prefix = f"project://{slug}/context/"
        value = str(ref)
        if value.startswith(prefix):
            return unquote(value[len(prefix):])
        if "://" in value:
            raise PermissionError("context ref belongs to another subject")
        return value.strip("/")


__all__ = ["ProjectApplication", "utc_now"]
