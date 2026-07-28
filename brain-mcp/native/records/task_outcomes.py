"""Compile terminal Brain Tasks into metadata-only Records."""

import re
import urllib.parse

import records_tools as R
from task_store import EXTENSION_URI, TaskStore


_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_ACTOR = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:@/-]{0,127}$")
_REF = re.compile(r"^([a-z][a-z0-9+.-]*)://[A-Za-z0-9][A-Za-z0-9._~:/#@+-]{0,497}$")
_EVIDENCE_SCHEMES = frozenset((
    "task", "artifact", "https", "kanban", "repo", "brain-mcp", "memory", "records",
))
_OUTCOME = {
    "TASK_STATE_COMPLETED": "completed",
    "TASK_STATE_FAILED": "failed",
    "TASK_STATE_CANCELED": "canceled",
    "TASK_STATE_REJECTED": "rejected",
}


def _ref(value):
    text = str(value or "").strip()
    match = _REF.fullmatch(text)
    return text if match and match.group(1) in _EVIDENCE_SCHEMES else None


def _artifact_refs(task, task_id):
    refs = []
    for artifact in task.get("artifacts") or []:
        artifact_id = str(artifact.get("artifactId") or "")
        if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._~-]{0,159}", artifact_id):
            refs.append("artifact://%s/%s" % (task_id, artifact_id))
        for part in artifact.get("parts") or []:
            if not isinstance(part, dict):
                continue
            ref = _ref(part.get("url"))
            if ref and ref not in refs:
                refs.append(ref)
    return refs


def _run_receipt_ref(value):
    match = re.fullmatch(r"kanban://([^/]+)/[^/]+/runs/([^/#?]+)", str(value or ""))
    if not match:
        return None
    board = urllib.parse.unquote(match.group(1))
    run_id = urllib.parse.unquote(match.group(2))
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:@+-]{0,127}", board):
        return None
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:@+-]{0,127}", run_id):
        return None
    return "records://run:%s:%s" % (board, run_id)


def compile_task(raw):
    """One terminal Task -> ``record_append`` payload, without history/body text."""
    task = raw if isinstance(raw, dict) else {}
    task_id = str(task.get("id") or "")
    receipt_id = "task:%s" % task_id
    state = ((task.get("status") or {}).get("state"))
    outcome = _OUTCOME.get(state)
    extension = ((task.get("metadata") or {}).get(EXTENSION_URI) or {})
    project_ref = str(extension.get("projectRef") or "")
    timestamp = task.get("terminalAt") or (task.get("status") or {}).get("timestamp")
    if (not outcome or not _ID.fullmatch(receipt_id)
            or not re.fullmatch(r"project://[A-Za-z0-9][A-Za-z0-9._~-]{0,127}", project_ref)
            or not timestamp):
        return None

    receipt = task.get("_receipt") if isinstance(task.get("_receipt"), dict) else {}
    actor = str(receipt.get("actor") or "")
    if actor.startswith("infra://") or not _ACTOR.fullmatch(actor):
        actor = str(extension.get("assignedAgentRef") or extension.get("createdByRef") or "task-runtime")
    if not _ACTOR.fullmatch(actor):
        actor = "task-runtime"

    task_ref = "task://%s" % task_id
    evidence = [task_ref]
    for value in list(receipt.get("evidenceRefs") or []) + _artifact_refs(task, task_id):
        ref = _ref(value)
        if ref and ref not in evidence:
            evidence.append(ref)
        run_ref = _run_receipt_ref(value)
        if run_ref and run_ref not in evidence:
            evidence.append(run_ref)
    return {
        "receipt_id": receipt_id,
        "type": "task",
        "timestamp": str(timestamp),
        "actor": actor,
        "target_refs": [task_ref, project_ref],
        "outcome": outcome,
        "evidence_refs": evidence[:20],
    }


def sync(store=None, limit=5000, append=None):
    """Idempotently materialize all terminal Task receipts."""
    source = store or TaskStore.open_existing()
    writer = append or R.append
    rows = source.terminal_receipt_tasks(limit=limit)
    result = {"scanned": len(rows), "eligible": 0, "appended": 0,
              "deduped": 0, "skipped": 0}
    for row in rows:
        record = compile_task(row)
        if record is None:
            result["skipped"] += 1
            continue
        result["eligible"] += 1
        written = writer(**record)
        result["deduped" if written.get("deduped") else "appended"] += 1
    return result