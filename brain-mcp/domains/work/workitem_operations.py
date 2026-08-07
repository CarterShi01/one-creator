"""Shared WorkItem operations used by usecases and legacy service methods."""

import copy
import glob
import os

from workitem_errors import WorkItemConflict, WorkItemError, WorkItemValidationError


def open_with_root(service, draft, created_by_ref="principal://founder", request_id=None):
    created = service.create(draft, created_by_ref, request_id)
    manifest = created["workitem"]
    ref = service.contract.workitem_ref(manifest["project_ref"], manifest["id"])
    if not created["deduped"]:
        service._ensure_context_unit(manifest, created_by_ref)
    return {"workitem": service.bind_root(ref), "deduped": created["deduped"]}


def abandon_plan(service, workitem_ref, reason, actor="workitem-runtime"):
    note = str(reason or "").strip()
    if not note:
        raise WorkItemValidationError(
            "reason 必填:作废剩余计划要留下为什么(三个月后只有它解释得了这件事)。")
    manifest = service.store.get(workitem_ref)
    if manifest.get("status") != "active":
        raise WorkItemConflict("terminal WorkItem is immutable")
    board, root_id = service._card_parts(manifest)
    graph = service.kanban().subgraph(root_id, board=board)
    if graph.get("error"):
        raise WorkItemError(graph["error"])
    kanban = service.kanban()
    archived, failed = [], []
    rest = [c for c in (graph.get("cards") or [])
            if c["id"] != root_id and c["status"] not in ("done", "archived")]
    for card in sorted(rest, key=lambda item: (item["depth"], str(item["id"])), reverse=True):
        outcome = kanban.cancel(card["id"], board=board)
        (failed if (isinstance(outcome, dict) and outcome.get("error")) else archived).append(card["id"])
    done = kanban.complete(root_id, "手工达成 / 计划作废:%s" % note[:400], board=board)
    receipt = service._write_receipt(manifest, "canceled", actor,
                                     ["kanban://%s/%s" % (board, root_id)])
    return {
        "workitem_ref": workitem_ref,
        "abandoned": archived,
        "failed": failed,
        "root_id": root_id,
        "root_completed": not (isinstance(done, dict) and done.get("error")),
        "reason": note,
        "receipt": receipt,
        "note": "剩余 %d 张卡已作废,root 已收敛为 done —— 这件活现在可以 `workitem_accept` 盖章。"
                "作废是**退场态不是删除**,历史仍可查,但没有取消归档的回路。" % len(archived),
    }


def cancel(service, workitem_ref, expected_revision, actor="workitem-runtime"):
    manifest = service.store.get(workitem_ref)
    if manifest["revision"] != expected_revision:
        raise WorkItemConflict("WorkItem revision changed")
    if manifest["status"] != "active":
        raise WorkItemConflict("terminal WorkItem is immutable")
    board, card_id = service._card_parts(manifest)
    result = service.kanban().cancel_subgraph(card_id, board=board)
    if result.get("error") or result.get("failed"):
        raise WorkItemError(result.get("error") or "failed to archive Cards: %s" % result["failed"])
    candidate = copy.deepcopy(manifest)
    candidate["status"] = "canceled"
    candidate["revision"] += 1
    candidate["updated_at"] = service.clock()
    service._validate(candidate)
    saved = service.store.replace(workitem_ref, candidate, expected_revision)
    receipt = service._write_receipt(
        saved, "canceled", actor, [saved["runtime"]["root_card_ref"]])
    return {"workitem": saved, "execution": result, "receipt": receipt}


def harvest_summary(service, manifest):
    summary = {"documents": [], "harvest": {}, "pending": [],
               "long_term_count": 0, "blocking": False}
    state = service.context_state(manifest)
    summary["root_ref"] = state["root_ref"]
    unit = state.get("unit")
    if not unit or not os.path.isdir(unit):
        summary["reason"] = state.get("reason")
        return summary
    grouped = {name: [] for name in service.HARVEST_DESTINATIONS}
    for path in sorted(glob.glob(os.path.join(unit, "**", "*.md"), recursive=True)):
        front = service._frontmatter(path)
        if not front:
            continue
        name = os.path.relpath(path, unit).replace(os.sep, "/")
        entries = [e for e in (front.get("harvest") or []) if isinstance(e, str)]
        summary["documents"].append({"file": name, "doc": front.get("doc"),
                                     "status": front.get("status"),
                                     "harvest_count": len(entries)})
        if front.get("status") not in ("done", "integrated") and not entries:
            summary["pending"].append("%s(status=%s)" % (name, front.get("status")))
        for entry in entries:
            destination, _, body = entry.partition(":")
            grouped.setdefault(destination.strip(), []).append(
                {"file": name, "note": body.strip()})
    summary["harvest"] = {k: v for k, v in grouped.items() if v}
    summary["long_term_count"] = sum(
        len(grouped.get(name) or []) for name in service.LONG_TERM)
    return summary


def accept(service, workitem_ref, artifact_index_ref, expected_revision,
           actor="workitem-runtime"):
    manifest = service.store.get(workitem_ref)
    if manifest["revision"] != expected_revision:
        raise WorkItemConflict("WorkItem revision changed")
    if manifest["status"] != "active":
        raise WorkItemConflict("terminal WorkItem is immutable")
    board, card_id = service._card_parts(manifest)
    observation = service.kanban().card_observation(card_id, board=board)
    if observation.get("error") or (observation.get("card") or {}).get("status") != "done":
        raise WorkItemConflict("root Card must be done before WorkItem acceptance")
    project_slug = manifest["project_ref"][len("project://"):]
    if not artifact_index_ref.startswith(("work://%s/" % project_slug,
                                          "repo://%s/" % project_slug)):
        raise WorkItemValidationError("Artifact Index must belong to the WorkItem Project")
    index = service.artifact_loader(artifact_index_ref)
    errors = service.contract.artifact_index_errors(index)
    if errors:
        raise WorkItemValidationError("; ".join(errors))
    if index.get("workitem_ref") != workitem_ref:
        raise WorkItemValidationError("Artifact Index belongs to another WorkItem")
    candidate = copy.deepcopy(manifest)
    candidate["artifact_index_ref"] = artifact_index_ref
    candidate["status"] = "accepted"
    candidate["revision"] += 1
    candidate["updated_at"] = service.clock()
    service._validate(candidate)
    saved = service.store.replace(workitem_ref, candidate, expected_revision)
    receipt = service._write_receipt(
        saved, "accepted", actor,
        [saved["runtime"]["root_card_ref"], artifact_index_ref])
    try:
        harvest = harvest_summary(service, saved)
    except Exception as error:  # noqa: BLE001
        harvest = {"error": "%s: %s" % (type(error).__name__, error)}
    return {"workitem": saved, "receipt": receipt, "harvest": harvest}
