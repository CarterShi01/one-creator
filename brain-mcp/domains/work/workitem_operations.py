"""Shared WorkItem operations used by usecases and legacy service methods."""

import copy
import glob
import os

import workitem_model
from workitem_errors import WorkItemConflict, WorkItemError, WorkItemValidationError


def open_with_root(service, draft, created_by_ref="principal://founder", request_id=None):
    """建 WorkItem 并绑上它的 Hermes root Card。

    ★ 2026-08-10(ADR 0103 · G8):`workitem_service.create` 已删,这里改成
    **纯委派**到 `workitem.manager.workitem_create` —— 那个方法本身就是
    「建 + context_unit + bind_root」三步,与本函数原来手写的三步逐字对应。

    `service` 留在签名里只为**向后兼容调用方**;端口接线是组装层的活
    (`app/wiring.wire_workitem_citizen`),这里不接。

    ⚠️ `request_id=None` 时**这里补一个** —— 公民要求它是 UUID(id 由
    `uuid5(created_by, request_id)` 推出,那正是幂等的根)。补随机值保住旧语义:
    不给 request_id 就是"每次都建新的",本来也没有去重可言。
    """
    import uuid                                                # noqa: PLC0415

    import citizen_reflect as reflect                          # noqa: PLC0415
    from workitem.manager import WorkItemManager                # noqa: PLC0415

    # 未知键**当场拒**(不是悄悄丢)—— 沿用旧 `compile()` 的同一份白名单
    # `workitem_model.CREATE_FIELDS`,不在这里再抄一遍(抄了就会漂)。
    # 缺必填不在这里判:公民的字段声明自己会拒,判两遍就是两份真相。
    unknown = sorted(set(draft or {}) - workitem_model.CREATE_FIELDS)
    if unknown:
        raise WorkItemValidationError("unknown WorkItem fields: %s" % unknown)
    args = {name: value for name, value in (draft or {}).items()}
    return reflect.call_write(WorkItemManager, "workitem_create", {
        **args,
        "request_id": request_id or str(uuid.uuid4()),
        "created_by_ref": created_by_ref,
    })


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
