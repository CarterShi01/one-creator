#!/usr/bin/env python3
"""Offline WorkItem draft, authority, idempotency, and business-update tests."""

import copy
import os
import shutil
import sys
import tempfile


HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import _paths  # noqa: F401,E402
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))   # 仓根
from domain import ConflictError, InvariantError  # noqa: E402
from workitem_service import WorkItemService  # noqa: E402
from workitem_store import WorkItemStore  # noqa: E402


REQUEST_ID = "7195853d-f6f1-4b98-a17a-5ca750e40b5d"


def authority():
    return {
        "project_refs": {"project://one-creator"},
        "goal_refs": {"goal://ship"},
        "role_refs": {"agent://cto", "agent://dev", "agent://qa"},
        "hand_refs": {"hand://cc-core", "hand://hermes-core"},
        "workflow_refs": {"workflow://cross-validate"},
        "board_refs_by_project": {"project://one-creator": "kanban://one-creator"},
    }


def draft():
    return {
        "title": "Ship Context Reader",
        "objective": "Provide scoped Context reads",
        "project_ref": "project://one-creator",
        "goal_refs": ["goal://ship"],
        "success_criteria": ["reader passes"],
        "constraints": ["Hermes remains Task authority"],
        "labels": {
            "kind": "feature", "intent": "build", "source": "founder",
            "impact": "medium", "urgency": "normal", "risk": "low",
            "horizon": "this-cycle", "tags": ["context"],
        },
        "execution_policy": {
            "coordinator_role_ref": "agent://cto",
            "required_role_refs": ["agent://dev"],
            "allowed_role_refs": ["agent://cto", "agent://dev", "agent://qa"],
            "preferred_hand_refs": ["hand://cc-core"],
            "allowed_hand_refs": ["hand://cc-core"],
            "workflow_ref": "workflow://cross-validate",
        },
    }


def _citizen_create(service):
    """本文件测的是**建**本身,不是绑 —— 所以 `bind_root` 端口接一个原样返回的桩。

    ★ 2026-08-10 · G8:`workitem_service.create` 已删,继任者
    `workitem.manager.workitem_create`。那个方法是「建 + context_unit + bind_root」
    三步,而**绑**有它自己的红绿例(`selftest_workitem_root`,连失败恢复一起测)。
    这里把绑桩掉,断言才落在建的产出上,不被另一个关注点污染。
    """
    import workitem_citizen_store                              # noqa: PLC0415

    from workitem.manager import WorkItemManager, configure_ports   # noqa: PLC0415
    from workitem.model import WorkItem                         # noqa: PLC0415
    WorkItem.__store__.bind(workitem_citizen_store.WorkItemRows(store=service.store))
    configure_ports(clock=service.clock, authorities=service.authority_provider,
                    context_unit=lambda manifest, by: None,
                    bind_root=lambda ref: WorkItem.get(ref).to_dict())
    manager = WorkItemManager()

    def create(draft, request_id=None):
        import uuid                                             # noqa: PLC0415
        return manager.invoke("workitem_create",
                              request_id=request_id or str(uuid.uuid4()),
                              created_by_ref="principal://founder", **draft)
    return create


def main():
    root = tempfile.mkdtemp(prefix="oc-workitem-service-")
    try:
        service = WorkItemService(
            WorkItemStore(root=root), authority_provider=authority,
            clock=lambda: "2026-07-30T00:00:00Z")
        create = _citizen_create(service)
        first = create(draft(), request_id=REQUEST_ID)
        assert first["deduped"] is False
        item = first["workitem"]
        ref = "workitem://one-creator/%s" % item["id"]
        # 新建的活落 `work://`(中心 Memory 空间);存量 `repo://` 仍合法但不再生成。
        assert item["context"]["root_ref"].startswith(
            "work://one-creator/%s-" % item["id"]), item["context"]["root_ref"]
        # 一个 WorkItem 一块板(ADR 0087 修订):板**就是** WorkItem 自己的 Context 单元
        # (backlog_dir 嵌在 unit_dir 里,ADR 0110 §4-3)——所以 board_ref 的路径部分
        # 必须与 context.root_ref 的路径部分逐字相同(只换 scheme)。
        # 2026-08-11 订正(ADR 0112 收尾复查发现):这条原来断言 `board_ref` = 单段
        # `kanban://<id>`,与 `context.root_ref` 的单元名(`<id>-<title_slug>`)不是
        # 同一个单元 —— 那正是让每一件 WorkItem 都绑不上 root 卡的根因。
        expected_unit = item["context"]["root_ref"][len("work://one-creator/"):]
        assert item["runtime"] == {
            "board_ref": "kanban://one-creator/%s" % expected_unit,
            "root_card_ref": None, "binding_state": "pending", "last_error": None}
        # ★ storage-convergence M3:context 只剩**身份 + revision**。
        #   位置四字段(origin_hand_ref/locations/shared_at/shared_revision)已删除 ——
        #   Memory 中心化之后位置是**常量**,而那四个字段存在的唯一理由是"位置是状态"。
        #   这条断言从"它们是空的"改成"它们不存在",两者语义不同:前者允许复活,后者不允许。
        assert set(item["context"]) == {"root_ref", "revision"}, item["context"]
        again = create(draft(), request_id=REQUEST_ID)
        assert again["deduped"] is True and again["workitem"]["id"] == item["id"]
        changed = draft(); changed["title"] = "Different request body"
        try:
            create(changed, request_id=REQUEST_ID)
            raise AssertionError("same request id with different draft must conflict")
        # 公民抛 `ConflictError`(旧 service 是 `WorkItemConflict`)—— 语义一致:
        # 同一个 request_id 配不同的正文,不是重放,是撞车。
        except ConflictError:
            pass

        invalid = draft()
        invalid["execution_policy"] = copy.deepcopy(invalid["execution_policy"])
        invalid["execution_policy"]["allowed_hand_refs"] = ["hand://missing"]
        try:
            create(invalid)
            raise AssertionError("unknown Hand must fail")
        except InvariantError:
            pass

        # ★ 2026-08-10 · G8:`workitem_service.update` 已删,这三条断言随之搬家。
        #   **不是丢覆盖** —— 同样的三条性质在公民自己的红绿例里,而且更全:
        #     `workitem/workitem-ops/selftest_manager.py`
        #       ④ 改中了 + revision 前进一格 + **没给的字段一个没丢**(合并语义)
        #       ④ 执行绑定(`runtime`)没被客户端碰到
        #       ⑤ CAS 过期 → ConflictError
        #   在那里验才对:被验的东西现在住在那儿,验它就该在真正的实现上验。

        # ── 存量 WorkItem 必须仍可变更 ────────────────────────────────────────
        # Hermes 没有跨板搬卡的原语,所以老记录的 root card 永远在项目板上,
        # 混合模式是**永久**的。板归属判据若写成等式,这些记录会在每次
        # update/accept/cancel 上校验失败 —— 即整体冻死。这条守的就是那个。
        legacy = service.store.get(ref)
        legacy = copy.deepcopy(legacy)
        legacy["runtime"]["board_ref"] = "kanban://one-creator"
        legacy["revision"] += 1
        errors = service.contract.validation_errors(legacy, **authority())
        assert not errors, "legacy 项目板记录必须仍然合法: %s" % errors

        # 而第三种板(既不是自己的、也不是项目的)仍要被拦住
        rogue = copy.deepcopy(legacy)
        rogue["runtime"]["board_ref"] = "kanban://someone-elses-board"
        assert service.contract.validation_errors(rogue, **authority()), \
            "无关的板必须被拒绝"

        print("PASS WorkItemService compile/authority/idempotency/update/legacy-board")
        return 0
    finally:
        shutil.rmtree(root, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())