"""Deterministic Task maintenance for existing no-agent housekeeping."""

import os

from task_authorities import AuthoritySnapshot
from task_store import EXTENSION_URI, TaskStore
from hermes_backend import BACKEND_REF, HermesTaskBackend
import task_outcomes


def _enabled_refs(value=None):
    raw = os.environ.get("OC_TASK_ENABLED_BACKEND_REFS", "") if value is None else value
    if isinstance(raw, str):
        raw = raw.split(",")
    return frozenset(str(item).strip() for item in raw if str(item).strip())


def _receipts_enabled(value=None):
    raw = os.environ.get("OC_TASK_RECEIPTS_ENABLED", "0") if value is None else value
    return str(raw).strip().lower() in ("1", "true", "yes", "on")


def _sync_receipts(store, receipt_sync=None, enabled=None):
    if not _receipts_enabled(enabled):
        return {"ok": True, "enabled": False, "scanned": 0,
                "eligible": 0, "appended": 0, "deduped": 0, "skipped": 0}
    try:
        result = (receipt_sync or task_outcomes.sync)(store=store)
        return {"ok": True, "enabled": True, **result}
    except Exception as error:  # noqa: BLE001 -- Task maintenance remains independent
        return {"ok": False, "error": "%s: %s" % (type(error).__name__, str(error)[:180])}


def reconcile(store=None, authority=None, adapter=None, enabled_backend_refs=None,
              receipt_sync=None, receipts_enabled=None):
    store = store or TaskStore()
    enabled = _enabled_refs(enabled_backend_refs)
    if BACKEND_REF not in enabled:
        reclaimed = store.reclaim_expired()
        receipts = _sync_receipts(store, receipt_sync, receipts_enabled)
        return {"ok": receipts["ok"], "enabled": False, "scanned": 0, "synced": 0,
                "waiting": 0, "skipped": 0, "degraded": 0, "errors": [],
            "directAttemptsReclaimed": reclaimed["count"], "receipts": receipts}

    try:
        authority = authority or AuthoritySnapshot()
    except Exception as error:  # noqa: BLE001 -- receipts do not depend on backend authority
        reclaimed = store.reclaim_expired()
        receipts = _sync_receipts(store, receipt_sync, receipts_enabled)
        return {
            "ok": False, "enabled": True, "scanned": 0, "synced": 0,
            "waiting": 0, "skipped": 0, "degraded": 1,
            "errors": [{"error": "backend authority unavailable: %s" % type(error).__name__}],
            "directAttemptsReclaimed": reclaimed["count"], "receipts": receipts,
        }

    def board_resolver(project_ref):
        project = authority.projects[project_ref]
        return project.get("board") or project_ref[len("project://"):]

    adapter = adapter or HermesTaskBackend(board_resolver=board_resolver)
    cursor = None
    scanned = synced = waiting = skipped = degraded = 0
    errors = []
    while True:
        page = store.list(page_size=100, page_token=cursor)
        for task in page["tasks"]:
            backend_ref = ((task.get("metadata") or {}).get(EXTENSION_URI) or {}).get(
                "execution", {}).get("backendRef")
            if backend_ref != BACKEND_REF:
                continue
            scanned += 1
            try:
                binding = store.get_binding(task["id"], BACKEND_REF)
                if binding["state"] == "detached":
                    skipped += 1
                    continue
                result = (adapter.bind(store, task["id"])
                          if binding["state"] != "bound"
                          else adapter.sync(store, task["id"]))
                result_state = result["binding"]["state"]
                if result.get("error") or result_state in ("unknown", "failed"):
                    degraded += 1
                    errors.append({
                        "taskId": task["id"],
                        "error": str(result.get("error") or
                                     "binding remains %s" % result_state)[:200],
                    })
                elif result_state == "pending":
                    waiting += 1
                elif result_state == "detached":
                    skipped += 1
                else:
                    synced += 1
            except Exception as error:  # noqa: BLE001 -- one Task cannot abort the whole sweep
                degraded += 1
                errors.append({"taskId": task["id"],
                               "error": "%s: %s" % (type(error).__name__, str(error)[:160])})
        cursor = page.get("nextPageToken") or None
        if not cursor:
            break
    reclaimed = store.reclaim_expired()
    receipts = _sync_receipts(store, receipt_sync, receipts_enabled)
    return {"ok": degraded == 0 and receipts["ok"], "enabled": True,
            "scanned": scanned, "synced": synced,
            "waiting": waiting, "skipped": skipped, "degraded": degraded,
            "errors": errors[:20],
            "directAttemptsReclaimed": reclaimed["count"], "receipts": receipts}
