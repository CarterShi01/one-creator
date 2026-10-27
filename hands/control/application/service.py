"""Authorized Omnigent inventory and Host identity links."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json

from ..domain import (
    RuntimeBindingConflict, RuntimeHostLink, RuntimeProviderError,
    require_permission,
)
from .ports import HandsInventoryProvider, HandsRepository
from hands.adapters import public_catalog


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


@dataclass(frozen=True, slots=True)
class HandsActor:
    principal_id: str
    founder: bool = False
    allowed_projects: tuple[str, ...] = ()
    permissions: frozenset[str] = frozenset()


@dataclass(slots=True)
class HandsApplication:
    """Thin control plane; Omnigent owns Agents, Hosts, Harnesses and Sessions."""

    provider: HandsInventoryProvider
    actor: Callable[[], HandsActor]
    repository: HandsRepository | None = None
    clock: Callable[[], str] = _now
    machine_exists: Callable[[str], bool] | None = None
    audit: Callable[[dict], object] | None = None
    session_access: Callable[[HandsActor, object, str], bool] | None = None
    machine_enrolled: Callable[[str, str], bool] | None = None

    @staticmethod
    def _owner_ref(actor: HandsActor) -> str:
        return actor.principal_id if actor.principal_id.startswith("principal://") else (
            f"principal://{actor.principal_id}"
        )

    def _repository(self) -> HandsRepository:
        if self.repository is None:
            raise RuntimeError("runtime Host-link repository is not configured")
        return self.repository

    def _authorize_inventory(self) -> None:
        require_permission(self.actor().permissions, "runtime.infrastructure")

    def _failure(self, error: RuntimeProviderError, *, data=None) -> dict:
        return {
            "provider": self.provider.name,
            "availability": error.availability,
            "observed_at": None,
            "data": [] if data is None else data,
            "error": {"code": error.code, "message": str(error)},
        }

    def capabilities(self) -> dict:
        self._authorize_inventory()
        try:
            result = self.provider.capabilities().as_dict()
            result["ownership"] = {
                "agent": "omnigent", "host": "omnigent", "harness": "omnigent",
                "session": "omnigent", "task_binding": "oc-app",
            }
            return result
        except RuntimeProviderError as error:
            return self._failure(error, data={})

    def agent_adapters(self) -> dict:
        """Deployment-owned support, available even when Provider inventory is down."""
        self._authorize_inventory()
        return {"schema": "oc.agent-adapters/1", "adapters": public_catalog()}

    def hosts(self) -> dict:
        self._authorize_inventory()
        try:
            values = self.provider.list_hosts()
            observed = values[0].observed_at if values else self.provider.capabilities().observed_at
            owned = self._owned_host_refs(self.actor())
            return {
                "provider": self.provider.name, "availability": "available",
                "observed_at": observed,
                "data": [item.as_dict() for item in values if item.ref in owned],
            }
        except RuntimeProviderError as error:
            return self._failure(error)

    def onboarding(self) -> dict:
        """Task-free readiness under OC's configured Provider credential.

        Only Omnigent can attest Host/harness readiness. OC install receipts
        stay on the machine; account credential activity is not a heartbeat.
        """
        self._authorize_inventory()
        inventory = self.hosts()
        links = self._repository().host_links(self._owner_ref(self.actor()))
        by_host = {link.provider_host_ref: link for link in links
                   if link.provider == self.provider.name}
        hosts = []
        for host in inventory["data"]:
            link = by_host.get(host["ref"])
            readiness = host.get("harness_readiness") or {}
            # A configured harness from an older Provider response does not
            # prove executable/auth readiness. Preserve it as unknown.
            names = sorted(set(readiness) | set(host.get("configured_harnesses") or ()))
            checks = []
            for name in names:
                value = readiness.get(name)
                state = ("ready" if value is True else
                         value if value in ("binary-missing", "needs-auth", "version-too-low")
                         else "unknown")
                checks.append({"harness": name, "state": state,
                               "usable": host.get("online") is True and state == "ready"})
            hosts.append({"ref": host["ref"], "name": host.get("name"),
                          "online": host.get("online"), "status": host["status"],
                          "observed_at": host["observed_at"],
                          "machine_ref": link.machine_ref if link else None,
                          "checks": checks})
        return {"schema_version": "oc.runtime-onboarding/1",
                "inventory_scope": "oc_configured_provider",
                "availability": inventory["availability"],
                "observed_at": inventory["observed_at"],
                "owner_ref": self._owner_ref(self.actor()),
                "hosts": hosts,
                **({"error": inventory["error"]} if "error" in inventory else {})}

    def agents(self) -> dict:
        self._authorize_inventory()
        try:
            values = self.provider.list_agents()
            observed = values[0].observed_at if values else self.provider.capabilities().observed_at
            return {
                "provider": self.provider.name, "availability": "available",
                "observed_at": observed, "data": [item.as_dict() for item in values],
            }
        except RuntimeProviderError as error:
            return self._failure(error)

    def host(self, ref: str) -> dict:
        self._authorize_inventory()
        if str(ref) not in self._owned_host_refs(self.actor()):
            raise PermissionError("runtime Host is not linked to the current principal")
        try:
            return self.provider.get_host(ref).as_dict()
        except RuntimeProviderError as error:
            return self._failure(error, data={})

    def harnesses(self, host_ref: str | None = None) -> dict:
        self._authorize_inventory()
        if host_ref is not None and str(host_ref) not in self._owned_host_refs(self.actor()):
            raise PermissionError("runtime Host is not linked to the current principal")
        try:
            values = self.provider.list_harnesses(host_ref)
            observed = values[0].observed_at if values else self.provider.capabilities().observed_at
            return {
                "provider": self.provider.name, "availability": "available",
                "observed_at": observed, "data": [item.as_dict() for item in values],
            }
        except RuntimeProviderError as error:
            return self._failure(error)

    def sessions(self, *, limit: int = 100, cursor: str | None = None,
                 include_archived: bool = False, kind: str = "any",
                 provider_project_ref: str | None = None) -> dict:
        from ..domain import RuntimeSessionQuery

        self._authorize_inventory()
        query = RuntimeSessionQuery(
            limit=limit, cursor=cursor, include_archived=include_archived,
            kind=kind, provider_project_ref=provider_project_ref,  # type: ignore[arg-type]
        )
        try:
            values, next_cursor = self.provider.list_sessions(query)
            observed = values[0].observed_at if values else self.provider.capabilities().observed_at
            actor = self.actor()
            visible = [value for value in values if self._session_allowed(actor, value, "read")]
            return {
                "provider": self.provider.name, "availability": "available",
                "observed_at": observed, "data": [item.as_dict() for item in visible],
                "next_cursor": next_cursor,
            }
        except RuntimeProviderError as error:
            return {**self._failure(error), "next_cursor": None}

    def session(self, ref: str) -> dict:
        self._authorize_inventory()
        try:
            value = self.provider.get_session(ref)
            self._require_session(value, "read")
            return value.as_dict()
        except RuntimeProviderError as error:
            return self._failure(error, data={})

    def _authorize_workbench(self) -> HandsActor:
        actor = self.actor()
        require_permission(actor.permissions, "runtime.workbench")
        return actor

    def _audit_command(self, action: str, ref: str, *, command_ref: str | None = None) -> None:
        if self.audit is None:
            return
        actor = self.actor()
        self.audit({
            "action": action,
            "actor": actor.principal_id,
            "target_ref": f"session://{self.provider.name}/{ref}",
            "command_ref": command_ref,
            "timestamp": self.clock(),
        })

    @staticmethod
    def _command_digest(idempotency_key: str) -> str:
        key = str(idempotency_key or "").strip()
        if not key or len(key) > 256:
            raise ValueError("execution command idempotency_key is invalid")
        return hashlib.sha256(key.encode("utf-8")).hexdigest()

    @staticmethod
    def _control_ack(value: object) -> dict:
        row = value if isinstance(value, dict) else {}
        return {
            "queued": row.get("queued") is True,
            **({"item_ref": str(row["item_id"])} if isinstance(row.get("item_id"), str) else {}),
        }

    def session_progress(self, ref: str, *, after: str | None = None,
                         limit: int = 20) -> dict:
        self._authorize_workbench()
        session = self.provider.get_session(ref)
        self._require_session(session, "read")
        items, next_cursor = self.provider.get_session_items(ref, after=after, limit=limit)
        usage = self.provider.get_session_usage(ref)
        # Progress is a request-scoped window, not a transcript export.  Keep
        # the aggregate text budget stable even when every Provider item is at
        # its individual maximum.  Metadata is retained after the budget is
        # exhausted so pagination and item identity remain truthful.
        text_budget = 32 * 1024
        bounded_items = []
        truncated = False
        for item in items:
            row = item.as_dict()
            raw_text = row.get("text")
            if isinstance(raw_text, str):
                encoded = raw_text.encode("utf-8")
                if len(encoded) > text_budget:
                    row["text"] = encoded[:text_budget].decode("utf-8", errors="ignore")
                    truncated = True
                    text_budget = 0
                else:
                    text_budget -= len(encoded)
            bounded_items.append(row)
        return {
            "schema_version": "oc.runtime-session-progress/1",
            "session": session.as_dict(),
            "items": bounded_items,
            "next_cursor": next_cursor,
            "usage": usage.as_dict(),
            "text_truncated": truncated,
            "observed_at": self.clock(),
        }

    def pending_elicitations(self, ref: str) -> dict:
        self._authorize_workbench()
        self._require_session(self.provider.get_session(ref), "read")
        rows = self.provider.get_pending_elicitations(ref)
        return {
            "schema_version": "oc.runtime-session-elicitations/1",
            "session_ref": ref, "elicitations": [row.as_dict() for row in rows],
            "observed_at": self.clock(),
        }

    def send_session_message(self, ref: str, message: str, *, idempotency_key: str,
                             interrupt: bool = False) -> dict:
        self._authorize_workbench()
        self._require_session(self.provider.get_session(ref), "execute")
        body = str(message or "").strip()
        if not body or len(body.encode("utf-8")) > 65_536:
            raise ValueError("execution command message is invalid")
        delivery_key = self._command_digest(idempotency_key)
        result = self.provider.send_session_message(
            ref, body, delivery_key=delivery_key, interrupt=bool(interrupt),
        )
        self._audit_command("send_message", ref, command_ref=delivery_key)
        return {
            "schema_version": "oc.runtime-session-command/1", "session_ref": ref,
            "action": "send_message", "result": self._control_ack(result),
            "delivery_state": str(result.get("delivery_state") or "unknown"),
            "observed_at": self.clock(),
        }

    def answer_elicitation(self, ref: str, elicitation_ref: str, *, action: str,
                           content: dict | None = None) -> dict:
        self._authorize_workbench()
        self._require_session(self.provider.get_session(ref), "approve")
        selected_action = str(action or "").strip().lower()
        if selected_action not in {"accept", "decline", "cancel"}:
            raise ValueError("elicitation action must be accept, decline, or cancel")
        if content is not None:
            if not isinstance(content, dict):
                raise ValueError("elicitation content must be a structured object")
            try:
                encoded = json.dumps(
                    content, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                ).encode("utf-8")
            except (TypeError, ValueError) as error:
                raise ValueError("elicitation content must be JSON-compatible") from error
            if len(encoded) > 16_384:
                raise ValueError("elicitation content exceeds the 16 KiB bound")
        pending = {row.ref for row in self.provider.get_pending_elicitations(ref)}
        if elicitation_ref not in pending:
            raise RuntimeError("elicitation is no longer pending for this Session")
        result = self.provider.resolve_elicitation(
            ref, elicitation_ref, action=selected_action, content=content,
        )
        self._audit_command(
            "answer_elicitation", ref, command_ref=str(elicitation_ref),
        )
        return {
            "schema_version": "oc.runtime-session-command/1", "session_ref": ref,
            "elicitation_ref": elicitation_ref, "action": "answer_elicitation",
            "result": self._control_ack(result), "observed_at": self.clock(),
        }

    def interrupt_session(self, ref: str) -> dict:
        self._authorize_workbench()
        self._require_session(self.provider.get_session(ref), "execute")
        result = self.provider.interrupt_session(ref)
        self._audit_command("interrupt", ref)
        return {
            "schema_version": "oc.runtime-session-command/1", "session_ref": ref,
            "action": "interrupt", "result": self._control_ack(result),
            "observed_at": self.clock(),
        }

    def stop_session(self, ref: str) -> dict:
        self._authorize_workbench()
        self._require_session(self.provider.get_session(ref), "execute")
        result = self.provider.stop_session(ref)
        self._audit_command("stop", ref)
        return {
            "schema_version": "oc.runtime-session-command/1", "session_ref": ref,
            "action": "stop", "result": self._control_ack(result),
            "observed_at": self.clock(),
        }

    def set_session_archived(self, ref: str, archived: bool = True) -> dict:
        self._authorize_workbench()
        current = self.provider.get_session(ref)
        self._require_session(current, "update")
        if current.archived is bool(archived):
            return {"changed": False, "session": current.as_dict()}
        updated = self.provider.set_session_archived(ref, bool(archived))
        self._audit_command("archive" if archived else "unarchive", ref)
        return {"changed": True, "session": updated.as_dict()}

    def set_session_collaboration_mode(self, ref: str, mode: str) -> dict:
        self._authorize_workbench()
        selected = str(mode or "").strip().lower()
        if selected not in {"default", "plan"}:
            raise ValueError("collaboration mode must be default or plan")
        current = self.provider.get_session(ref)
        self._require_session(current, "update")
        if current.harness != "codex-native":
            raise RuntimeError("collaboration mode applies only to codex-native Sessions")
        if current.collaboration_mode == selected:
            return {"changed": False, "session": current.as_dict()}
        updated = self.provider.set_session_collaboration_mode(ref, selected)
        self._audit_command("set_collaboration_mode", ref, command_ref=selected)
        return {"changed": True, "session": updated.as_dict()}

    def host_links(self) -> dict:
        actor = self.actor()
        require_permission(actor.permissions, "runtime.infrastructure")
        rows = self._repository().host_links(self._owner_ref(actor))
        return {"count": len(rows), "data": [row.model_dump(mode="json") for row in rows]}

    def _owned_host_refs(self, actor: HandsActor) -> frozenset[str]:
        if self.repository is None:
            return frozenset()
        return frozenset(
            row.provider_host_ref
            for row in self._repository().host_links(self._owner_ref(actor))
            if row.provider == self.provider.name
        )

    def _session_allowed(self, actor: HandsActor, session: object,
                         action: str = "read") -> bool:
        if self.session_access is not None:
            return bool(self.session_access(actor, session, action))
        host_ref = str(getattr(session, "host_ref", "") or "")
        return bool(host_ref and host_ref in self._owned_host_refs(actor))

    def _require_session(self, session: object, action: str = "read") -> None:
        if not self._session_allowed(self.actor(), session, action):
            raise PermissionError("runtime Session is outside the current principal scope")

    def link_host(self, provider_host_ref: str, machine_ref: str, *,
                  expected_revision: int | None = None) -> dict:
        actor = self.actor()
        require_permission(actor.permissions, "runtime.infrastructure")
        owner = self._owner_ref(actor)
        repository = self._repository()
        if self.machine_exists is not None or self.machine_enrolled is not None:
            declared = self.machine_exists is not None and self.machine_exists(machine_ref)
            enrolled = self.machine_enrolled is not None and self.machine_enrolled(owner, machine_ref)
            if not (declared or enrolled):
                raise ValueError("machine_ref is not a declared or owner-enrolled OC Machine")
        self.provider.get_host(provider_host_ref)
        existing = repository.host_link(owner, self.provider.name, provider_host_ref)
        if existing is None:
            if expected_revision is not None:
                raise RuntimeBindingConflict(
                    "runtime Host link does not exist at expected revision"
                )
            link = RuntimeHostLink(
                owner_ref=owner, provider=self.provider.name,
                provider_host_ref=provider_host_ref, machine_ref=machine_ref,
                paired_by=owner, created_at=self.clock(),
            )
            repository.put_host_link(link)
            return {"created": True, "link": link.model_dump(mode="json")}
        if existing.machine_ref == machine_ref:
            return {"created": False, "link": existing.model_dump(mode="json")}
        if expected_revision != existing.revision:
            raise RuntimeBindingConflict(
                "repairing a Host link requires its expected revision"
            )
        repaired = existing.model_copy(update={
            "machine_ref": machine_ref, "paired_by": owner,
            "revision": existing.revision + 1,
        })
        repository.update_host_link(repaired, expected_revision=existing.revision)
        return {
            "created": False, "repaired": True,
            "link": repaired.model_dump(mode="json"),
        }


__all__ = ["HandsActor", "HandsApplication"]
