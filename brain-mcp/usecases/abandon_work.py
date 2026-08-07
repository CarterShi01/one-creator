"""Use cases for abandoning or canceling WorkItems."""

import copy

from workitem_errors import WorkItemConflict, WorkItemError, WorkItemValidationError


def run_abandon_plan(service, workitem_ref, reason, actor="workitem-runtime"):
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


def run_cancel(service, workitem_ref, expected_revision, actor="workitem-runtime"):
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
