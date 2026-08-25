"""Native WorkItem-to-Execution root binding application workflow.

This is application composition, not a WorkItem model concern: it materializes
the Storage work unit and the Card/DAG root, then asks WorkItem to persist the
binding under its own CAS rule.
"""
from __future__ import annotations

import yaml

from oc_app.modules.workitem.domain import work_unit_ref
from oc_app.modules.workitem.domain import artifact_index_errors, closeout_contract_errors


def _unit_parts(ref: str) -> tuple[str, str]:
    text = str(ref or "")
    if not text.startswith("work://"):
        raise ValueError("invalid work unit ref")
    parts = text[len("work://"):].split("/")
    if len(parts) < 2 or not parts[0] or not parts[1]:
        raise ValueError("invalid work unit ref")
    return parts[0], parts[1]


def ensure_context_unit(channels, manifest: dict, _creator: str) -> dict:
    ref = work_unit_ref(manifest["context"])
    project, unit = _unit_parts(ref)
    return channels.workspace_api.open_work_unit(project, unit)


def bind_root(channels, manifest: dict, persist) -> dict:
    return channels.work_plan_api.provision_root(manifest, persist)


def card_done(channels, item) -> bool:
    return channels.execution_api.card_done(item.model_dump(mode="json"))


def cancel_subgraph(channels, item) -> dict:
    return channels.execution_api.cancel_subgraph(item.model_dump(mode="json"))


def artifact_index(channels, item_ref: str, index_ref: str) -> dict:
    document = channels.workspace_api.read_work_document(index_ref, byte_budget=1_048_576)
    value = yaml.safe_load(document["content"]) or {}
    errors = artifact_index_errors(value)
    if errors:
        raise ValueError("; ".join(errors))
    if value.get("workitem_ref") != item_ref:
        raise ValueError("Artifact Index belongs to another WorkItem")
    return value


def receipt(channels, item, outcome: str, actor: str, evidence: list[str | None]) -> dict:
    project, unit = _unit_parts(work_unit_ref(item.context))
    ref = f"work://{project}/{unit}/reports/workitem-receipts.yaml"
    try:
        current = channels.workspace_api.read_work_document(ref, byte_budget=1_048_576)
        rows = yaml.safe_load(current["content"]) or []
    except FileNotFoundError:
        rows = []
    rows.append({"workitem_ref": item.ref, "outcome": outcome, "actor": actor,
                 "at": item.updated_at, "evidence_refs": [value for value in evidence if value]})
    channels.workspace_api.write_system_document(
        ref, yaml.safe_dump(rows, allow_unicode=True, sort_keys=False),
        {"doc": "workitem-receipts", "tier": 1,
         "owner": "workitem", "workitem_ref": item.ref},
    )
    payload = {"receipt_id": f"workitem:{item.id}:{outcome}",
               "type": "workitem", "timestamp": item.updated_at, "actor": actor,
               "target_refs": [item.ref, item.project_ref], "outcome": outcome,
               "evidence_refs": [value for value in evidence if value] or [ref]}
    owner = item.created_by_ref if item.created_by_ref.startswith("principal://") else "principal://" + item.created_by_ref
    result = channels.audit_api.append_owned(owner, payload)
    return {"ok": True, "ref": result["ref"], "work_unit_ref": ref,
            "deduped": result["deduped"]}


def retire_context(channels, item) -> dict:
    project, unit = _unit_parts(work_unit_ref(item.context))
    return channels.workspace_api.archive_work_unit(project, unit)


def harvest(channels, item) -> dict:
    """Derive harvest facts from Work Unit documents; never invent a closeout."""
    project, unit = _unit_parts(work_unit_ref(item.context))
    return channels.workspace_api.harvest_work_unit(project, unit)


def runtime_ports(channels) -> dict:
    return {"ensure_context_unit": lambda manifest, creator: ensure_context_unit(channels, manifest, creator),
            "bind_root": lambda manifest, persist: bind_root(channels, manifest, persist),
            "card_done": lambda item: card_done(channels, item),
            "cancel_subgraph": lambda item: cancel_subgraph(channels, item),
            "orphan_gate": closeout_contract_errors,
            "artifact_index": lambda item_ref, index_ref: artifact_index(channels, item_ref, index_ref),
            "receipt": lambda item, outcome, actor, evidence: receipt(channels, item, outcome, actor, evidence),
            "harvest": lambda item: harvest(channels, item),
            "retire_context": lambda item: retire_context(channels, item)}
