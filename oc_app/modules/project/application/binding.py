"""Issue immutable manifests and verify local Project binding receipts."""

from __future__ import annotations

import hashlib
import json
import re
import secrets
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Protocol

from ..domain.binding import ProjectBindingManifest, ProjectBindingReceipt, ProjectBindingTicket
from ..domain.entities import Project
from .ports import ProjectRepository


ALLOWED_PATHS = [".oc/project.json", ".git/info/exclude", ".oc/project"]


def canonical_digest(value: object) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":")).encode()).hexdigest()


def project_payload(project: object) -> dict:
    return project.model_dump(mode="json", exclude_none=True)  # type: ignore[attr-defined]


def project_cache_body(payload: dict) -> str:
    value = dict(payload)
    value["_source"] = "oc-app://project-api"
    value["_note"] = "Disposable OC Client cache; identity is .oc/project."
    return json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n"


def _parse(stamp: str) -> datetime:
    return datetime.fromisoformat(stamp.removesuffix("Z") + ("+00:00" if stamp.endswith("Z") else ""))


class ProjectBindingRepository(Protocol):
    def put_ticket(self, ticket: ProjectBindingTicket) -> None: ...
    def ticket_by_hash(self, ticket_hash: str, owner_ref: str) -> ProjectBindingTicket: ...
    def update_ticket(self, ticket: ProjectBindingTicket, *, expected_state: str) -> None: ...
    def has_applied_receipt(self, *, project_ref: str, machine_ref: str,
                            root_fingerprint: str) -> bool: ...
    def revoke_applied_receipts(self, *, project_ref: str, machine_ref: str,
                                root_fingerprint: str, revoked_at: str,
                                revoked_by: str, reason: str,
                                exclude_ticket_id: str | None = None) -> int: ...


@dataclass(slots=True)
class ProjectBindingApplication:
    project_repository: ProjectRepository
    binding_repository: ProjectBindingRepository
    actor_ref: Callable[[], str]
    clock: Callable[[], str]
    authorize_project: Callable[[str, str], None] | None = None
    on_project_created: Callable[[Project], None] | None = None

    @staticmethod
    def validate_intent(*, root_fingerprint: str, machine_ref: str,
                        target_id: str, expected_state_digest: str,
                        request_digest: str,
                        workflow_ref: str | None = None) -> None:
        """Validate inspected local identity before any Project write occurs."""
        digest = re.compile(r"^[a-f0-9]{64}$")
        if not digest.fullmatch(str(root_fingerprint)):
            raise ValueError("root_fingerprint must come from `oc project inspect`")
        if not re.fullmatch(r"machine://[a-z0-9][a-z0-9._-]*", str(machine_ref)):
            raise ValueError("machine_ref must come from the installed OC Client")
        if not re.fullmatch(r"[a-z0-9][a-z0-9._-]*", str(target_id)):
            raise ValueError("target_id must name an installed Agent target")
        if not digest.fullmatch(str(expected_state_digest)):
            raise ValueError("expected_state_digest must come from `oc project inspect`")
        if not digest.fullmatch(str(request_digest)):
            raise ValueError("request_digest must identify the confirmed create review")
        if workflow_ref is not None and len(str(workflow_ref)) > 300:
            raise ValueError("workflow_ref is too long")

    def issue(self, *, project_slug: str, root_fingerprint: str, machine_ref: str,
              target_id: str, expected_state_digest: str, request_digest: str,
              workflow_ref: str | None = None) -> dict:
        self.validate_intent(
            root_fingerprint=root_fingerprint, machine_ref=machine_ref,
            target_id=target_id, expected_state_digest=expected_state_digest,
            request_digest=request_digest, workflow_ref=workflow_ref,
        )
        project = self.project_repository.project(project_slug)
        return self._issue(
            project=project, operation="bind", root_fingerprint=root_fingerprint,
            machine_ref=machine_ref, target_id=target_id,
            expected_state_digest=expected_state_digest,
            request_digest=request_digest, workflow_ref=workflow_ref,
        )

    def issue_create(self, *, project: Project, root_fingerprint: str,
                     machine_ref: str, target_id: str,
                     expected_state_digest: str, request_digest: str,
                     workflow_ref: str | None = None) -> dict:
        try:
            self.project_repository.project(project.slug)
        except KeyError:
            pass
        else:
            raise ValueError(f"Project {project.slug!r} already exists")
        return self._issue(
            project=project, operation="create",
            root_fingerprint=root_fingerprint, machine_ref=machine_ref,
            target_id=target_id, expected_state_digest=expected_state_digest,
            request_digest=request_digest, workflow_ref=workflow_ref,
        )

    def _issue(self, *, project: Project, operation: str,
               root_fingerprint: str, machine_ref: str, target_id: str,
               expected_state_digest: str, request_digest: str,
               workflow_ref: str | None = None) -> dict:
        self.validate_intent(
            root_fingerprint=root_fingerprint, machine_ref=machine_ref,
            target_id=target_id, expected_state_digest=expected_state_digest,
            request_digest=request_digest, workflow_ref=workflow_ref,
        )
        owner = self.actor_ref()
        principal_id = owner.removeprefix("principal://")
        if self.authorize_project is not None:
            if operation != "create":
                self.authorize_project(project.slug, "update")
        elif owner != project.owner_ref and principal_id not in set(project.members or ()):
            raise PermissionError(f"project://{project.slug}")
        raw_ticket = secrets.token_hex(32)
        ticket_id = f"pbt_{secrets.token_hex(16)}"
        stamp = self.clock()
        expires = (_parse(stamp) + timedelta(minutes=10)).isoformat().replace("+00:00", "Z")
        payload = project_payload(project)
        unsigned = {
            "schema_version": "oc.project-binding.manifest/1", "operation": operation,
            "ticket_id": ticket_id,
            "request_digest": request_digest, "workflow_ref": workflow_ref,
            "project_ref": f"project://{project.slug}", "project_slug": project.slug,
            "project_revision": project.revision, "project_payload": payload,
            "project_payload_digest": canonical_digest(payload),
            "project_cache_body": project_cache_body(payload),
            "root_fingerprint": root_fingerprint, "machine_ref": machine_ref,
            "target_id": target_id, "allowed_relative_paths": ALLOWED_PATHS,
            "expected_state_digest": expected_state_digest, "principal_ref": owner,
            "expires_at": expires,
        }
        manifest = ProjectBindingManifest.model_validate(
            {**unsigned, "manifest_digest": canonical_digest(unsigned)}
        )
        row = ProjectBindingTicket(
            ticket_id=ticket_id, ticket_hash=hashlib.sha256(raw_ticket.encode()).hexdigest(),
            owner_ref=owner, manifest=manifest, created_at=stamp, updated_at=stamp,
        )
        self.binding_repository.put_ticket(row)
        return {"ticket": raw_ticket, "ticket_id": ticket_id, "expires_at": expires,
                "project_ref": manifest.project_ref,
                "project_payload_digest": manifest.project_payload_digest}

    def manifest(self, *, ticket: str) -> dict:
        owner = self.actor_ref()
        row = self.binding_repository.ticket_by_hash(hashlib.sha256(ticket.encode()).hexdigest(), owner)
        if row.state == "applied":
            return {"state": "applied", "manifest": row.manifest.model_dump(mode="json"),
                    "receipt": row.receipt}
        if row.state == "revoked":
            raise PermissionError("binding ticket was revoked")
        if row.state == "expired":
            raise PermissionError("binding ticket expired")
        if _parse(self.clock()) > _parse(row.manifest.expires_at):
            expired = row.model_copy(update={"state": "expired", "updated_at": self.clock()})
            self.binding_repository.update_ticket(expired, expected_state="issued")
            raise PermissionError("binding ticket expired")
        return {"state": "issued", "manifest": row.manifest.model_dump(mode="json")}

    def receipt(self, *, ticket: str, receipt: dict) -> dict:
        owner = self.actor_ref()
        row = self.binding_repository.ticket_by_hash(hashlib.sha256(ticket.encode()).hexdigest(), owner)
        if row.state == "applied":
            if canonical_digest(row.receipt) != canonical_digest(receipt):
                raise RuntimeError("binding ticket was already consumed with a different receipt")
            return dict(row.receipt or {})
        if row.state == "revoked":
            raise PermissionError("binding ticket was revoked")
        if row.state == "expired":
            raise PermissionError("binding ticket expired")
        expected = row.manifest
        validated = ProjectBindingReceipt.model_validate(receipt)
        normalized = validated.model_dump(mode="json", by_alias=True)
        checks = {
            "schema": "oc.project-binding.receipt/1", "state": "applied",
            "ticket_id": expected.ticket_id, "manifest_digest": expected.manifest_digest,
            "request_digest": expected.request_digest, "project_ref": expected.project_ref,
            "project_payload_digest": expected.project_payload_digest,
            "root_fingerprint": expected.root_fingerprint,
            "machine_ref": expected.machine_ref, "target_id": expected.target_id,
            "expected_state_digest": expected.expected_state_digest,
        }
        if any(normalized.get(name) != value for name, value in checks.items()):
            raise ValueError("binding receipt does not match its immutable manifest")
        unsigned = {key: value for key, value in normalized.items() if key != "receipt_digest"}
        if canonical_digest(unsigned) != validated.receipt_digest:
            raise ValueError("binding receipt digest is invalid")
        expected_files = {
            ".oc/project.json": hashlib.sha256(expected.project_cache_body.encode()).hexdigest(),
            ".oc/project": hashlib.sha256(f"{expected.project_slug}\n".encode()).hexdigest(),
        }
        if any(validated.files.get(path) != value for path, value in expected_files.items()):
            raise ValueError("binding receipt file digests do not match the Project payload")
        if expected.operation == "create":
            candidate = Project.model_validate(expected.project_payload)
            try:
                current = self.project_repository.project(candidate.slug)
            except KeyError:
                self.project_repository.put(candidate, expected_revision=None)
            else:
                if project_payload(current) != project_payload(candidate):
                    raise RuntimeError(
                        "Project identity changed before its required binding completed"
                    )
            if self.on_project_created is not None:
                self.on_project_created(candidate)
        applied = row.model_copy(update={"state": "applied", "receipt": normalized,
                                         "updated_at": self.clock()})
        self.binding_repository.update_ticket(applied, expected_state="issued")
        # One Machine/root pair can belong to only one active Project binding.
        # Rebinding is explicit and leaves the previous receipt as revoked audit
        # evidence instead of allowing an old local anchor to reactivate it.
        self.binding_repository.revoke_applied_receipts(
            project_ref="", machine_ref=expected.machine_ref,
            root_fingerprint=expected.root_fingerprint, revoked_at=self.clock(),
            revoked_by=owner, reason="superseded by a newer Project binding",
            exclude_ticket_id=expected.ticket_id,
        )
        return normalized


__all__ = ["ALLOWED_PATHS", "ProjectBindingApplication", "canonical_digest", "project_cache_body", "project_payload"]
