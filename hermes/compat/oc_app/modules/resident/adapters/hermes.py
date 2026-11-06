"""Hermes projection adapter over existing OC Schedule and Information APIs."""

from __future__ import annotations

import asyncio

from hermes.compat.primitives import (
    automation_ref, bounded_text, connection_ref, normalized_connection_state,
    provider_ref, run_ref, stable_digest,
)


HERMES_PROVIDER_ID = "hermes"
HERMES_PROVIDER_REF = provider_ref(HERMES_PROVIDER_ID)
_ACTIONS = ["read", "update", "pause", "resume", "delete", "start-run"]
_DELIVERY = frozenset({"local", "origin", "telegram", "discord", "slack", "feishu"})


def _error(code: str, message: str) -> dict:
    return {"ok": False, "error": {"code": code, "message": message}}


def _revision(job: dict) -> str:
    keys = (
        "id", "name", "schedule", "schedule_display", "enabled", "prompt", "script",
        "deliver", "skills", "model", "provider", "project_ref", "profile_ref",
    )
    return stable_digest({key: job.get(key) for key in keys})


def _definition_state(job: dict) -> str:
    if job.get("enabled") is False:
        return "paused"
    state = str(job.get("state") or "").lower()
    if state in {"error", "failed", "degraded"}:
        return "degraded"
    if state in {"unavailable", "unknown"}:
        return "unavailable"
    return "enabled"


def _summary(job: dict) -> dict:
    external_id = str(job.get("id") or "")
    return {
        "schema": "oc.resident-automation-summary/1",
        "ref": automation_ref(HERMES_PROVIDER_ID, external_id),
        "provider_ref": HERMES_PROVIDER_REF,
        "name": bounded_text(job.get("name") or external_id, 160),
        "state": _definition_state(job),
        "enabled": job.get("enabled") is not False,
        "trigger": {
            "type": "schedule",
            "expression": bounded_text(job.get("schedule"), 120),
            **({"display": bounded_text(job.get("schedule_display"), 160)}
               if job.get("schedule_display") else {}),
        },
        "instruction_available": bool(job.get("prompt") or job.get("script")),
        "next_run_at": job.get("next_run_at"),
        "last_run_at": job.get("last_run_at"),
        "last_status": bounded_text(job.get("last_status"), 40) or None,
        "revision": _revision(job),
        "control_mode": "api-managed",
        "supported_actions": list(_ACTIONS),
        "freshness": {"state": "fresh", "ttl_seconds": 60},
    }


def _detail(job: dict) -> dict:
    value = _summary(job)
    instruction = job.get("script") if job.get("no_agent") else job.get("prompt")
    value.update({
        "schema": "oc.resident-automation/1",
        "instruction": str(instruction or ""),
        "instruction_kind": "script" if job.get("no_agent") else "agent",
        "context_refs": [
            str(job[key]) for key in ("project_ref", "profile_ref")
            if isinstance(job.get(key), str) and str(job[key]).strip()
        ],
        "output_policy": {"mode": bounded_text(job.get("deliver"), 64) or "local"},
        "runtime_overrides": {
            **({"model": bounded_text(job.get("model"), 64)} if job.get("model") else {}),
            **({"provider": bounded_text(job.get("provider"), 64)} if job.get("provider") else {}),
            **({"skills": [bounded_text(item, 64) for item in job.get("skills") or []]}
               if job.get("skills") else {}),
        },
        "last_error": bounded_text(job.get("last_error"), 2000) or None,
    })
    return value


def _normalized_proposal(proposal: dict) -> tuple[dict, list[dict]]:
    value = dict(proposal or {})
    errors: list[dict] = []
    name = str(value.get("name") or "").strip()
    instruction = str(value.get("instruction") or "").strip()
    trigger = value.get("trigger") if isinstance(value.get("trigger"), dict) else {}
    expression = str(trigger.get("expression") or "").strip()
    if not name or len(name) > 160:
        errors.append({"field": "name", "code": "required-or-too-long"})
    if not instruction or len(instruction) > 32_000:
        errors.append({"field": "instruction", "code": "required-or-too-long"})
    if trigger.get("type") != "schedule" or not expression or len(expression) > 120:
        errors.append({"field": "trigger", "code": "hermes-schedule-required"})
    if trigger.get("timezone"):
        errors.append({"field": "trigger.timezone", "code": "hermes-timezone-unsupported"})
    context_refs = value.get("context_refs") or []
    if not isinstance(context_refs, list) or any(not isinstance(item, str) for item in context_refs):
        errors.append({"field": "context_refs", "code": "invalid"})
    elif context_refs:
        errors.append({"field": "context_refs", "code": "hermes-structured-context-unsupported"})
    output = value.get("output_policy") if isinstance(value.get("output_policy"), dict) else {}
    mode = str(output.get("mode") or "local").strip()
    if mode not in _DELIVERY:
        errors.append({"field": "output_policy.mode", "code": "unsupported"})
    provider = str(value.get("provider_ref") or HERMES_PROVIDER_REF).strip()
    if provider != HERMES_PROVIDER_REF:
        errors.append({"field": "provider_ref", "code": "wrong-provider"})
    normalized = {
        "name": name,
        "instruction": instruction,
        "trigger": {"type": "schedule", "expression": expression},
        "context_refs": list(context_refs) if isinstance(context_refs, list) else [],
        "output_policy": {"mode": mode},
        "provider_ref": HERMES_PROVIDER_REF,
    }
    overrides = value.get("runtime_overrides")
    if isinstance(overrides, dict):
        normalized["runtime_overrides"] = dict(overrides)
    return normalized, errors


class HermesResidentProvider:
    """One registration implementing descriptor, automation, and connection ports."""

    provider_ref = HERMES_PROVIDER_REF

    def __init__(self, schedule_api, information_api) -> None:
        self.schedule_api = schedule_api
        self.information_api = information_api

    async def _information(self) -> dict:
        return await asyncio.to_thread(self.information_api.connections)

    async def describe(self) -> dict:
        schedule = await self.schedule_api.list_schedules()
        try:
            information = await self._information()
        except Exception as error:
            information = {
                "ok": False,
                "error": {"code": "information-provider-unavailable"},
                "processor": {"runtime_state": "unavailable"},
                "capabilities": [], "connections": [],
            }
        schedule_ready = schedule.get("ok") is True and (
            schedule.get("scheduler") or {}
        ).get("state") == "ready"
        information_ready = (
            information.get("ok") is True
            and (information.get("processor") or {}).get("runtime_state") == "connected"
        )
        if schedule_ready and information_ready:
            state = "ready"
        elif schedule_ready or information_ready:
            state = "degraded"
        elif schedule.get("ok") is False or information.get("ok") is False:
            state = "unavailable"
        else:
            state = "declared"
        offers = {"automation.schedule"}
        for row in information.get("connections") or ():
            group = str(row.get("group") or "")
            if group == "inbound": offers.add("connection.inbound")
            elif group == "outbound": offers.add("connection.outbound")
            elif group in {"agent", "processing"}: offers.add("connection.application")
        return {
            "schema": "oc.resident-provider/1",
            "ref": self.provider_ref,
            "kind": "hermes",
            "display_name": "Hermes",
            "state": state,
            "control_mode": "api-managed",
            "offers": sorted(offers),
            "supported_actions": ["read", "manage-automations"],
            "freshness": {"state": "fresh", "ttl_seconds": 60},
            "sources": [
                {"name": "schedule", "ok": schedule.get("ok") is True},
                {"name": "information-connections", "ok": information.get("ok") is True},
            ],
        }

    async def list_definitions(self) -> dict:
        result = await self.schedule_api.list_schedules()
        if result.get("ok") is False:
            return result
        return {
            "ok": True,
            "automations": [_summary(job) for job in result.get("jobs") or ()],
            "runtime": result.get("scheduler"),
        }

    async def get_definition(self, external_id: str) -> dict:
        result = await self.schedule_api.get_schedule(external_id)
        if result.get("ok") is False:
            return result
        return {"ok": True, "automation": {
            **_detail(result["job"]),
            "freshness": {"state": "fresh", "ttl_seconds": 60},
        }}

    async def validate_definition(self, proposal: dict) -> dict:
        normalized, errors = _normalized_proposal(proposal)
        return {
            "ok": not errors,
            "schema": "oc.resident-automation-validation/1",
            "proposal": normalized,
            "errors": errors,
        }

    async def create_definition(self, proposal: dict) -> dict:
        normalized, errors = _normalized_proposal(proposal)
        if errors:
            return _error("resident-invalid-proposal", "Automation proposal is invalid") | {
                "errors": errors,
            }
        overrides = normalized.get("runtime_overrides") or {}
        result = await self.schedule_api.create_schedule(
            prompt=normalized["instruction"],
            schedule=normalized["trigger"]["expression"],
            name=normalized["name"],
            deliver=normalized["output_policy"]["mode"],
            skills=overrides.get("skills"),
            model=overrides.get("model"),
            provider=overrides.get("provider"),
        )
        if result.get("ok") is False:
            return result
        return {
            "ok": True,
            "automation": _detail(result["job"]),
            "receipt": {
                "action": "automation.create", "state": "confirmed",
                "idempotency_guarantee": "not-provider-enforced",
            },
        }

    async def _current(self, external_id: str, expected_revision: str = "") -> dict:
        result = await self.schedule_api.get_schedule(external_id)
        if result.get("ok") is False:
            return result
        if expected_revision and _revision(result["job"]) != expected_revision:
            return _error("resident-revision-conflict", "Automation revision changed")
        return result

    async def update_definition(self, external_id: str, patch: dict,
                                expected_revision: str = "") -> dict:
        current = await self._current(external_id, expected_revision)
        if current.get("ok") is False:
            return current
        allowed = frozenset({"name", "instruction", "trigger", "output_policy", "runtime_overrides"})
        if not isinstance(patch, dict) or set(patch) - allowed or not patch:
            return _error("resident-invalid-proposal", "Automation patch is empty or contains unknown fields")
        updates: dict = {}
        if "name" in patch:
            updates["name"] = str(patch["name"] or "").strip()
        if "instruction" in patch:
            updates["prompt"] = str(patch["instruction"] or "").strip()
        if "trigger" in patch:
            trigger = patch["trigger"] if isinstance(patch["trigger"], dict) else {}
            if trigger.get("type") != "schedule" or trigger.get("timezone"):
                return _error("resident-invalid-proposal", "Hermes requires a schedule trigger without timezone override")
            updates["schedule"] = str(trigger.get("expression") or "").strip()
        if "output_policy" in patch:
            output = patch["output_policy"] if isinstance(patch["output_policy"], dict) else {}
            mode = str(output.get("mode") or "").strip()
            if mode not in _DELIVERY:
                return _error("resident-invalid-proposal", "Unsupported Hermes output mode")
            updates["deliver"] = mode
        if "runtime_overrides" in patch:
            overrides = patch["runtime_overrides"] if isinstance(patch["runtime_overrides"], dict) else {}
            if set(overrides) - {"skills", "model", "provider"}:
                return _error("resident-invalid-proposal", "Unknown Hermes runtime override")
            updates.update(overrides)
        if any(key in updates and not updates[key] for key in ("name", "prompt", "schedule")):
            return _error("resident-invalid-proposal", "Required Automation field is empty")
        result = await self.schedule_api.update_schedule(external_id, updates)
        if result.get("ok") is False:
            return result
        return {"ok": True, "automation": _detail(result["job"]),
                "receipt": {"action": "automation.update", "state": "confirmed",
                            "revision_guard": "best-effort"}}

    async def delete_definition(self, external_id: str,
                                expected_revision: str = "") -> dict:
        current = await self._current(external_id, expected_revision)
        if current.get("ok") is False:
            return current
        result = await self.schedule_api.delete_schedule(external_id)
        return result if result.get("ok") is False else {
            "ok": True, "deleted_ref": automation_ref(HERMES_PROVIDER_ID, external_id),
            "receipt": {"action": "automation.delete", "state": "confirmed"},
        }

    async def pause_definition(self, external_id: str, reason: str = "",
                               expected_revision: str = "") -> dict:
        current = await self._current(external_id, expected_revision)
        if current.get("ok") is False:
            return current
        result = await self.schedule_api.pause_schedule(external_id, reason or None)
        return result if result.get("ok") is False else {
            "ok": True, "automation": _detail(result["job"]),
            "receipt": {"action": "automation.pause", "state": "confirmed",
                        "revision_guard": "best-effort"},
        }

    async def resume_definition(self, external_id: str,
                                expected_revision: str = "") -> dict:
        current = await self._current(external_id, expected_revision)
        if current.get("ok") is False:
            return current
        result = await self.schedule_api.resume_schedule(external_id)
        return result if result.get("ok") is False else {
            "ok": True, "automation": _detail(result["job"]),
            "receipt": {"action": "automation.resume", "state": "confirmed",
                        "revision_guard": "best-effort"},
        }

    async def list_runs(self, external_id: str, offset: int = 0,
                        limit: int = 50) -> dict:
        result = await self.schedule_api.schedule_runs(external_id, offset, limit)
        if result.get("ok") is False:
            return result
        runs = []
        for row in result.get("runs") or ():
            run_external_id = str(row.get("filename") or "")
            runs.append({
                "schema": "oc.resident-automation-run-summary/1",
                "ref": run_ref(HERMES_PROVIDER_ID, external_id, run_external_id),
                "automation_ref": automation_ref(HERMES_PROVIDER_ID, external_id),
                "provider_ref": HERMES_PROVIDER_REF,
                "state": "succeeded",
                "observed_at": row.get("modified"),
                "size": row.get("size"),
                "usage": row.get("usage") or {},
                "output_available": True,
                "outputs": [{"ref": "primary", "kind": "text"}],
                "freshness": {"state": "fresh", "ttl_seconds": 60},
                "supported_actions": ["read-output"],
            })
        return {"ok": True, "runs": runs, "total": result.get("total", len(runs)),
                "offset": result.get("offset", offset)}

    async def get_run(self, external_id: str, run_external_id: str) -> dict:
        result = await self.list_runs(external_id, 0, 500)
        if result.get("ok") is False:
            return result
        target = run_ref(HERMES_PROVIDER_ID, external_id, run_external_id)
        for row in result["runs"]:
            if row["ref"] == target:
                return {"ok": True, "run": {**row, "schema": "oc.resident-automation-run/1"}}
        raise KeyError("Resident Automation Run not found")

    async def get_run_output(self, external_id: str, run_external_id: str,
                             byte_budget: int = 262_144) -> dict:
        budget = max(1, min(int(byte_budget), 1_048_576))
        result = await self.schedule_api.schedule_run_output(external_id, run_external_id)
        if result.get("ok") is False:
            return result
        content = str(result.get("content") or "")
        encoded = content.encode("utf-8")
        truncated = len(encoded) > budget
        if truncated:
            content = encoded[:budget].decode("utf-8", errors="ignore")
        return {
            "ok": True,
            "run_ref": run_ref(HERMES_PROVIDER_ID, external_id, run_external_id),
            "content": content,
            "truncated": truncated,
            "usage": result.get("usage") or {},
        }

    async def start_run(self, external_id: str) -> dict:
        result = await self.schedule_api.run_schedule_now(external_id)
        if result.get("ok") is False:
            return result
        return {
            "ok": True,
            "automation_ref": automation_ref(HERMES_PROVIDER_ID, external_id),
            "state": str(result.get("status") or "queued"),
            "receipt": {"action": "automation.run.start", "state": "accepted"},
        }

    async def list_connections(self) -> dict:
        result = await self._information()
        if result.get("ok") is False:
            return result
        rows = []
        for connection in result.get("connections") or ():
            external_id = str(connection.get("id") or "")
            rows.append({
                "schema": "oc.resident-connection-summary/1",
                "ref": connection_ref(HERMES_PROVIDER_ID, external_id),
                "provider_ref": HERMES_PROVIDER_REF,
                "name": bounded_text(connection.get("label") or external_id, 160),
                "kind": bounded_text(connection.get("kind") or "connector", 64),
                "direction": {
                    "inbound": "inbound", "outbound": "outbound",
                }.get(str(connection.get("group") or ""), "internal"),
                "state": normalized_connection_state(connection.get("state")),
                "description": bounded_text(connection.get("description"), 1000),
                "implementation": bounded_text(connection.get("provider"), 128),
                "evidence": bounded_text(connection.get("evidence"), 1000),
                "observed_at": result.get("observed_at"),
                "control_mode": "api-managed",
                "supported_actions": ["read"],
                "freshness": {"state": "fresh", "ttl_seconds": 60},
            })
        return {"ok": True, "connections": rows,
                "observed_at": result.get("observed_at")}

    async def get_connection(self, external_id: str) -> dict:
        result = await self.list_connections()
        if result.get("ok") is False:
            return result
        target = connection_ref(HERMES_PROVIDER_ID, external_id)
        for row in result["connections"]:
            if row["ref"] == target:
                return {"ok": True, "connection": {
                    **row, "schema": "oc.resident-connection/1",
                }}
        raise KeyError("Resident Connection not found")


__all__ = ["HERMES_PROVIDER_REF", "HermesResidentProvider"]
