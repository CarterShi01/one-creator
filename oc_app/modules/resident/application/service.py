"""Provider-neutral Resident capability aggregation and ref routing."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime
import math
import re

from ..domain import (
    CONNECTION_STATES, PROVIDER_STATES, RUN_STATES, parse_ref,
)
from .ports import ResidentProviderRegistration


def _cursor_offset(cursor: str | None) -> int:
    if cursor in (None, ""):
        return 0
    try:
        offset = int(str(cursor))
    except (TypeError, ValueError) as error:
        raise ValueError("invalid Resident cursor") from error
    if offset < 0:
        raise ValueError("invalid Resident cursor")
    return offset


def _idempotency_key(value: str) -> str:
    key = str(value or "").strip()
    if len(key.encode("utf-8")) > 256 or any(ord(char) < 32 for char in key):
        raise ValueError("invalid Resident idempotency key")
    return key


def _required_idempotency_key(value: str) -> str:
    key = _idempotency_key(value)
    if not key:
        raise ValueError("Resident idempotency_key is required")
    return key


def _timestamp(value: str) -> str:
    timestamp = str(value or "").strip()
    if not timestamp or len(timestamp) > 64 or any(ord(char) < 32 for char in timestamp):
        raise ValueError("invalid Resident observed_at")
    try:
        parsed = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            raise ValueError("missing timezone")
    except ValueError as error:
        raise ValueError("invalid Resident observed_at") from error
    return timestamp


def _digest(value: str) -> str:
    digest = str(value or "").strip().lower()
    if not re.fullmatch(r"[a-f0-9]{64}", digest):
        raise ValueError("Resident evidence_digest must be SHA-256 hex")
    return digest


def _offers(values: list[str]) -> list[str]:
    if not isinstance(values, list) or len(values) > 100:
        raise ValueError("invalid Resident offers")
    result = sorted({str(value or "").strip() for value in values})
    if any(not re.fullmatch(r"[a-z][a-z0-9.-]{0,127}", value) for value in result):
        raise ValueError("invalid Resident offer")
    return result


def _ref_belongs(value: str, provider: str, scheme: str) -> None:
    provider_id, = parse_ref(provider, expected="resident-provider")
    parts = parse_ref(value, expected=scheme)
    if parts[0] != provider_id:
        raise PermissionError("Resident ref belongs to another Provider")


_SECRET_FIELDS = frozenset({
    "authorization", "cookie", "credential", "credentials", "password",
    "secret", "token", "access_token", "refresh_token", "api_key", "apikey",
})


def _reject_secrets(value: object) -> None:
    if isinstance(value, dict):
        for key, nested in value.items():
            normalized = str(key).strip().lower().replace("-", "_")
            if normalized in _SECRET_FIELDS:
                raise ValueError("Resident reports cannot contain credential fields")
            _reject_secrets(nested)
    elif isinstance(value, list):
        for nested in value:
            _reject_secrets(nested)


def _closed_fields(value: dict, allowed: frozenset[str], label: str) -> None:
    unknown = set(value) - allowed
    if unknown:
        raise ValueError(f"unknown Resident {label} fields: {', '.join(sorted(unknown))}")


def _failure(provider_ref: str, error: object) -> dict:
    if isinstance(error, dict):
        detail = error.get("error") if isinstance(error.get("error"), dict) else error
        code = str(detail.get("code") or "resident-provider-unavailable")
    else:
        code = str(getattr(error, "code", "resident-provider-unavailable"))
    return {"provider_ref": provider_ref, "ok": False, "error": {"code": code}}


@dataclass(slots=True)
class ResidentApplication:
    registrations: tuple[ResidentProviderRegistration, ...]
    clock: Callable[[], str]
    reports: object | None
    reporter: Callable[[], str]
    result_ref_authorize: Callable[[str], None] | None

    def __init__(self, registrations: Iterable[ResidentProviderRegistration],
                 *, clock: Callable[[], str], reports=None,
                 reporter: Callable[[], str] | None = None,
                 result_ref_authorize: Callable[[str], None] | None = None) -> None:
        values = tuple(registrations)
        refs = [item.descriptor.provider_ref for item in values]
        if len(refs) != len(set(refs)):
            raise ValueError("duplicate Resident provider ref")
        self.registrations = values
        self.clock = clock
        self.reports = reports
        self.reporter = reporter or (lambda: "")
        self.result_ref_authorize = result_ref_authorize

    def _report_repository(self):
        if self.reports is None:
            raise RuntimeError("Resident Agent Reported ledger is not configured")
        return self.reports

    async def _require_reported(self, provider_ref: str) -> ResidentProviderRegistration:
        provider_id, = parse_ref(provider_ref, expected="resident-provider")
        registration = self._registration(provider_id)
        descriptor = await registration.descriptor.describe()
        if descriptor.get("control_mode") != "agent-reported":
            raise ValueError("managed Resident Provider rejects host-owned object reports")
        return registration

    def _append_report(self, *, kind: str, provider_ref: str, target_ref: str,
                       sequence: int, state: str, observed_at: str, payload: dict,
                       idempotency_key: str) -> dict:
        principal = str(self.reporter() or "").strip()
        if not principal:
            raise PermissionError("Resident report requires an authenticated principal")
        result = self._report_repository().append(
            kind=kind, provider_ref=provider_ref, target_ref=target_ref,
            sequence=sequence, state=state, observed_at=_timestamp(observed_at),
            payload=payload, principal_id=principal,
            idempotency_key=_required_idempotency_key(idempotency_key),
            created_at=self.clock(),
        )
        report = result["report"]
        return {
            "ok": True, "created": result["created"],
            "receipt": {
                "kind": kind, "target_ref": target_ref, "sequence": sequence,
                "payload_digest": report["payload_digest"],
            },
        }

    def _registration(self, provider_id: str) -> ResidentProviderRegistration:
        ref = f"resident-provider://{provider_id}"
        for item in self.registrations:
            if item.descriptor.provider_ref == ref:
                return item
        raise KeyError("Resident provider not found")

    def _automation(self, ref: str):
        provider_id, external_id = parse_ref(ref, expected="resident-automation")
        backend = self._registration(provider_id).automations
        if backend is None:
            raise ValueError("resident-action-unsupported")
        return backend, external_id

    def _run(self, ref: str):
        provider_id, external_id, run_external_id = parse_ref(
            ref, expected="resident-run",
        )
        backend = self._registration(provider_id).automations
        if backend is None:
            raise ValueError("resident-action-unsupported")
        return backend, external_id, run_external_id

    def _connection(self, ref: str):
        provider_id, external_id = parse_ref(ref, expected="resident-connection")
        backend = self._registration(provider_id).connections
        if backend is None:
            raise ValueError("resident-action-unsupported")
        return backend, external_id

    async def list_providers(self, state: str = "", offer: str = "") -> dict:
        items, sources = [], []
        for registration in self.registrations:
            ref = registration.descriptor.provider_ref
            try:
                row = dict(await registration.descriptor.describe())
                row.setdefault("observed_at", self.clock())
            except Exception as error:
                sources.append(_failure(ref, error))
                continue
            sources.append({"provider_ref": ref, "ok": True})
            if state and row.get("state") != state:
                continue
            if offer and offer not in set(row.get("offers") or ()):
                continue
            items.append(row)
        return {
            "ok": True, "schema": "oc.resident-providers/1",
            "observed_at": self.clock(), "providers": items,
            "sources": sources, "partial": any(not row["ok"] for row in sources),
        }

    async def get_provider(self, provider_ref: str) -> dict:
        provider_id, = parse_ref(provider_ref, expected="resident-provider")
        registration = self._registration(provider_id)
        row = dict(await registration.descriptor.describe())
        row.setdefault("observed_at", self.clock())
        return {"ok": True, "provider": row}

    async def list_automations(self, state: str = "", provider_ref: str = "",
                               limit: int = 100, cursor: str | None = None) -> dict:
        selected = None
        if provider_ref:
            provider_id, = parse_ref(provider_ref, expected="resident-provider")
            selected = self._registration(provider_id)
        registrations = (selected,) if selected is not None else self.registrations
        items, sources = [], []
        for registration in registrations:
            backend = registration.automations
            if backend is None:
                continue
            try:
                result = await backend.list_definitions()
                if result.get("ok") is False:
                    sources.append(_failure(backend.provider_ref, result))
                    continue
                for row in result.get("automations") or ():
                    value = dict(row)
                    value.setdefault("observed_at", self.clock())
                    items.append(value)
                sources.append({"provider_ref": backend.provider_ref, "ok": True})
            except Exception as error:
                sources.append(_failure(backend.provider_ref, error))
        if state:
            items = [row for row in items if row.get("state") == state]
        offset = _cursor_offset(cursor)
        bounded = max(1, min(int(limit), 500))
        page = items[offset:offset + bounded]
        next_cursor = str(offset + bounded) if offset + bounded < len(items) else None
        return {
            "ok": True, "schema": "oc.resident-automations/1",
            "observed_at": self.clock(), "automations": page,
            "total": len(items), "next_cursor": next_cursor,
            "sources": sources, "partial": any(not row["ok"] for row in sources),
        }

    async def get_automation(self, automation_ref: str) -> dict:
        backend, external_id = self._automation(automation_ref)
        result = await backend.get_definition(external_id)
        if result.get("ok") is not False and isinstance(result.get("automation"), dict):
            result = dict(result)
            result["automation"] = dict(result["automation"])
            result["automation"].setdefault("observed_at", self.clock())
        return result

    async def validate_automation(self, proposal: dict) -> dict:
        provider_ref = str(proposal.get("provider_ref") or "").strip()
        if not provider_ref:
            candidates = [item for item in self.registrations if item.automations is not None]
            if len(candidates) != 1:
                raise ValueError("provider_ref is required")
            backend = candidates[0].automations
        else:
            provider_id, = parse_ref(provider_ref, expected="resident-provider")
            backend = self._registration(provider_id).automations
        if backend is None:
            raise ValueError("resident-action-unsupported")
        return await backend.validate_definition(proposal)

    async def create_automation(self, proposal: dict) -> dict:
        _required_idempotency_key(str(proposal.get("idempotency_key") or ""))
        validated = await self.validate_automation(proposal)
        if validated.get("ok") is False:
            return validated
        provider_id, = parse_ref(
            validated["proposal"]["provider_ref"], expected="resident-provider",
        )
        backend = self._registration(provider_id).automations
        if backend is None:
            raise ValueError("resident-action-unsupported")
        return await backend.create_definition(validated["proposal"])

    async def update_automation(self, automation_ref: str, patch: dict,
                                expected_revision: str = "",
                                idempotency_key: str = "") -> dict:
        _idempotency_key(idempotency_key)
        backend, external_id = self._automation(automation_ref)
        return await backend.update_definition(external_id, patch, expected_revision)

    async def delete_automation(self, automation_ref: str,
                                expected_revision: str = "",
                                idempotency_key: str = "") -> dict:
        _idempotency_key(idempotency_key)
        backend, external_id = self._automation(automation_ref)
        return await backend.delete_definition(external_id, expected_revision)

    async def pause_automation(self, automation_ref: str, reason: str = "",
                               expected_revision: str = "",
                               idempotency_key: str = "") -> dict:
        _idempotency_key(idempotency_key)
        backend, external_id = self._automation(automation_ref)
        return await backend.pause_definition(external_id, reason, expected_revision)

    async def resume_automation(self, automation_ref: str,
                                expected_revision: str = "",
                                idempotency_key: str = "") -> dict:
        _idempotency_key(idempotency_key)
        backend, external_id = self._automation(automation_ref)
        return await backend.resume_definition(external_id, expected_revision)

    async def list_runs(self, automation_ref: str, state: str = "",
                        limit: int = 50, cursor: str | None = None) -> dict:
        backend, external_id = self._automation(automation_ref)
        result = await backend.list_runs(external_id, _cursor_offset(cursor), limit)
        if state and result.get("ok") is not False:
            result = dict(result)
            result["runs"] = [row for row in result.get("runs") or () if row.get("state") == state]
        return result

    async def get_run(self, run_ref: str) -> dict:
        backend, external_id, run_external_id = self._run(run_ref)
        return await backend.get_run(external_id, run_external_id)

    async def get_run_output(self, run_ref: str, output_ref: str = "",
                             byte_budget: int = 262_144) -> dict:
        if output_ref and output_ref != "primary":
            raise ValueError("resident-output-not-found")
        backend, external_id, run_external_id = self._run(run_ref)
        return await backend.get_run_output(external_id, run_external_id, byte_budget)

    async def start_run(self, automation_ref: str, idempotency_key: str = "",
                        reason: str = "") -> dict:
        _idempotency_key(idempotency_key)
        backend, external_id = self._automation(automation_ref)
        return await backend.start_run(external_id)

    async def list_connections(self, provider_ref: str = "", kind: str = "",
                               direction: str = "", state: str = "",
                               limit: int = 100, cursor: str | None = None) -> dict:
        selected = None
        if provider_ref:
            provider_id, = parse_ref(provider_ref, expected="resident-provider")
            selected = self._registration(provider_id)
        registrations = (selected,) if selected is not None else self.registrations
        items, sources = [], []
        for registration in registrations:
            backend = registration.connections
            if backend is None:
                continue
            try:
                result = await backend.list_connections()
                if result.get("ok") is False:
                    sources.append(_failure(backend.provider_ref, result))
                    continue
                items.extend(result.get("connections") or ())
                sources.append({"provider_ref": backend.provider_ref, "ok": True})
            except Exception as error:
                sources.append(_failure(backend.provider_ref, error))
        filters = (("kind", kind), ("direction", direction), ("state", state))
        for field, expected in filters:
            if expected:
                items = [row for row in items if row.get(field) == expected]
        offset = _cursor_offset(cursor)
        bounded = max(1, min(int(limit), 500))
        page = items[offset:offset + bounded]
        next_cursor = str(offset + bounded) if offset + bounded < len(items) else None
        return {
            "ok": True, "schema": "oc.resident-connections/1",
            "observed_at": self.clock(), "connections": page,
            "total": len(items), "next_cursor": next_cursor,
            "sources": sources, "partial": any(not row["ok"] for row in sources),
        }

    async def get_connection(self, connection_ref: str) -> dict:
        backend, external_id = self._connection(connection_ref)
        return await backend.get_connection(external_id)

    async def report_provider_observation(
        self, provider_ref: str, generation: int, observed_at: str, state: str,
        offers: list[str], evidence_digest: str, idempotency_key: str,
    ) -> dict:
        registration = await self._require_reported(provider_ref)
        normalized_state = str(state or "").strip().lower()
        if normalized_state not in PROVIDER_STATES:
            raise ValueError("invalid Resident Provider state")
        normalized_offers = _offers(offers)
        declared = set(getattr(registration.descriptor, "declared_offers", ()))
        if not set(normalized_offers).issubset(declared):
            raise PermissionError("Resident observation exceeds declared offer ceiling")
        payload = {
            "schema": "oc.resident-provider-observation/1", "ref": provider_ref,
            "provider_ref": provider_ref, "state": normalized_state,
            "offers": normalized_offers, "evidence_digest": _digest(evidence_digest),
            "observed_at": _timestamp(observed_at),
        }
        return self._append_report(
            kind="provider", provider_ref=provider_ref, target_ref=provider_ref,
            sequence=generation, state=normalized_state, observed_at=observed_at,
            payload=payload, idempotency_key=idempotency_key,
        )

    async def report_automation_definition(
        self, provider_ref: str, automation_ref: str, generation: int,
        observed_at: str, definition: dict, evidence_digest: str,
        idempotency_key: str,
    ) -> dict:
        await self._require_reported(provider_ref)
        _ref_belongs(automation_ref, provider_ref, "resident-automation")
        if not isinstance(definition, dict):
            raise ValueError("Resident Automation Definition must be an object")
        _reject_secrets(definition)
        _closed_fields(
            definition,
            frozenset({"name", "state", "instruction", "trigger", "context_refs", "output_policy"}),
            "Automation Definition",
        )
        state = str(definition.get("state") or "enabled").strip().lower()
        if state not in {"enabled", "paused", "degraded", "unavailable"}:
            raise ValueError("invalid Resident Automation state")
        name = str(definition.get("name") or "").strip()
        instruction = str(definition.get("instruction") or "")
        trigger = definition.get("trigger")
        context_refs = definition.get("context_refs") or []
        output_policy = definition.get("output_policy") or {}
        if not name or len(name) > 160 or len(instruction) > 32_000:
            raise ValueError("invalid Resident Automation name or instruction")
        if not isinstance(trigger, dict) or not isinstance(context_refs, list):
            raise ValueError("invalid Resident Automation trigger or context_refs")
        if any(not isinstance(ref, str) or not ref.strip() for ref in context_refs):
            raise ValueError("invalid Resident Automation context_ref")
        if not isinstance(output_policy, dict):
            raise ValueError("invalid Resident Automation output_policy")
        _closed_fields(
            trigger, frozenset({"type", "expression", "timezone", "event_ref"}),
            "Automation trigger",
        )
        _closed_fields(
            output_policy, frozenset({"mode", "target", "format"}),
            "Automation output_policy",
        )
        payload = {
            "schema": "oc.resident-automation/1", "ref": automation_ref,
            "provider_ref": provider_ref, "name": name, "state": state,
            "enabled": state == "enabled", "instruction": instruction,
            "instruction_available": bool(instruction), "trigger": trigger,
            "context_refs": context_refs, "output_policy": output_policy,
            "revision": str(generation), "control_mode": "agent-reported",
            "supported_actions": ["read"], "evidence_digest": _digest(evidence_digest),
            "observed_at": _timestamp(observed_at),
        }
        return self._append_report(
            kind="definition", provider_ref=provider_ref, target_ref=automation_ref,
            sequence=generation, state=state, observed_at=observed_at,
            payload=payload, idempotency_key=idempotency_key,
        )

    async def report_run_transition(
        self, provider_ref: str, automation_ref: str, run_ref: str, sequence: int,
        observed_at: str, state: str, summary: str, result_refs: list[str],
        evidence_digest: str, usage: dict, idempotency_key: str,
    ) -> dict:
        await self._require_reported(provider_ref)
        _ref_belongs(automation_ref, provider_ref, "resident-automation")
        _ref_belongs(run_ref, provider_ref, "resident-run")
        parsed_run = parse_ref(run_ref, expected="resident-run")
        parsed_automation = parse_ref(automation_ref, expected="resident-automation")
        if parsed_run[1] != parsed_automation[1]:
            raise ValueError("Resident Run does not belong to Automation")
        normalized_state = str(state or "").strip().lower()
        if normalized_state not in RUN_STATES:
            raise ValueError("invalid Resident Run state")
        if not isinstance(result_refs, list) or any(
            not isinstance(ref, str) or not ref.strip() for ref in result_refs
        ):
            raise ValueError("invalid Resident Run result_refs")
        if not isinstance(usage, dict):
            raise ValueError("invalid Resident Run usage")
        _reject_secrets(usage)
        _closed_fields(
            usage,
            frozenset({"input_tokens", "output_tokens", "total_tokens", "cost_usd", "duration_ms"}),
            "Run usage",
        )
        for key, value in usage.items():
            if (isinstance(value, bool) or not isinstance(value, (int, float))
                    or not math.isfinite(value) or value < 0
                    or (key.endswith("tokens") and not isinstance(value, int))):
                raise ValueError("invalid Resident Run usage value")
        if result_refs and self.result_ref_authorize is None:
            raise PermissionError("Resident Run result_refs require owner authorization")
        for ref in result_refs:
            self.result_ref_authorize(ref)
        payload = {
            "schema": "oc.resident-automation-run/1", "ref": run_ref,
            "automation_ref": automation_ref, "provider_ref": provider_ref,
            "state": normalized_state, "summary": str(summary or "")[:2000],
            "result_refs": result_refs[:100], "usage": usage,
            "evidence_digest": _digest(evidence_digest),
            "observed_at": _timestamp(observed_at), "output_available": False,
            "supported_actions": ["read"],
        }
        return self._append_report(
            kind="run", provider_ref=provider_ref, target_ref=run_ref,
            sequence=sequence, state=normalized_state, observed_at=observed_at,
            payload=payload, idempotency_key=idempotency_key,
        )

    async def report_connection_observation(
        self, provider_ref: str, connection_ref: str, generation: int,
        observed_at: str, state: str, evidence_digest: str,
        detail_code: str, declaration: dict, idempotency_key: str,
    ) -> dict:
        await self._require_reported(provider_ref)
        _ref_belongs(connection_ref, provider_ref, "resident-connection")
        normalized_state = str(state or "").strip().lower()
        if normalized_state not in CONNECTION_STATES:
            raise ValueError("invalid Resident Connection state")
        if not isinstance(declaration, dict):
            raise ValueError("Resident Connection declaration must be an object")
        _reject_secrets(declaration)
        _closed_fields(
            declaration, frozenset({"name", "kind", "direction", "description"}),
            "Connection declaration",
        )
        name = str(declaration.get("name") or "").strip()
        if not name or len(name) > 160:
            raise ValueError("invalid Resident Connection name")
        payload = {
            "schema": "oc.resident-connection/1", "ref": connection_ref,
            "provider_ref": provider_ref, "name": name,
            "kind": str(declaration.get("kind") or "connector")[:64],
            "direction": str(declaration.get("direction") or "internal")[:32],
            "description": str(declaration.get("description") or "")[:1000],
            "state": normalized_state, "detail_code": str(detail_code or "")[:128],
            "evidence_digest": _digest(evidence_digest),
            "observed_at": _timestamp(observed_at), "control_mode": "agent-reported",
            "supported_actions": ["read"],
        }
        return self._append_report(
            kind="connection", provider_ref=provider_ref, target_ref=connection_ref,
            sequence=generation, state=normalized_state, observed_at=observed_at,
            payload=payload, idempotency_key=idempotency_key,
        )

    async def manifest(self) -> dict:
        providers = await self.list_providers()
        automations = await self.list_automations(limit=500)
        connections = await self.list_connections(limit=500)
        sources = [*providers["sources"], *automations["sources"], *connections["sources"]]
        partial = any(not row["ok"] for row in sources)
        return {
            "ok": True, "schema": "oc.resident-manifest/1",
            "observed_at": self.clock(),
            "freshness": {"state": "partial" if partial else "fresh", "ttl_seconds": 60},
            "providers": providers["providers"],
            "counts": {
                "automations": len(automations["automations"]),
                "connections": len(connections["connections"]),
            },
            "sources": sources,
            "partial": partial,
        }


__all__ = ["ResidentApplication"]
