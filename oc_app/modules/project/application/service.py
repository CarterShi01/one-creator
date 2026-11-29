"""Concrete ProjectAPI implementation assembled with explicit ports."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any
from urllib.parse import unquote
from oc_app.platform.change_emission import emit_change
from oc_app.platform.resource_changes import ChangePublisher
from oc_app.platform.owner_change_projection import ChangeRecorder, owner_actor, owner_mutation_scope, record_owner_change
from oc_app.platform.change_operations import OperationEvidenceError

from . import commands
from .change_projection import project_projection
from .ports import ProjectRepository
from ..domain import ProjectDomainError


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


@dataclass(slots=True)
class ProjectApplication:
    repository: ProjectRepository
    clock: Callable[[], str] = utc_now
    context_storage: Any | None = None
    resource_search: Any | None = None
    context_authorize: Callable[[str, bool], None] | None = None
    knowledge: Any | None = None
    access_authorize: Callable[[str, str], None] | None = None
    authorize_create: Callable[[], None] | None = None
    visible_projects: Callable[[], set[str]] | None = None
    actor_ref: Callable[[], str] | None = None
    on_project_created: Callable[[Any], None] | None = None
    type_role_resolver: Callable[[list[str]], dict] | None = None
    changes: ChangePublisher | None = None
    record_change: ChangeRecorder | None = None

    def navigation_snapshot(self) -> dict:
        from .navigation import navigation_snapshot
        return navigation_snapshot(self)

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
        self._require_projection_boundary()
        before, candidate = commands.prepare_project_change(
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
        with owner_mutation_scope(actor=lambda: owner_actor(self.actor_ref), path=f"projects/{slug}/project.json"):
            result = commands.persist_project(
                self.repository, candidate=candidate,
                expected_revision=expected_revision,
            )
            result["type_roles"] = type_roles["required_roles"]
            if expected_revision is None and self.on_project_created is not None:
                try:
                    self.on_project_created(self.repository.project(slug))
                except Exception as error:
                    emit_change(self.changes, "project", f"project://{slug}", outcome=result)
                    self._record_metadata(before, candidate)
                    raise OperationEvidenceError(
                        "Project committed but its access projection did not finish; do not blindly recreate it"
                    ) from error
            emit_change(self.changes, "project", f"project://{slug}", outcome=result)
            self._record_metadata(before, candidate)
        return result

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
        self._require_projection_boundary()
        with owner_mutation_scope(actor=lambda: owner_actor(self.actor_ref), path=f"projects/{slug}/project.json"):
            result, before, after = commands.transition_project_change(
                self.repository,
                slug=slug,
                expected_revision=expected_revision,
                to=to,
                now=self.clock(),
            )
            emit_change(self.changes, "project", f"project://{slug}", outcome=result)
            self._record_metadata(before, after)
        return result

    def _require_projection_boundary(self) -> None:
        if self.record_change is not None and getattr(self.repository, "connection", None) is not None:
            raise ValueError("Project change recording requires the owning commit boundary, not a borrowed transaction")

    def _record_metadata(self, before, after) -> None:
        if self.record_change is None or project_projection(before) == project_projection(after):
            return
        try:
            record_owner_change(
                self.record_change, actor=owner_actor(self.actor_ref),
                path=f"projects/{after.slug}/project.json", resource_ref=f"project://{after.slug}",
                before=project_projection(before), after=project_projection(after),
                before_version={"revision": before.revision} if before is not None else None,
                after_version={"revision": after.revision},
                idempotency_key=f"project:{after.slug}:{after.revision}",
                intent=f"{'新建' if before is None else '更新'}项目「{after.title}」",
            )
        except OperationEvidenceError:
            raise
        except Exception as error:
            raise OperationEvidenceError("Project committed but its metadata history is incomplete") from error

    # The page's lifecycle buttons: the same transition the Agent Tools use.
    def pause_project(self, *, slug: str, expected_revision: int) -> dict:
        return self.transition_project(slug=slug, expected_revision=expected_revision, to="paused")

    def resume_project(self, *, slug: str, expected_revision: int) -> dict:
        return self.transition_project(slug=slug, expected_revision=expected_revision, to="active")

    def archive_project(self, *, slug: str, expected_revision: int) -> dict:
        return self.transition_project(slug=slug, expected_revision=expected_revision, to="archived")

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

    def list_resources(self, subject_ref: str, *, path: str = "", limit: int = 200) -> dict:
        slug = self._resource_subject(subject_ref, write=False)
        listing = self._resource_store().list(slug, self._resource_path(slug, path), limit=limit)
        writable = self.repository.project(slug).status != "archived"
        return {**listing, "writable": writable, "entries": [
            {**entry, "editable": writable} for entry in listing.get("entries", [])]}

    def read_resource(self, subject_ref: str, *, ref: str,
                      byte_budget: int = 262_144,
                      tail_bytes: int = 0) -> dict:
        if type(byte_budget) is not int or not 0 <= byte_budget <= 1_048_576:
            raise ProjectDomainError("byte_budget must be an integer between 0 and 1048576")
        if type(tail_bytes) is not int or not 0 <= tail_bytes <= 1_048_576:
            raise ProjectDomainError("tail_bytes must be an integer between 0 and 1048576")
        if tail_bytes > byte_budget:
            raise ProjectDomainError("tail_bytes must not exceed byte_budget")
        slug = self._resource_subject(subject_ref, write=False)
        value = self._resource_store().read(
            slug, self._resource_path(slug, ref),
            byte_budget=1_048_576 if tail_bytes else byte_budget,
        )
        return self._tail_resource_view(value, tail_bytes) if tail_bytes else value

    def read_resource_version(self, subject_ref: str, *, ref: str,
                              expected_etag: str | None = None,
                              byte_budget: int = 262_144) -> dict:
        slug = self._resource_subject(subject_ref, write=False)
        return self._resource_store().read_version(
            slug, self._resource_path(slug, ref),
            expected_etag=expected_etag, byte_budget=byte_budget)

    def read_resource_bytes(self, subject_ref: str, *, ref: str,
                            byte_budget: int = 2_097_152) -> dict:
        slug = self._resource_subject(subject_ref, write=False)
        return self._resource_store().read_bytes(
            slug, self._resource_path(slug, ref), byte_budget=byte_budget)

    def export_resource_tree(self, subject_ref: str, *, max_file_bytes: int = 8_388_608,
                             max_entries: int = 100_000,
                             max_total_bytes: int = 1_073_741_824) -> dict:
        slug = self._resource_subject(subject_ref, write=False)
        return self._resource_store().export_tree(
            slug, max_file_bytes=max_file_bytes, max_entries=max_entries, max_total_bytes=max_total_bytes)

    def import_resource_metadata(self, subject_ref: str, *, resources: dict, source: dict,
                                 expected_revisions: dict[str, int] | None = None) -> dict:
        slug = self._resource_subject(subject_ref, write=True)
        self._require_type_roles(self.repository.project(slug).types)
        result = self._resource_store().import_metadata(
            slug, resources=resources, source=source, expected_revisions=expected_revisions)
        emit_change(self.changes, "project", f"project://{slug}", outcome=result)
        return result

    def restore_resource_history(self, subject_ref: str, *, entry_id: str) -> dict:
        self._resource_subject(subject_ref, write=False)
        slug = self._resource_subject(subject_ref, write=True)
        self._require_type_roles(self.repository.project(slug).types)
        result = self._resource_store().restore_history(slug, entry_id)
        if result["changed"]:
            emit_change(self.changes, "project", f"project://{slug}", outcome=result)
        return result

    def type_role_impacts(self, role_keys: tuple[str, ...], *, limit: int = 128) -> dict:
        if (not isinstance(role_keys, tuple) or len(role_keys) > 1000
                or any(not isinstance(key, str) or not key or len(key) > 512
                       or any(ord(char) < 32 for char in key) for key in role_keys)):
            raise ValueError("role_keys must be a tuple of at most 1000 readable Role keys")
        if type(limit) is not int or not 1 <= limit <= 1000:
            raise ValueError("limit must be an integer between 1 and 1000")
        wanted = set(role_keys)
        if not wanted:
            return {"project_types": [], "complete": True, "truncated": False, "omissions": []}
        visible = self.visible_projects() if self.visible_projects is not None else None
        impacts, permission_limited, truncated = [], False, False
        for project in sorted(self.repository.projects(), key=lambda row: row.slug):
            if visible is not None and project.slug not in visible:
                permission_limited = True
                continue
            try:
                current = self.get_project(project.slug)
            except PermissionError:
                permission_limited = True
                continue
            for role in sorted(wanted.intersection(current["types"])):
                if len(impacts) == limit:
                    truncated = True
                    continue
                impacts.append({"ref": f"project://{current['slug']}", "role": role,
                                "version": {"revision": current["revision"]}})
        omissions = []
        if permission_limited:
            omissions.append({"owner": "project", "reason": "permission_limited"})
        if truncated:
            omissions.append({"owner": "project", "reason": "entry_budget"})
        return {"project_types": impacts, "complete": not permission_limited and not truncated,
                "truncated": truncated, "omissions": omissions}

    def context_candidates(self, subject_ref: str, *, query: str = "", limit: int = 32) -> dict:
        slug = self._resource_subject(subject_ref, write=False)
        project = self.repository.project(slug)
        result = self._resource_store().candidates(slug, query=query, limit=limit)
        raw_description = project.description.encode("utf-8")
        description = raw_description[:4096].decode("utf-8", errors="ignore")
        return {**result, "subject": {
            "ref": f"project://{slug}", "name": project.title,
            "description": description, "description_truncated": len(raw_description) > 4096,
            "parent": project.parent,
        }}

    def read_resource_metadata(self, subject_ref: str, *, ref: str) -> dict:
        slug = self._resource_subject(subject_ref, write=False)
        return self._resource_store().metadata(slug, self._resource_path(slug, ref))

    def update_resource_metadata(self, subject_ref: str, *, ref: str,
                                 expected_revision: int, **changes: object) -> dict:
        slug = self._resource_subject(subject_ref, write=True)
        self._require_type_roles(self.repository.project(slug).types)
        result = self._resource_store().update_metadata(
            slug, self._resource_path(slug, ref, write=True), expected_revision=expected_revision,
            changes=dict(changes))
        emit_change(self.changes, "project", f"project://{slug}", outcome=result)
        return result

    def resource_recovery_status(self, subject_ref: str) -> dict:
        slug = self._resource_subject(subject_ref, write=False)
        return self._resource_store().recovery_status(slug)

    def repair_resource_mutation(self, subject_ref: str, *, recovery_id: str) -> dict:
        slug = self._resource_subject(subject_ref, write=True)
        self._require_type_roles(self.repository.project(slug).types)
        result = self._resource_store().repair_metadata(slug, recovery_id)
        emit_change(self.changes, "project", f"project://{slug}", outcome=result)
        return result

    def preview_resource_layout_migration(self, subject_ref: str) -> dict:
        slug = self._resource_subject(subject_ref, write=False)
        return self._resource_store().preview_layout_migration(slug)

    def apply_resource_layout_migration(self, subject_ref: str, *, plan: dict) -> dict:
        slug = self._resource_subject(subject_ref, write=True)
        self._require_type_roles(self.repository.project(slug).types)
        result = self._resource_store().apply_layout_migration(slug, plan)
        emit_change(self.changes, "project", f"project://{slug}", outcome=result)
        return result

    @staticmethod
    def _tail_resource_view(value: dict, tail_bytes: int) -> dict:
        text_file = value.get("kind") == "file" and value.get("encoding") == "utf-8"
        if ((value.get("kind") != "document" and not text_file)
                or not isinstance(value.get("content"), str)):
            raise ProjectDomainError("tail_bytes is supported only for text documents")
        if value.get("truncated"):
            raise ProjectDomainError("Project Resource exceeds the maximum tail-read size")
        raw = value["content"].encode("utf-8")
        start = max(0, len(raw) - tail_bytes)
        content = raw[start:].decode("utf-8", errors="ignore")
        start = len(raw) - len(content.encode("utf-8"))
        return {
            **value,
            "content": content,
            "content_bytes": len(content.encode("utf-8")),
            "truncated": start > 0,
            "view": {
                "mode": "tail",
                "start_byte": start,
                "end_byte": len(raw),
            },
        }

    def write_resource(self, subject_ref: str, *, ref: str, body: str,
                       expected_etag: str | None = None) -> dict:
        slug = self._resource_subject(subject_ref, write=True)
        self._require_type_roles(self.repository.project(slug).types)
        result = self._resource_store().write(
            slug, self._resource_path(slug, ref, write=True), body, expected_etag=expected_etag)
        emit_change(self.changes, "project", f"project://{slug}", outcome=result)
        return result

    def upload_resource(self, subject_ref: str, *, ref: str, content: str,
                        encoding: str = "base64",
                        expected_etag: str | None = None) -> dict:
        slug = self._resource_subject(subject_ref, write=True)
        self._require_type_roles(self.repository.project(slug).types)
        result = self._resource_store().upload(
            slug, self._resource_path(slug, ref, write=True), content, encoding=encoding,
            expected_etag=expected_etag,
        )
        emit_change(self.changes, "project", f"project://{slug}", outcome=result)
        return result

    def append_resource(self, subject_ref: str, *, destination: str, body: str,
                        title: str | None = None,
                        expected_etag: str | None = None) -> dict:
        slug = self._resource_subject(subject_ref, write=True)
        self._require_type_roles(self.repository.project(slug).types)
        result = self._resource_store().append(
            slug, self._resource_path(slug, destination, write=True), body, title=title,
            expected_etag=expected_etag)
        emit_change(self.changes, "project", f"project://{slug}", outcome=result)
        return result

    # All public relative paths use the same owner authorization and Type gates.
    def mkdir_resource(self, subject_ref: str, *, path: str) -> dict:
        slug = self._resource_subject(subject_ref, write=True)
        self._require_type_roles(self.repository.project(slug).types)
        result = self._resource_store().mkdir(slug, self._editable_path(slug, path))
        emit_change(self.changes, "project", f"project://{slug}", outcome=result)
        return result

    def move_resource(self, subject_ref: str, *, source: str, target: str,
                      expected_etag: str) -> dict:
        slug = self._resource_subject(subject_ref, write=True)
        self._require_type_roles(self.repository.project(slug).types)
        result = self._resource_store().move(
            slug, self._editable_path(slug, source), self._editable_path(slug, target),
            expected_etag=expected_etag,
        )
        emit_change(self.changes, "project", f"project://{slug}", outcome=result)
        return result

    def trash_resource(self, subject_ref: str, *, path: str,
                       expected_etag: str) -> dict:
        """Delete a page or folder; it is found again in the space history."""
        slug = self._resource_subject(subject_ref, write=True)
        self._require_type_roles(self.repository.project(slug).types)
        result = self._resource_store().trash(
            slug, self._editable_path(slug, path), expected_etag=expected_etag,
        )
        emit_change(self.changes, "project", f"project://{slug}", outcome=result)
        return result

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

    def _resource_subject(self, subject_ref: str, *, write: bool) -> str:
        value = str(subject_ref)
        if not value.startswith("project://"):
            raise ValueError("a Project Resource subject_ref must be a project:// ref")
        slug = value.removeprefix("project://")
        self._authorize(slug, "update" if write else "read")
        project = self.repository.project(slug)
        if self.context_authorize is not None:
            self.context_authorize(slug, write)
        if write and project.status == "archived":
            raise PermissionError(f"an archived Project is read-only: project://{slug}")
        return slug

    def _resource_store(self):
        if self.context_storage is None:
            raise RuntimeError("Project Resource storage is not configured")
        return self.context_storage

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
    def _resource_path(slug: str, ref: str, *, write: bool = False) -> str:
        """One canonical path; only explicit old Space paths translate documents/.

        Accepted: a path inside the Project (``notes/a.md``), the space path
        (``projects/<slug>/notes/a.md``; curated documents live under
        ``documents/<genre>/``) and the ``project://<slug>/context/`` ref.
        """
        value = str(ref)
        prefix = f"project://{slug}/context/"
        if value.startswith(prefix):
            return unquote(value[len(prefix):]).strip("/")
        if "://" in value:
            raise PermissionError("Project Resource ref belongs to another subject")
        value = value.strip("/")
        if value.startswith("projects/"):
            owner, _, value = value.removeprefix("projects/").partition("/")
            if owner != slug:
                raise PermissionError("Project Resource path belongs to another Project")
            head, _, tail = value.partition("/")
            if head == "documents" and tail.partition("/")[0] in {
                    "product", "design", "adr", "research", "runbook", "reference"}:
                if write:
                    raise ValueError("legacy Space document paths are read-only aliases; write the canonical Project ref")
                value = tail
        return value

    def _editable_path(self, slug: str, ref: str) -> str:
        return self._resource_path(slug, ref, write=True)


__all__ = ["ProjectApplication", "utc_now"]
