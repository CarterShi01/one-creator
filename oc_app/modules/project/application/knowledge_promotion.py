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
    promotion_decision, promotion_target, provenance_body,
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

class KnowledgePromotionConflict(RuntimeError):
    pass

class KnowledgePromotionApplyIncomplete(RuntimeError):
    committed = True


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
    target_metadata_reader: Callable[[str, str], dict] | None = None
    record_curation: Callable[..., dict] | None = None

    def propose(
        self, *, project: str, task_id: str, path: str, title: str,
        body: str, source_refs: list[str], idempotency_key: str,
        genre: str = "", source_policy: str = "affair",
        expected_target_etag: str | None = None,
    ) -> dict:
        slug = self._project(project, write=True)
        task = self.work.get_task(str(task_id))
        if source_policy not in {"affair", "explicit-task"}:
            raise ValueError("source_policy must be affair or explicit-task")
        if source_policy == "affair":
            if task.get("project") is None:
                raise ValueError("default knowledge promotion requires a Task that belongs to a Project")
            if task["project"] != slug:
                raise KeyError(task_id)
            if task.get("status") == "archived":
                raise PermissionError("use explicit-task to retain an archived result")
            if (task.get("dag") or {}).get("role") != "root":
                raise PermissionError("automatic Project knowledge proposals must originate from the unique Root Task")
        if not isinstance(body, str) or not body.strip() or len(body.encode("utf-8")) > 262_144:
            raise ValueError("knowledge draft must be non-empty text within 262144 UTF-8 bytes")
        key = str(idempotency_key or "").strip()
        if not key or len(key) > 256:
            raise ValueError("idempotency_key is required and must be at most 256 characters")
        existing = self.repository.by_key(slug, str(task["id"]), key)
        if existing is not None:
            if (existing.genre != genre or existing.path != str(path).strip("/")
                    or (existing.draft_body is not None and existing.draft_body != body)):
                raise KnowledgePromotionConflict("idempotency key names a different knowledge proposal")
            return self._result(existing, deduped=True, ensure_message=True)
        selected_title = str(title or "").strip()
        if not selected_title:
            raise ValueError("knowledge promotion title is required")
        decision = promotion_decision(
            task_id=str(task["id"]), genre=str(genre), path=str(path),
            source_refs=source_refs,
        )
        target = promotion_target(project=slug, genre=str(genre), path=decision["path"])
        task_ref = str(task["ref"])
        source_versions = {}
        for source_ref in decision["source_refs"]:
            source = self.work.read_context(task_ref, ref=source_ref)
            if not str(source.get("content") or "").strip():
                raise ValueError(f"knowledge promotion source is empty: {source_ref}")
            if source.get("truncated"):
                raise ValueError("knowledge promotion source exceeds the reviewed read budget")
            etag = source.get("etag")
            if not isinstance(etag, str) or not etag:
                raise RuntimeError("knowledge promotion source has no version evidence")
            source_versions[source_ref] = etag
        promotion_id = f"kpr_{secrets.token_hex(16)}"
        decision.update(source_policy=source_policy, source_versions=source_versions,
                        source_state=task["status"],
                        draft_digest=hashlib.sha256(body.encode("utf-8")).hexdigest())
        stamp = self.clock()
        value = KnowledgePromotion(
            promotion_id=promotion_id, project=slug, task_id=str(task["id"]),
            task_ref=task_ref, idempotency_key=key,
            genre=str(genre), path=str(path).strip("/"), title=selected_title,
            draft_ref=f"project-knowledge://{promotion_id}/draft", draft_body=body,
            source_refs=tuple(decision["source_refs"]),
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
            if adopted.policy.get("draft_digest") != decision["draft_digest"] or adopted.target_ref != value.target_ref:
                raise KnowledgePromotionConflict("idempotency key names a different knowledge proposal")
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
            "promotions": [row.model_dump(mode="json", exclude={"draft_body"}) for row in rows],
            "next_cursor": next_cursor or None,
        }

    def get(self, promotion_id: str, *, include_draft: bool = False) -> dict:
        value = self._promotion(promotion_id, write=False)
        result = self._result(value, deduped=False, ensure_message=False)
        if include_draft:
            result["draft"] = (
                {"ref": value.draft_ref, "content": value.draft_body,
                 "etag": hashlib.sha256(value.draft_body.encode("utf-8")).hexdigest(), "truncated": False}
                if value.draft_body is not None
                else self.work.read_context(value.task_ref, ref=value.draft_ref)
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
        requested = str(decision or "").strip().lower()
        if (value.state == "applied" and requested == "approve"
                and int(expected_revision) in {value.revision, value.revision - 1}):
            self._ensure_curation(value)
            self._resolve_message(value)
            return self._result(value, deduped=True, ensure_message=False)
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
            if self.target_metadata_reader is None or self.record_curation is None:
                raise RuntimeError("Project curation metadata ports are unavailable")
            if value.target_location != "project-resource":
                # Only rows written before 2026-11 can carry the retired Git target.
                raise RuntimeError("the Project Git document target was removed; propose again")
            source_versions = value.policy.get("source_versions")
            if not isinstance(source_versions, dict) or set(source_versions) != set(value.source_refs):
                raise KnowledgePromotionConflict("legacy proposal lacks exact source versions; propose again")
            for ref, expected in source_versions.items():
                source = self.work.read_context(value.task_ref, ref=ref)
                if source.get("etag") != expected:
                    raise KnowledgePromotionConflict("source_changed: " + ref)
            content = self._application_body(value)
            written = self._write_project_resource(value, content)
            changes.update({
                "state": "applied",
                "receipt": {
                    "schema_version": "oc.project-knowledge-receipt/1",
                    "promotion_id": value.promotion_id,
                    "target_ref": value.target_ref,
                    "document_digest": hashlib.sha256(content.encode()).hexdigest(),
                    "applied_by": actor.principal_id, "applied_at": stamp,
                    "location": "project-resource",
                    "target_etag": written["etag"],
                    "source_versions": source_versions,
                },
            })
        updated = KnowledgePromotion.model_validate(value.model_copy(update=changes).model_dump())
        try:
            self.repository.update(updated, expected_revision=value.revision)
        except RuntimeError as error:
            if action == "approve":
                raise KnowledgePromotionApplyIncomplete(
                    "Project content was written but its promotion receipt did not commit; read the proposal and target before retrying"
                ) from error
            raise
        emit_change(self.changes, "project", f"project://{value.project}")
        if action == "approve":
            self._ensure_curation(updated)
        self._resolve_message(updated)
        return self._result(updated, deduped=False, ensure_message=False)

    def _write_project_resource(self, value: KnowledgePromotion, content: str) -> dict:
        path = f"{value.genre}/{value.path}" if value.genre else value.path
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
            return existing
        if existing is not None and value.expected_target_etag is None:
            raise RuntimeError(
                "Project document already exists; propose again with its expected_target_etag"
            )
        return self.project_context.write(
            value.project, path, content,
            expected_etag=value.expected_target_etag,
        )

    def _ensure_curation(self, value: KnowledgePromotion) -> None:
        if self.target_metadata_reader is None or self.record_curation is None:
            raise RuntimeError("Project curation metadata ports are unavailable")
        path = f"{value.genre}/{value.path}" if value.genre else value.path
        receipt_ref = f"project-knowledge://{value.promotion_id}"
        try:
            metadata = self.target_metadata_reader(value.project, path)
            etag = (value.receipt or {}).get("target_etag") or (value.receipt or {}).get("document_digest")
            annotated = metadata.get("curation") or {}
            if (annotated.get("receipt_ref") == receipt_ref
                    and str(annotated.get("etag") or "").removeprefix("sha256:") == str(etag or "").removeprefix("sha256:")):
                return
            current = self.project_context.read(value.project, path, byte_budget=0)
            if str(current.get("etag") or "").removeprefix("sha256:") != str(etag or "").removeprefix("sha256:"):
                raise KnowledgePromotionConflict("target changed after promotion; the old receipt cannot curate new bytes")
            self.record_curation(
                value.project, path, receipt_ref=receipt_ref, etag=current["etag"],
                expected_revision=metadata["revision"],
                doc_type=value.genre or metadata.get("doc_type"),
                provenance={"kind": "work_result", "source_refs": list(value.source_refs),
                            "source_etag": value.policy.get("source_versions", {}).get(
                                value.task_ref + "/context/findings.md")},
            )
        except (ValueError, KeyError, PermissionError, RuntimeError) as error:
            raise KnowledgePromotionApplyIncomplete(
                "Project content and promotion receipt committed but their curation annotation is incomplete; read the target and retry the same decision"
            ) from error

    def _application_body(self, value: KnowledgePromotion) -> str:
        draft = (
            {"content": value.draft_body, "truncated": False}
            if value.draft_body is not None
            else self.work.read_context(value.task_ref, ref=value.draft_ref)
        )
        if draft.get("truncated"):
            raise RuntimeError("knowledge promotion draft exceeds the application read budget")
        text = str(draft.get("content") or "")
        expected = value.policy.get("draft_digest")
        if expected is not None and hashlib.sha256(text.encode("utf-8")).hexdigest() != expected:
            raise KnowledgePromotionConflict("reviewed knowledge draft changed")
        return provenance_body(
            body=text, promotion_id=value.promotion_id,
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
                delivery = self.messages.pending(value.model_dump(mode="json", exclude={"draft_body"}))
            except Exception as error:
                delivery = {"ok": False, "error": str(error)}
        return {
            "ok": True, "deduped": deduped,
            "promotion": value.model_dump(mode="json", exclude={"draft_body"}), "message_delivery": delivery,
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
