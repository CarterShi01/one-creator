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

        # 损坏隔离(ADR 0097 后改写):真相源从"一件一 YAML"变成 oc.db 的一行,
        # 所以"损坏"的物理形态也变了 —— 从"目录里多一个坏 YAML"变成"某一行的 doc 读不出来"。
        # **被守的性质一个字没变**:一条坏的不许把整次 list() 拖垮,它只该出现在 errors 里。
        # (往 projects/ 里丢一个坏 YAML 现在不再是损坏,而是一个没人认领的文件 ——
        #  它连真相源都不是,所以 list() 看不见它是**正确**行为,不是回归。)
        import oc_store as _oc_store
        broken_store = WorkItemStore(root=root)
        with _oc_store.connect_closing(broken_store._db) as _conn:
            with _oc_store.txn(_conn):
                _conn.execute(
                    "INSERT INTO workitem(ref,id,project,status,owner,board_ref,root_card_ref,"
                    " binding_state,revision,created_at,updated_at,doc)"
                    " VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                    ("workitem://one-creator/wi_broken", "wi_broken", "one-creator",
                     "active", "founder", None, None, None, 1,
                     "2026-07-30T00:00:00Z", "2026-07-30T00:00:00Z", "{not json"))
        listed = WorkItemStore(root=root).list("project://one-creator")
        assert len(listed["items"]) == 1 and len(listed["errors"]) == 1, listed
        assert listed["errors"][0]["ref"] == "workitem://one-creator/wi_broken"
        assert WorkItemStore(root=root).get(ref)["revision"] == 3
        # 坏行清掉,后面的用例(跨 project 同 id)不受它干扰
        with _oc_store.connect_closing(broken_store._db) as _conn:
            with _oc_store.txn(_conn):
                _conn.execute("DELETE FROM workitem WHERE id='wi_broken'")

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
        duplicate["runtime"]["board_ref"] = "kanban://other/%s-test" % item["id"]
        store.create(duplicate)
        try:
            store.get_by_id(item["id"])
            raise AssertionError("global WorkItem id collision must fail closed")
        except WorkItemCorrupt:
            pass
        # 导出仍走 temp+rename(`atomic_file`),所以"不留临时文件"这条守卫仍然有意义,
        # 只是前缀从旧实现的 `.workitem-` 换成了 `.atomic-`。
        export_dir = os.path.join(root, "one-creator", "workitems")
        assert not [name for name in os.listdir(export_dir) if name.startswith(".atomic-")]
        # 写时即时导出(ADR 0097 §7.2):磁盘上必须始终有一份最新的可读副本 ——
        # 它既是备份,也是回滚路径。少了这条断言,导出漏了不会有任何信号。
        exported = os.path.join(export_dir, item["id"] + ".yaml")
        assert os.path.isfile(exported), exported
        import yaml as _yaml
        with open(exported, encoding="utf-8") as _stream:
            assert _yaml.safe_load(_stream) == store.get(ref)
        _check_record_planner()
        print("PASS WorkItemStore atomic create/CAS/restart/corruption isolation + planner_ref"
              " + 写时导出")
        return 0
    finally:
        shutil.rmtree(root, ignore_errors=True)


def _check_record_planner():
    """`WorkItemService.record_planner`(ADR 0089 ③):写一次 · 幂等 · 不可被 patch。"""
    import workitem_citizen_store
    import workitem_service

    from workitem.manager import WorkItemManager, configure_ports
    from workitem.model import WorkItem

    root = tempfile.mkdtemp(prefix="oc-workitem-planner-")
    try:
        store = WorkItemStore(root=root)
        item = fixture()
        store.create(item)
        ref = "workitem://one-creator/%s" % item["id"]
        # 空 authority → 只跑 schema/registry 校验,不需要真的项目/roster 注册表。
        service = workitem_service.WorkItemService(store=store, authority_provider=dict)
        # ★ 2026-08-11 · G8:`workitem_service.record_planner` 已删,继任者是公民。
        #   只接这个写要的两个端口(clock + store)—— 溯源不碰看板/回执。
        WorkItem.__store__.bind(workitem_citizen_store.WorkItemRows(store=store))
        configure_ports(clock=service.clock)
        manager = WorkItemManager()

        def stamp(planner):
            return manager.invoke("record_planner", ref, planner_ref=planner)["entry"]

        stamped = stamp("agent://cc-opus")
        assert stamped["planner_ref"] == "agent://cc-opus"
        assert stamped["revision"] == 2, stamped["revision"]

        # 幂等:同一个规划者重复写(重试 / 重复落卡是常态)**不涨 revision** ——
        # 否则每次重试都白撞一次别人的 expected_revision。
        again = stamp("agent://cc-opus")
        assert again["revision"] == 2, again["revision"]

        # 重拆 → 换人,revision 才涨。
        assert stamp("agent://hermes-aux")["revision"] == 3

        # 它是**溯源**不是业务字段:`workitem_update` 的 patch 面不收它。
        # 少了这条,谁都能把「谁拆的」改成任何人,溯源就不再是溯源。
        # ★ 2026-08-10 · G8:`workitem_service.update` 已删,白名单的真相源变成
        #   `@write(fields=)`。断言从「跑一次看它拒」改成**盯声明** ——
        #   在公民里,不在 `fields=` 的字段根本进不了方法签名,连"试着传"都不成立。
        #   这比原来强:原来验的是运行期拦得住,现在验的是**表达不出来**。
        from workitem.manager import WorkItemManager                  # noqa: PLC0415
        editable = dict(WorkItemManager.methods())["workitem_update"].__operation__.patch_fields
        assert "planner_ref" not in editable, sorted(editable)
    finally:
        shutil.rmtree(root, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
