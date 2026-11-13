"""Task findings to curated Project knowledge application workflow."""

from __future__ import annotations

import hashlib
import secrets
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol
from oc_app.platform.change_emission import emit_change
from oc_app.platform.resource_changes import ChangePublisher

from ..domain.knowledge_promotion import KnowledgePromotion
from ..policies.knowledge_promotion import (
    application_manifest, promotion_decision, provenance_body,
)


class KnowledgePromotionRepository(Protocol):
    def get(self, promotion_id: str) -> KnowledgePromotion | None: ...
    def by_key(self, project: str, task_id: str,
               idempotency_key: str) -> KnowledgePromotion | None: ...
    def put(self, value: KnowledgePromotion) -> None: ...
    def list(self, project: str, *, state: str = "", task_id: str = "",
             cursor: str = "", limit: int = 50) -> tuple[list[KnowledgePromotion], str]: ...
    def update(self, value: KnowledgePromotion, *, expected_revision: int) -> None: ...


class KnowledgePromotionMessages(Protocol):
    def pending(self, promotion: dict) -> dict: ...
    def resolve(self, promotion: dict) -> dict: ...


@dataclass(frozen=True, slots=True)
class ProjectKnowledgeActor:
    principal_id: str
    founder: bool = False
    allowed_projects: tuple[str, ...] = ()


@dataclass(slots=True)
class ProjectKnowledgeApplication:
    repository: KnowledgePromotionRepository
    projects: Any
    project_context: Any
    work: Any
    actor: Callable[[], ProjectKnowledgeActor]
    clock: Callable[[], str]
    authorize: Callable[[str, bool], None] | None = None
    decision_authorize: Callable[[str], None] | None = None
    messages: KnowledgePromotionMessages | None = None
    changes: ChangePublisher | None = None

    def propose(
        self, *, project: str, task_id: str, genre: str, path: str, title: str,
        body: str, source_refs: list[str], idempotency_key: str,
        expected_target_etag: str | None = None,
    ) -> dict:
        slug = self._project(project, write=True)
        task = self.work.get_task(str(task_id))
        if task.get("project") is None:
            raise ValueError("knowledge promotion requires a Task that belongs to a Project")
        if task["project"] != slug:
            raise KeyError(task_id)
        if task.get("status") == "archived":
            raise PermissionError("an archived Task cannot create a knowledge proposal")
        key = str(idempotency_key or "").strip()
        if not key or len(key) > 256:
            raise ValueError("idempotency_key is required and must be at most 256 characters")
        existing = self.repository.by_key(slug, str(task["id"]), key)
        if existing is not None:
            return self._result(existing, deduped=True, ensure_message=True)
        if (task.get("dag") or {}).get("role") != "root":
            raise PermissionError(
                "Project knowledge proposals must originate from the unique Root Task"
            )
        selected_title = str(title or "").strip()
        if not selected_title:
            raise ValueError("knowledge promotion title is required")
        target = self.project_context.resolve(slug, str(genre), str(path))
        decision = promotion_decision(
            task_id=str(task["id"]), genre=str(genre), path=str(path),
            source_refs=source_refs, target=target,
        )
        task_ref = str(task["ref"])
        for source_ref in decision["source_refs"]:
            source = self.work.read_context(task_ref, ref=source_ref)
            if not str(source.get("content") or "").strip():
                raise ValueError(f"knowledge promotion source is empty: {source_ref}")
        promotion_id = f"kpr_{secrets.token_hex(16)}"
        draft = self.work.write_context(
            task_ref, ref=f"promotions/{promotion_id}.md", body=str(body),
        )
        stamp = self.clock()
        value = KnowledgePromotion(
            promotion_id=promotion_id, project=slug, task_id=str(task["id"]),
            task_ref=task_ref, idempotency_key=key,
            genre=str(genre), path=str(path).strip("/"), title=selected_title,
            draft_ref=str(draft["ref"]), source_refs=tuple(decision["source_refs"]),
            target_ref=str(target["ref"]), target_location=str(target["location"]),
            target=dict(target), expected_target_etag=expected_target_etag,
            policy=decision, requested_by=self.actor().principal_id,
            created_at=stamp, updated_at=stamp,
        )
        try:
            self.repository.put(value)
        except RuntimeError:
            adopted = self.repository.by_key(slug, str(task["id"]), key)
            if adopted is None:
                raise
            return self._result(adopted, deduped=True, ensure_message=True)
        emit_change(self.changes, "project", f"project://{slug}")
        return self._result(value, deduped=False, ensure_message=True)

    def list(self, *, project: str, state: str = "", task_id: str = "",
             cursor: str = "", limit: int = 50) -> dict:
        slug = self._project(project, write=False)
        selected_state = str(state or "").strip().lower()
        if selected_state and selected_state not in {"pending", "rejected", "approved", "applied"}:
            raise ValueError("unknown knowledge promotion state")
        selected_task = str(task_id or "").strip()
        if selected_task and not selected_task.isdigit():
            raise ValueError("task_id must be an integer Task id")
        rows, next_cursor = self.repository.list(
            slug, state=selected_state, task_id=selected_task,
            cursor=str(cursor or ""), limit=limit,
        )
        return {
            "project": slug, "count": len(rows),
            "promotions": [row.model_dump(mode="json") for row in rows],
            "next_cursor": next_cursor or None,
        }

    def get(self, promotion_id: str, *, include_draft: bool = False) -> dict:
        value = self._promotion(promotion_id, write=False)
        result = self._result(value, deduped=False, ensure_message=False)
        if include_draft:
            result["draft"] = self.work.read_context(
                value.task_ref, ref=value.draft_ref,
            )
            if value.state in {"approved", "applied"}:
                result["application_body"] = self._application_body(value)
        return result

    def decide(self, promotion_id: str, *, decision: str, expected_revision: int,
               note: str = "") -> dict:
        value = self._promotion(promotion_id, write=True)
        actor = self.actor()
        if self.decision_authorize is not None:
            self.decision_authorize(value.project)
        elif not actor.founder:
            raise PermissionError("knowledge promotion decisions are founder-only")
        if value.revision != int(expected_revision):
            raise RuntimeError("knowledge promotion revision conflict")
        if value.state != "pending":
            raise RuntimeError("knowledge promotion is no longer pending")
        action = str(decision or "").strip().lower()
        if action not in {"approve", "reject"}:
            raise ValueError("decision must be approve or reject")
        stamp = self.clock()
        changes: dict[str, object] = {
            "state": "rejected" if action == "reject" else "approved",
            "revision": value.revision + 1, "updated_at": stamp,
            "decided_by": actor.principal_id, "decided_at": stamp,
            "decision_note": str(note or "").strip() or None,
        }
        if action == "approve":
            content = self._application_body(value)
            if value.target_location == "project-resource":
                self._write_project_resource(value, content)
                changes.update({
                    "state": "applied",
                    "receipt": {
                        "schema_version": "oc.project-knowledge-receipt/1",
                        "promotion_id": value.promotion_id,
                        "target_ref": value.target_ref,
                        "document_digest": hashlib.sha256(content.encode()).hexdigest(),
                        "applied_by": actor.principal_id, "applied_at": stamp,
                        "location": "project-resource",
                    },
                })
            else:
                changes["application_manifest"] = application_manifest(
                    promotion_id=value.promotion_id, project=value.project,
                    target=value.target, content=content, source_refs=value.source_refs,
                )
        updated = KnowledgePromotion.model_validate(value.model_copy(update=changes).model_dump())
        self.repository.update(updated, expected_revision=value.revision)
        emit_change(self.changes, "project", f"project://{value.project}")
        self._resolve_message(updated)
        return self._result(updated, deduped=False, ensure_message=False)

    def record_receipt(self, promotion_id: str, *, receipt: dict,
                       expected_revision: int) -> dict:
        value = self._promotion(promotion_id, write=True)
        if value.state != "approved" or value.target_location != "project-git":
            raise RuntimeError("only an approved Project Git promotion accepts a receipt")
        if value.revision != int(expected_revision):
            raise RuntimeError("knowledge promotion revision conflict")
        manifest = dict(value.application_manifest or {})
        document = dict(receipt or {})
        checks = {
            "schema_version": "oc.project-knowledge-receipt/1",
            "promotion_id": value.promotion_id,
            "manifest_digest": manifest.get("manifest_digest"),
            "target_ref": value.target_ref,
            "document_digest": manifest.get("document_digest"),
        }
        if any(document.get(name) != expected for name, expected in checks.items()):
            raise ValueError("knowledge promotion receipt does not match its manifest")
        commit = str(document.get("commit") or "").strip()
        if not commit or len(commit) > 128:
            raise ValueError("knowledge promotion receipt requires a Git commit")
        stamp = self.clock()
        normalized = {**document, "applied_at": str(document.get("applied_at") or stamp)}
        updated = KnowledgePromotion.model_validate(value.model_copy(update={
            "state": "applied", "receipt": normalized,
            "revision": value.revision + 1, "updated_at": stamp,
        }).model_dump())
        self.repository.update(updated, expected_revision=value.revision)
        emit_change(self.changes, "project", f"project://{value.project}")
        return self._result(updated, deduped=False, ensure_message=False)

    def _write_project_resource(self, value: KnowledgePromotion, content: str) -> None:
        path = f"{value.genre}/{value.path}"
        existing = None
        try:
            existing = self.project_context.read(
                value.project, path,
                byte_budget=max(262_144, len(content.encode("utf-8")) + 1),
            )
        except FileNotFoundError:
            pass
        if existing is not None and str(existing.get("content") or "") == content:
            # Recover a crash after the durable Resource write but before ObjectDB
            # state advanced. Provenance makes an exact match promotion-specific.
            return
        if existing is not None and value.expected_target_etag is None:
            raise RuntimeError(
                "Project document already exists; propose again with its expected_target_etag"
            )
        self.project_context.write(
            value.project, path, content,
            expected_etag=value.expected_target_etag,
        )

    def _application_body(self, value: KnowledgePromotion) -> str:
        draft = self.work.read_context(value.task_ref, ref=value.draft_ref)
        if draft.get("truncated"):
            raise RuntimeError("knowledge promotion draft exceeds the application read budget")
        return provenance_body(
            body=str(draft.get("content") or ""), promotion_id=value.promotion_id,
            task_ref=value.task_ref, source_refs=value.source_refs,
        )

    def _promotion(self, promotion_id: str, *, write: bool) -> KnowledgePromotion:
        value = self.repository.get(str(promotion_id or "").strip())
        if value is None:
            raise KeyError(promotion_id)
        self._project(value.project, write=write)
        return value

    def _project(self, project: str, *, write: bool) -> str:
        slug = str(project or "").removeprefix("project://").strip()
        if not slug or "/" in slug:
            raise ValueError("project is invalid")
        current = self.projects.project(slug)
        status = (getattr(current, "status", None)
                  if not isinstance(current, dict) else current.get("status"))
        if write and status == "archived":
            raise PermissionError(f"archived Project is read-only: project://{slug}")
        if self.authorize is not None:
            self.authorize(slug, write)
        return slug

    def _result(self, value: KnowledgePromotion, *, deduped: bool,
                ensure_message: bool) -> dict:
        delivery = None
        if ensure_message and value.state == "pending" and self.messages is not None:
            try:
                delivery = self.messages.pending(value.model_dump(mode="json"))
            except Exception as error:
                delivery = {"ok": False, "error": str(error)}
        return {
            "ok": True, "deduped": deduped,
            "promotion": value.model_dump(mode="json"), "message_delivery": delivery,
        }

    def _resolve_message(self, value: KnowledgePromotion) -> None:
        if self.messages is not None:
            try:
                self.messages.resolve(value.model_dump(mode="json"))
            except KeyError:
                # The Project-owned decision is authoritative. A previously
                # unavailable delivery projection must not roll it back.
                pass


__all__ = [
    "KnowledgePromotionMessages", "KnowledgePromotionRepository", "ProjectKnowledgeActor",
    "ProjectKnowledgeApplication",
]
