"""Deterministic Task maintenance for existing no-agent housekeeping."""

import os

from task_authorities import AuthoritySnapshot
from task_store import EXTENSION_URI, TaskStore
from hermes_backend import BACKEND_REF, HermesTaskBackend


def _enabled_refs(value=None):
    raw = os.environ.get("OC_TASK_ENABLED_BACKEND_REFS", "") if value is None else value
    if isinstance(raw, str):
        raw = raw.split(",")
    return frozenset(str(item).strip() for item in raw if str(item).strip())


def reconcile(store=None, authority=None, adapter=None, enabled_backend_refs=None):
    store = store or TaskStore()
    authority = authority or AuthoritySnapshot()
    enabled = _enabled_refs(enabled_backend_refs)
    if BACKEND_REF not in enabled:
        reclaimed = store.reclaim_expired()
        return {"ok": True, "enabled": False, "scanned": 0, "synced": 0,
                "waiting": 0, "skipped": 0, "degraded": 0, "errors": [],
                "directAttemptsReclaimed": reclaimed["count"]}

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
    return {"ok": degraded == 0, "enabled": True, "scanned": scanned, "synced": synced,
            "waiting": waiting, "skipped": skipped, "degraded": degraded,
            "errors": errors[:20],
            "directAttemptsReclaimed": reclaimed["count"]}
