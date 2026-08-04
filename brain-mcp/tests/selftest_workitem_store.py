#!/usr/bin/env python3
"""Offline atomicity, CAS, corruption isolation, and restart tests for WorkItemStore."""

import copy
import os
import runpy
import shutil
import sys
import tempfile
import threading


HERE = os.path.dirname(os.path.abspath(__file__))
BRAIN = os.path.dirname(HERE)
REPO = os.path.dirname(BRAIN)
sys.path.insert(0, BRAIN)
import _paths  # noqa: F401,E402
from workitem_errors import WorkItemConflict, WorkItemCorrupt  # noqa: E402
from workitem_store import IDENTITY_FIELDS, WorkItemStore  # noqa: E402


def fixture():
    module = runpy.run_path(os.path.join(
        REPO, "workitem", "workitem-ops", "validate_workitems.py"))
    return module["fixture"]()


def main():
    root = tempfile.mkdtemp(prefix="oc-workitem-store-")
    try:
        store = WorkItemStore(root=root)
        item = fixture()
        ref = "workitem://one-creator/%s" % item["id"]
        created = store.create(item)
        assert created == item and store.get(ref) == item
        assert store.get_by_id(item["id"]) == item
        try:
            store.create(item)
            raise AssertionError("duplicate create must conflict")
        except WorkItemConflict:
            pass

        replacement = copy.deepcopy(item)
        replacement["title"] = "Updated"
        replacement["revision"] = 2
        replacement["updated_at"] = "2026-07-30T00:01:00Z"
        saved = store.replace(ref, replacement, expected_revision=1)
        assert saved["title"] == "Updated" and store.get(ref)["revision"] == 2
        try:
            store.replace(ref, replacement, expected_revision=1)
            raise AssertionError("stale replace must conflict")
        except WorkItemConflict:
            pass

        changed_identity = copy.deepcopy(replacement)
        changed_identity["created_by_ref"] = "principal://other"
        changed_identity["revision"] = 3
        try:
            store.replace(ref, changed_identity, expected_revision=2)
            raise AssertionError("identity mutation must conflict")
        except WorkItemConflict:
            pass

        outcomes = []

        def update(title):
            candidate = copy.deepcopy(saved)
            candidate["title"] = title
            candidate["revision"] = 3
            candidate["updated_at"] = "2026-07-30T00:02:00Z"
            try:
                store.replace(ref, candidate, expected_revision=2)
                outcomes.append("saved")
            except WorkItemConflict:
                outcomes.append("conflict")

        threads = [threading.Thread(target=update, args=("A",)),
                   threading.Thread(target=update, args=("B",))]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        assert sorted(outcomes) == ["conflict", "saved"], outcomes

        corrupt_path = os.path.join(root, "one-creator", "workitems", "wi_broken.yaml")
        with open(corrupt_path, "w", encoding="utf-8") as stream:
            stream.write("schema_version: [not-an-object\n")
        listed = WorkItemStore(root=root).list("project://one-creator")
        assert len(listed["items"]) == 1 and len(listed["errors"]) == 1
        assert WorkItemStore(root=root).get(ref)["revision"] == 3

        # ── planner_ref(ADR 0089 ③)—— 溯源字段的四条边界,逐条钉住 ────────────────
        # fixture 本身**没有** planner_ref,所以上面每一次 get/replace 都已经顺带证明了
        # 「0089 之前写的存量清单仍然读得出来」。这正是它不进 schema `required` 的理由:
        # `store.get()` 每次读都重新校验 manifest,设成必填 = 磁盘上每一件旧活下次读就变
        # WorkItemCorrupt,整体冻死。**缺席 = 从没被拆过**,与显式 null 可区分,别去补齐它。
        assert "planner_ref" not in item

        # ① 不是 identity:规划者**可变**(重拆就换人)。进了冻结集就再也改不动,
        #    「可插拔规划器」只在第一次成立。这条断言就是那个冻结集的负向守卫。
        assert "planner_ref" not in IDENTITY_FIELDS, sorted(IDENTITY_FIELDS)
        planned = copy.deepcopy(WorkItemStore(root=root).get(ref))
        planned["planner_ref"] = "agent://cc-opus"
        planned["revision"] = 4
        planned["updated_at"] = "2026-08-04T00:00:00Z"
        stamped = store.replace(ref, planned, expected_revision=3)
        assert stamped["planner_ref"] == "agent://cc-opus"

        # ② 换规划者必须真的换得掉 —— 同一件活重拆一次就是另一个 planner。
        replanned = copy.deepcopy(stamped)
        replanned["planner_ref"] = "agent://hermes-aux"
        replanned["revision"] = 5
        replanned["updated_at"] = "2026-08-04T00:01:00Z"
        assert store.replace(ref, replanned, 4)["planner_ref"] == "agent://hermes-aux"

        # ③ 不复用 created_by_ref:owner 是租户不变式(恰好一个、永不共享),
        #    planner 是能力绑定。换了两轮 planner,owner 一个字没动 ——
        #    这正是「A 帮 B 拆 B 的活」那个场景,合并两个字段就表达不了它。
        assert store.get(ref)["created_by_ref"] == "principal://founder"

        # ④ owner 仍然改不了(identity 冻结集没被这次改动打开)。
        steal = copy.deepcopy(store.get(ref))
        steal["created_by_ref"] = "principal://thief"
        steal["revision"] = 6
        try:
            store.replace(ref, steal, expected_revision=5)
            raise AssertionError("planner_ref 放开后 created_by_ref 必须仍是冻结的")
        except WorkItemConflict:
            pass

        duplicate = copy.deepcopy(item)
        duplicate["project_ref"] = "project://other"
        duplicate["context"]["root_ref"] = "repo://other/docs/work/%s-test" % item["id"]
        duplicate["runtime"]["board_ref"] = "kanban://other"
        store.create(duplicate)
        try:
            store.get_by_id(item["id"])
            raise AssertionError("global WorkItem id collision must fail closed")
        except WorkItemCorrupt:
            pass
        assert not [name for name in os.listdir(os.path.dirname(corrupt_path))
                    if name.startswith(".workitem-")]
        _check_record_planner()
        print("PASS WorkItemStore atomic create/CAS/restart/corruption isolation + planner_ref")
        return 0
    finally:
        shutil.rmtree(root, ignore_errors=True)


def _check_record_planner():
    """`WorkItemService.record_planner`(ADR 0089 ③):写一次 · 幂等 · 不可被 patch。"""
    import workitem_service
    from workitem_errors import WorkItemValidationError

    root = tempfile.mkdtemp(prefix="oc-workitem-planner-")
    try:
        store = WorkItemStore(root=root)
        item = fixture()
        store.create(item)
        ref = "workitem://one-creator/%s" % item["id"]
        # 空 authority → 只跑 schema/registry 校验,不需要真的项目/roster 注册表。
        service = workitem_service.WorkItemService(store=store, authority_provider=dict)

        stamped = service.record_planner(ref, "agent://cc-opus")
        assert stamped["planner_ref"] == "agent://cc-opus"
        assert stamped["revision"] == 2, stamped["revision"]

        # 幂等:同一个规划者重复写(重试 / 重复落卡是常态)**不涨 revision** ——
        # 否则每次重试都白撞一次别人的 expected_revision。
        again = service.record_planner(ref, "agent://cc-opus")
        assert again["revision"] == 2, again["revision"]

        # 重拆 → 换人,revision 才涨。
        assert service.record_planner(ref, "agent://hermes-aux")["revision"] == 3

        # 它是**溯源**不是业务字段:`workitem_update` 的 patch 面不收它。
        # 少了这条,谁都能把「谁拆的」改成任何人,溯源就不再是溯源。
        assert "planner_ref" not in workitem_service.UPDATE_FIELDS
        try:
            service.update(ref, {"planner_ref": "agent://liar"}, 3)
            raise AssertionError("planner_ref 必须不是 business-editable 字段")
        except WorkItemValidationError:
            pass
    finally:
        shutil.rmtree(root, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())