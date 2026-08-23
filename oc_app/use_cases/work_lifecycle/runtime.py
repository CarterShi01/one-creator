"""Native WorkItem-to-WorkExecution root binding saga.

This is application composition, not a WorkItem model concern: it materializes
the Storage work unit and the Card/DAG root, then asks WorkItem to persist the
binding under its own CAS rule.
"""
from __future__ import annotations

import json
import yaml

from oc_app.domains.work_execution.infrastructure import backlog, cards, run
from oc_app.domains.workitem.models import work_unit_ref
from oc_app.domains.workitem.models import artifact_index_errors, closeout_contract_errors
from oc_app.domains.memory.models.work_units import WorkUnitRef, parse_work_unit_ref
from oc_app.persistence.object_db import connect, immediate_transaction


def _board(manifest: dict) -> str:
    ref = str((manifest.get("runtime") or {}).get("board_ref") or "")
    if not ref.startswith("kanban://"):
        raise ValueError("WorkItem has invalid board binding")
    return ref.removeprefix("kanban://")


def _root_body(manifest: dict) -> str:
    policy = manifest.get("execution_policy") or {}
    lines = [f"WorkItem: {manifest['ref']}", f"Objective: {manifest['objective']}",
             f"Work Unit: {work_unit_ref(manifest['context'])}"]
    for label, key in (("Success criteria", "success_criteria"), ("Constraints", "constraints")):
        values = manifest.get(key) or []
        if values:
            lines.append("\n%s:\n%s" % (label, "\n".join("- " + str(value) for value in values)))
    for label, key in (("Required roles", "required_role_refs"),
                       ("Allowed roles", "allowed_role_refs"), ("Allowed hands", "allowed_hand_refs")):
        if policy.get(key):
            lines.append("%s: %s" % (label, ", ".join(policy[key])))
    return "\n".join(lines)


def ensure_context_unit(channels, manifest: dict, _creator: str) -> dict:
    ref = work_unit_ref(manifest["context"])
    _, tail = ref.split("work://", 1)
    project, unit = tail.split("/", 2)[:2]
    return channels.work_unit_memory_repository.create_unit(project, unit)


def bind_root(channels, manifest: dict, persist) -> dict:
    runtime = manifest.get("runtime") or {}
    if runtime.get("binding_state") == "bound" and runtime.get("root_card_ref"):
        return manifest
    board = _board(manifest)
    project, unit = board.split("/", 1)
    backlog.register_memory_space(unit_dir=channels.work_execution_unit_path)
    marker = "oc-workitem:%s" % manifest["id"]
    try:
        found = run.find_by_created_by(marker, board=board, include_archived=True)
        rows = list(found.get("cards") or [])
        if len(rows) > 1:
            raise RuntimeError("multiple Backlog Cards share WorkItem marker")
        card = rows[0] if rows else None
        if card and card.get("status") == "archived":
            raise RuntimeError("existing WorkItem root Card is archived")
        if card is None:
            ensured = cards.ensure_board(board)
            if not ensured.get("ok"):
                raise RuntimeError(ensured.get("error") or "Backlog board initialization failed")
            coordinator = ((manifest.get("execution_policy") or {}).get("coordinator_role_ref") or "")
            assignee = coordinator.removeprefix("agent://") or None
            created = cards.create(manifest["title"], assignee=assignee, body=_root_body(manifest),
                                   board=board, created_by=marker, idempotency_key=marker, triage=True)
            if created.get("error") or not created.get("id"):
                raise RuntimeError(created.get("error") or "Backlog root Card creation failed")
            card = {"id": created["id"]}
        return persist(manifest, binding_state="bound", root_card_ref=f"kanban://{board}/{card['id']}", last_error=None)
    except Exception as error:
        persist(manifest, binding_state="failed", root_card_ref=None,
                last_error=f"{type(error).__name__}: {str(error)[:440]}")
        raise


def card_done(_channels, item) -> bool:
    board, card = _board(item.model_dump(mode="json")), str(item.runtime.root_card_ref or "").rsplit("/", 1)[-1]
    return (run.card_observation(card, board=board).get("card") or {}).get("status") == "done"


def cancel_subgraph(channels, item) -> dict:
    board = _board(item.model_dump(mode="json"))
    root = str(item.runtime.root_card_ref or "").rsplit("/", 1)[-1]
    if not root:
        return {"ok": True, "root_id": None, "archived": [], "failed": []}
    backlog.register_memory_space(unit_dir=channels.work_execution_unit_path)
    return run.cancel_subgraph(root, board=board)


def artifact_index(channels, item_ref: str, index_ref: str) -> dict:
    ref = parse_work_unit_ref(index_ref, require_document=True)
    document = channels.work_unit_memory_repository.read_document(ref, byte_budget=1_048_576)
    value = yaml.safe_load(document["content"]) or {}
    errors = artifact_index_errors(value)
    if errors:
        raise ValueError("; ".join(errors))
    if value.get("workitem_ref") != item_ref:
        raise ValueError("Artifact Index belongs to another WorkItem")
    return value


def receipt(channels, item, outcome: str, actor: str, evidence: list[str | None]) -> dict:
    unit = parse_work_unit_ref(work_unit_ref(item.context))
    ref = WorkUnitRef(unit.project, unit.unit, "reports/workitem-receipts.yaml")
    try:
        current = channels.work_unit_memory_repository.read_document(ref, byte_budget=1_048_576)
        rows = yaml.safe_load(current["content"]) or []
    except FileNotFoundError:
        rows = []
    rows.append({"workitem_ref": item.ref, "outcome": outcome, "actor": actor,
                 "at": item.updated_at, "evidence_refs": [value for value in evidence if value]})
    channels.work_unit_memory_repository.write_document(ref, yaml.safe_dump(rows, allow_unicode=True, sort_keys=False),
                                                         front={"doc": "workitem-receipts", "tier": 1,
                                                                "owner": "workitem", "workitem_ref": item.ref})
    payload = {"schema_version": 1, "receipt_id": f"workitem:{item.id}:{outcome}",
               "type": "workitem", "timestamp": item.updated_at, "actor": actor,
               "target_refs": [item.ref, item.project_ref], "outcome": outcome,
               "evidence_refs": [value for value in evidence if value]}
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    owner = item.created_by_ref if item.created_by_ref.startswith("principal://") else "principal://" + item.created_by_ref
    with connect() as connection, immediate_transaction(connection):
        existing = connection.execute("SELECT doc,owner_ref FROM record WHERE id=?", (payload["receipt_id"],)).fetchone()
        if existing is not None:
            if existing["owner_ref"] != owner or existing["doc"] != encoded:
                raise ValueError("receipt id already exists with different content")
            deduped = True
        else:
            connection.execute("INSERT INTO record(id,owner_ref,at,kind,target_ref,outcome,doc) VALUES(?,?,?,?,?,?,?)",
                               (payload["receipt_id"], owner, item.updated_at, "workitem", item.ref, outcome, encoded))
            deduped = False
    return {"ok": True, "ref": f"records://{payload['receipt_id']}", "work_unit_ref": ref.uri, "deduped": deduped}


def retire_context(channels, item) -> dict:
    ref = parse_work_unit_ref(work_unit_ref(item.context))
    return channels.work_unit_memory_repository.archive_unit(ref.project, ref.unit)


def harvest(channels, item) -> dict:
    """Derive harvest facts from Work Unit documents; never invent a closeout."""
    unit = parse_work_unit_ref(work_unit_ref(item.context))
    root = channels.work_unit_memory_repository.unit_path(unit.project, unit.unit)
    grouped, documents, pending = {}, [], []
    if not root.is_dir():
        return {"work_unit_ref": unit.uri, "documents": documents, "harvest": grouped,
                "pending": pending, "long_term_count": 0, "blocking": False,
                "reason": "work-unit-unavailable"}
    for path in sorted(root.rglob("*.md")):
        front = channels.work_unit_memory_repository._frontmatter(path)
        if not front:
            continue
        entries = [value for value in (front.get("harvest") or []) if isinstance(value, str)]
        name = path.relative_to(root).as_posix()
        documents.append({"file": name, "doc": front.get("doc"), "status": front.get("status"),
                          "harvest_count": len(entries)})
        if front.get("status") not in ("done", "integrated") and not entries:
            pending.append(f"{name}(status={front.get('status')})")
        for entry in entries:
            destination, _, note = entry.partition(":")
            grouped.setdefault(destination.strip(), []).append({"file": name, "note": note.strip()})
    durable = {"memory", "notebook", "records", "artifact"}
    return {"work_unit_ref": unit.uri, "documents": documents, "harvest": grouped, "pending": pending,
            "long_term_count": sum(len(rows) for name, rows in grouped.items() if name in durable),
            "blocking": False}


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
