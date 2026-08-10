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


# `cancel` 删于 2026-08-10(ADR 0103 · G8)—— 继任者 `workitem.manager.workitem_cancel`。


def _orphan_errors(subject):
    """孤儿闸的规则住**声明侧**(`context/api.py::orphan_errors`),这里只转发。

    声明侧不可达时返回 `[]` —— 刻意的:闸缺席不该把关单也一起打死,
    而 `--carriers` 那道 CI 门已经在提交前守住同一批声明(两道,不减)。
    """
    try:
        import os                                             # noqa: PLC0415
        import sys                                            # noqa: PLC0415
        here = os.path.dirname(os.path.abspath(__file__))
        repo = os.path.dirname(os.path.dirname(os.path.dirname(here)))
        if repo not in sys.path:
            sys.path.insert(0, repo)
        from context import api                               # noqa: PLC0415
        return api.orphan_errors(subject)
    except Exception:                                         # noqa: BLE001
        return []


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


# `accept` 删于 2026-08-10(ADR 0103 · G8)—— 继任者 `workitem.manager.workitem_accept`。
