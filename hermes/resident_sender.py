"""Translate private metadata into the four existing Resident report contracts."""
import hashlib
import json
import re
from urllib.parse import quote


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
        separators=(",", ":"), default=str).encode()).hexdigest()


def report(row, provider_id):
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", provider_id):
        raise ValueError("explicit registered provider ID required")
    provider = "resident-provider://" + provider_id
    subject = quote(row["subject"], safe="-._~")
    facts, kind, number = row["facts"], row["kind"], row["sequence"]
    common = {"provider_ref": provider, "observed_at": row["observed_at"],
              "evidence_digest": row["digest"], "idempotency_key": row["event_id"]}
    state = str(facts.get("status", facts.get("state", "unknown")))
    if kind == "capability":
        state = {"reachable": "ready", "configured": "declared"}.get(state, state)
        if state not in {"declared", "probing", "ready", "degraded", "unavailable", "stale"}:
            state = "unavailable"
        args = {**common, "generation": number, "state": state,
                "offers": ["native." + row["instance"]] if state == "ready" else []}
        payload = {"schema": "oc.resident-provider-observation/1", "ref": provider,
                   **{k: args[k] for k in ("provider_ref", "state", "offers", "evidence_digest", "observed_at")}}
        return args, "provider", provider, digest(payload)
    automation = "resident-automation://" + provider_id + "/" + quote(
        str(facts.get("definition_id") or "native"), safe="-._~")
    if kind == "definition":
        automation = "resident-automation://" + provider_id + "/" + subject
        state = "enabled" if facts.get("enabled", True) else "paused"
        if facts.get("state") in {"deleted", "unavailable"}:
            state = "unavailable"  # Observation only, never delete OC/old native data.
        definition = {"name": row["subject"][:160], "state": state,
                      "instruction": "", "trigger": {"type": "event", "event_ref": "native"},
                      "context_refs": [], "output_policy": {"mode": "private"}}
        args = {**common, "automation_ref": automation, "generation": number, "definition": definition}
        payload = {"schema": "oc.resident-automation/1", "ref": automation,
            "provider_ref": provider, **definition, "enabled": state == "enabled",
            "instruction_available": False, "revision": str(number), "control_mode": "agent-reported",
            "supported_actions": ["read"], "evidence_digest": row["digest"], "observed_at": row["observed_at"]}
        return args, kind, automation, digest(payload)
    if kind == "run":
        state = {"completed": "succeeded", "interrupted": "unknown", "started": "queued",
                 "waiting_for_approval": "running", "stopping": "running"}.get(state, state)
        if state not in {"queued", "running", "succeeded", "failed", "cancelled", "unknown"}:
            state = "unknown"
        target = "resident-run://" + provider_id + "/" + automation.rsplit("/", 1)[1] + "/" + subject
        usage = {k: facts[k] for k in ("input_tokens", "output_tokens", "total_tokens") if k in facts}
        args = {**common, "automation_ref": automation, "run_ref": target, "sequence": number,
                "state": state, "summary": "", "result_refs": [], "usage": usage}
        payload = {"schema": "oc.resident-automation-run/1", "ref": target,
            **{k: args[k] for k in ("automation_ref", "provider_ref", "state", "summary", "result_refs",
                                   "usage", "evidence_digest", "observed_at")},
            "output_available": False, "supported_actions": ["read"]}
        return args, kind, target, digest(payload)
    target = "resident-connection://" + provider_id + "/" + subject
    state = {"ready": "connected", "reachable": "connected", "discovered": "connected"}.get(state, state)
    if state not in {"declared", "authorization-required", "connected", "degraded", "unavailable", "disabled", "stale"}:
        state = "unavailable"
    declaration = {"name": row["subject"][:160], "kind": "connector", "direction": "internal", "description": ""}
    args = {**common, "connection_ref": target, "generation": number, "state": state,
            "detail_code": "", "declaration": declaration}
    payload = {"schema": "oc.resident-connection/1", "ref": target, "provider_ref": provider,
        **declaration, **{k: args[k] for k in ("state", "detail_code", "evidence_digest", "observed_at")},
        "control_mode": "agent-reported", "supported_actions": ["read"]}
    return args, kind, target, digest(payload)