#!/usr/bin/env python3
"""Offline WorkItem root-Card saga, graph view, cancel, and acceptance tests."""

import copy
import os
import shutil
import sys
import tempfile


HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import _paths  # noqa: F401,E402
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))   # 仓根:公民在这里
from domain import ConflictError, InvariantError  # noqa: E402
from workitem_errors import WorkItemError, WorkItemValidationError  # noqa: E402
from workitem_service import WorkItemService  # noqa: E402
from workitem_store import WorkItemStore  # noqa: E402
from selftest_workitem_service import REQUEST_ID, authority, draft  # noqa: E402


class FakeKanban:
    def __init__(self):
        self.cards = {}
        self.create_calls = 0
        self.cancel_calls = 0
        self.cancel_error = None

    def ensure_board(self, slug):
        """`bind_root` 建卡前的板初始化(ADR 0112 收尾复查补的一步)。假板永远"已存在"。"""
        return {"ok": True, "already": True}

    def board_known(self, slug):
        return True

    def find_by_created_by(self, marker, board=None, include_archived=True):
        return {"cards": [dict(card) for card in self.cards.values()
                          if card.get("created_by") == marker]}

    def create(self, title, assignee=None, body=None, board=None, created_by=None,
               idempotency_key=None, triage=False, **_kwargs):
        existing = next((card for card in self.cards.values()
                         if card.get("idempotency_key") == idempotency_key), None)
        if existing:
            return {"ok": True, "id": existing["id"]}
        self.create_calls += 1
        card_id = str(40 + self.create_calls)
        self.cards[card_id] = {
            "id": card_id, "title": title, "assignee": assignee, "body": body,
            "status": "triage" if triage else "ready", "created_by": created_by,
            "idempotency_key": idempotency_key,
        }
        return {"ok": True, "id": card_id}

    def subgraph(self, root_id, board=None):
        root = self.cards.get(str(root_id))
        if root is None:
            return {"error": "missing"}
        return {"cards": [
            {"id": root["id"], "status": root["status"], "assignee": root["assignee"]},
            {"id": "child", "status": "done", "assignee": "dev"},
        ], "truncated": False}

    def cancel_subgraph(self, root_id, board=None):
        self.cancel_calls += 1
        if self.cancel_error:
            return {"error": self.cancel_error}
        self.cards[str(root_id)]["status"] = "archived"
        return {"ok": True, "archived": [str(root_id)], "failed": []}

    def card_observation(self, root_id, board=None):
        card = self.cards.get(str(root_id))
        return {"card": dict(card)} if card else {"error": "missing"}


def artifact_index(workitem_ref, unit):
    return {
        "schema_version": 1,
        "workitem_ref": workitem_ref,
        "artifacts": [{
            "artifact_id": "reader", "title": "Reader",
            "producer_card_ref": "kanban://one-creator/%s/41" % unit,
            "producer_role_ref": "agent://dev",
            "refs": ["repo://one-creator/reader.py"],
            "summary": "implemented", "verified_by_refs": [],
        }],
    }


def make_service(root, kanban, artifact_loader=None, receipt_writer=None):
    receipts = []

    def load_index(ref):
        prefix = "work://one-creator/"
        if not ref.startswith(prefix):
            raise AssertionError("unexpected Artifact Index ref")
        unit = ref[len(prefix):].split("/", 1)[0]
        workitem_id = unit.split("-", 1)[0]
        return artifact_index("workitem://one-creator/%s" % workitem_id, unit)

    def write_receipt(*args, **kwargs):
        receipts.append((args, kwargs))
        return {"ok": True, "deduped": False, "ref": "records://workitem"}

    runtime = WorkItemService(
        WorkItemStore(root=root), authority_provider=authority,
        clock=lambda: "2026-07-30T00:00:00Z", kanban=kanban,
        artifact_loader=artifact_loader or load_index,
        receipt_writer=receipt_writer or write_receipt)
    runtime.test_receipts = receipts
    return runtime


def _citizen(service):
    """把公民接到这份 service 上,**用线上那一套接线**(`app/wiring.wire_workitem_citizen`)。

    ★ 2026-08-10 · G8:`workitem_service.{accept,cancel}` 与
    `workitem_operations.{accept,cancel}` 已删,继任者是
    `workitem.manager.workitem_{accept,cancel}`(@transition)。

    端口是**进程级**的,所以每次换 service 都要重接一次 —— 本文件有五份
    service(各带自己的临时 store / 假看板 / 假回执),用之前先接。
    """
    import wiring                                              # noqa: PLC0415
    wiring.wire_workitem_citizen(service=service)
    from workitem.manager import WorkItemManager                # noqa: PLC0415
    return WorkItemManager()


def _wire(service):
    """接线后把 service 原样返回,好写成 `_wire(svc).create_with_root(...)`。"""
    _citizen(service)
    return service


def _artifact_ref(item):
    return "%s/artifact-index.yaml" % item["context"]["root_ref"]


def _unbind(service, item):
    """把一条已绑的 WorkItem 复位成"未绑" —— 只动 `runtime`,别的不碰。"""
    ref = "workitem://one-creator/%s" % item["id"]
    row = copy.deepcopy(service.store.get(ref))
    row["runtime"] = {"board_ref": row["runtime"]["board_ref"], "root_card_ref": None,
                      "binding_state": "pending", "last_error": None}
    row["revision"] += 1
    service.store.replace(ref, row, row["revision"] - 1)


def main():
    root = tempfile.mkdtemp(prefix="oc-workitem-root-")
    try:
        kanban = FakeKanban()
        runtime = make_service(root, kanban)
        result = _wire(runtime).create_with_root(draft(), request_id=REQUEST_ID)
        item = result["workitem"]
        ref = "workitem://one-creator/%s" % item["id"]
        assert item["runtime"]["binding_state"] == "bound"
        # Board 与 Context/Storage Work Unit 共用同一 project/unit。
        assert item["runtime"]["board_ref"] == item["context"]["root_ref"].replace(
            "work://", "kanban://", 1)
        assert item["runtime"]["root_card_ref"] == "%s/41" % item["runtime"]["board_ref"]
        assert kanban.create_calls == 1
        again = _wire(runtime).create_with_root(draft(), request_id=REQUEST_ID)
        assert again["deduped"] is True and kanban.create_calls == 1
        assert again["workitem"]["runtime"]["root_card_ref"] == item["runtime"]["root_card_ref"]
        view = runtime.view(ref)
        assert view["execution"]["total"] == 2
        assert view["execution"]["role_refs"] == ["agent://cto", "agent://dev"]

        canceled = _citizen(runtime).invoke(
            "workitem_cancel", ref, expected_revision=item["revision"])
        assert canceled["workitem"]["status"] == "canceled" and kanban.cancel_calls == 1
        assert canceled["receipt"]["ok"] is True and len(runtime.test_receipts) == 1

        # 绑 root 的 saga 可能在“卡已落、binding 尚未持久化”之间失败。failed 是
        # durable recovery state，不该反过来让 workitem_cancel 永远因 root_ref=None
        # 被 validation 锁死；取消先按 marker 收掉半成品卡，再迁 WorkItem。
        failed_root = tempfile.mkdtemp(prefix="oc-workitem-failed-bind-cancel-")
        try:
            failed_kanban = FakeKanban()
            failed_runtime = make_service(failed_root, failed_kanban)
            failed_item = _wire(failed_runtime).create_with_root(
                draft(), request_id="1c156be6-8af4-4a7c-b849-8ed4dd80bb5f")["workitem"]
            failed_ref = "workitem://one-creator/%s" % failed_item["id"]
            row = copy.deepcopy(failed_runtime.store.get(failed_ref))
            row["runtime"].update({"binding_state": "failed", "root_card_ref": None,
                                   "last_error": "BacklogUnavailable"})
            row["revision"] += 1
            failed_runtime.store.replace(failed_ref, row, row["revision"] - 1)
            recovered_cancel = _citizen(failed_runtime).invoke(
                "workitem_cancel", failed_ref, expected_revision=row["revision"])
            assert recovered_cancel["workitem"]["status"] == "canceled", recovered_cancel
            assert failed_kanban.cancel_calls == 1, recovered_cancel
        finally:
            shutil.rmtree(failed_root, ignore_errors=True)

        # An indeterminate graph must leave business state active.
        cancel_root = tempfile.mkdtemp(prefix="oc-workitem-cancel-fail-")
        try:
            cancel_kanban = FakeKanban()
            cancel_runtime = make_service(cancel_root, cancel_kanban)
            cancel_item = _wire(cancel_runtime).create_with_root(
                draft(), request_id="2a2a2d09-dd95-487c-8984-302a630a90cb")["workitem"]
            cancel_ref = "workitem://one-creator/%s" % cancel_item["id"]
            cancel_kanban.cancel_error = "WorkItem graph exceeds cancellation limit"
            try:
                _citizen(cancel_runtime).invoke(
                    "workitem_cancel", cancel_ref, cancel_item["revision"])
                raise AssertionError("truncated graph must not commit cancellation")
            # 公民抛 `ConflictError`(旧实现是 `WorkItemError`)——「执行态与本次迁移
            # 不一致」,不是"服务挂了";见 domain kernel 选测 ⑩ 那道异常族闸。
            except ConflictError:
                pass
            assert cancel_runtime.store.get(cancel_ref)["status"] == "active"
        finally:
            shutil.rmtree(cancel_root, ignore_errors=True)

        # Card committed, manifest still pending: retry recovers by marker without duplicate create.
        root2 = tempfile.mkdtemp(prefix="oc-workitem-recover-")
        try:
            kanban2 = FakeKanban()
            runtime2 = make_service(root2, kanban2)
            # 同 marker 那段:这里要的前置是**卡已落、manifest 还没绑**。
            # 公民建完必然已绑,所以照常建再把 runtime 与假看板复位。
            pending = _wire(runtime2).create_with_root(
                draft(), request_id="a19d5d27-36fc-4e7f-b300-620cc6816f44")["workitem"]
            _unbind(runtime2, pending)
            kanban2.cards.clear()
            kanban2.create_calls = 0
            pending = runtime2.store.get("workitem://one-creator/%s" % pending["id"])
            marker = "oc-workitem:%s" % pending["id"]
            kanban2.create(pending["title"], assignee="cto", body="already committed",
                            board="one-creator", created_by=marker,
                            idempotency_key=marker, triage=True)
            recovered = runtime2.bind_root("workitem://one-creator/%s" % pending["id"])
            assert recovered["runtime"]["binding_state"] == "bound"
            assert kanban2.create_calls == 1
        finally:
            shutil.rmtree(root2, ignore_errors=True)

        # Archived or duplicate marker Cards are corruption, never a reason to create another root.
        for marker_case in ("archived", "duplicate"):
            marker_root = tempfile.mkdtemp(prefix="oc-workitem-marker-")
            try:
                marker_kanban = FakeKanban()
                marker_runtime = make_service(marker_root, marker_kanban)
                # ★ 2026-08-10 · G8:`workitem_service.create`(建而**不绑**)已删,
                #   而公民的 `workitem_create` 建完必然顺手 bind_root。
                #   这一段要的前置恰恰是**未绑**的 WorkItem —— 它测的是
                #   `bind_root` 自己遇到坏 marker 时 fail-closed,那条路
                #   (`_replace_runtime`)刻意没迁,得留着能测。
                #   所以:照常建(会绑一次),再把 runtime 与假看板**复位**成未绑,
                #   把前置逐字还原出来。比另留一个"建而不绑"的后门诚实。
                marker_item = _wire(marker_runtime).create_with_root(
                    draft(), request_id=("dd34f4aa-0d48-49db-b9d3-0c0839f4d71a"
                                         if marker_case == "archived"
                                         else "b2240e61-a86b-4ba9-b423-b80feb6a899b"))["workitem"]
                _unbind(marker_runtime, marker_item)
                marker_kanban.cards.clear()
                marker_kanban.create_calls = 0
                marker_item = marker_runtime.store.get(
                    "workitem://one-creator/%s" % marker_item["id"])
                marker_ref = "workitem://one-creator/%s" % marker_item["id"]
                marker = "oc-workitem:%s" % marker_item["id"]
                marker_kanban.create(
                    marker_item["title"], board="one-creator", created_by=marker,
                    idempotency_key=marker, triage=True)
                if marker_case == "archived":
                    marker_kanban.cards["41"]["status"] = "archived"
                else:
                    duplicate = dict(marker_kanban.cards["41"])
                    duplicate["id"] = "42"
                    marker_kanban.cards["42"] = duplicate
                try:
                    marker_runtime.bind_root(marker_ref)
                    raise AssertionError("invalid root marker state must fail closed")
                except WorkItemError:
                    pass
                failed = marker_runtime.store.get(marker_ref)
                assert failed["runtime"]["binding_state"] == "failed"
                assert failed["runtime"]["root_card_ref"] is None
                assert marker_kanban.create_calls == 1
            finally:
                shutil.rmtree(marker_root, ignore_errors=True)

        # Acceptance requires a done root and a valid Artifact Index for this WorkItem.
        root3 = tempfile.mkdtemp(prefix="oc-workitem-accept-")
        try:
            kanban3 = FakeKanban()
            runtime3 = make_service(root3, kanban3)
            accepted_item = _wire(runtime3).create_with_root(
                draft(), request_id="40b55665-f775-48e3-af32-b5a19ef87bdc")["workitem"]
            accepted_ref = "workitem://one-creator/%s" % accepted_item["id"]
            artifact_ref = _artifact_ref(accepted_item)
            try:
                _citizen(runtime3).invoke(
                    "workitem_accept", accepted_ref, artifact_ref, accepted_item["revision"])
                raise AssertionError("non-done root must not be accepted")
            except ConflictError:
                pass
            kanban3.cards["41"]["status"] = "done"
            try:
                _citizen(runtime3).invoke(
                    "workitem_accept", accepted_ref,
                    artifact_ref.replace("work://one-creator/", "work://other-project/", 1),
                    accepted_item["revision"])
                raise AssertionError("cross-Project Artifact Index must not be accepted")
            except InvariantError:
                pass
            try:
                _citizen(runtime3).invoke(
                    "workitem_accept", accepted_ref,
                    artifact_ref.replace("/artifact-index.yaml", "-other/artifact-index.yaml"),
                    accepted_item["revision"])
                raise AssertionError("same-Project different-Unit Artifact Index must not be accepted")
            except InvariantError:
                pass
            final = _citizen(runtime3).invoke(
                "workitem_accept", accepted_ref, artifact_ref, accepted_item["revision"])
            assert final["workitem"]["status"] == "accepted"
            assert final["workitem"]["artifact_index_ref"] == artifact_ref
            assert final["receipt"]["ok"] is True and len(runtime3.test_receipts) == 1
        finally:
            shutil.rmtree(root3, ignore_errors=True)

        # Empty Artifact Indexes are not acceptance evidence.
        empty_root = tempfile.mkdtemp(prefix="oc-workitem-empty-artifacts-")
        try:
            empty_kanban = FakeKanban()

            def empty_index(ref):
                unit = ref[len("work://one-creator/"):].split("/", 1)[0]
                workitem_id = unit.split("-", 1)[0]
                index = artifact_index("workitem://one-creator/%s" % workitem_id, unit)
                index["artifacts"] = []
                return index

            empty_runtime = make_service(empty_root, empty_kanban, artifact_loader=empty_index)
            empty_item = _wire(empty_runtime).create_with_root(
                draft(), request_id="005a69ed-a5a4-42ca-9f84-f77769883e3d")["workitem"]
            empty_ref = "workitem://one-creator/%s" % empty_item["id"]
            empty_kanban.cards["41"]["status"] = "done"
            empty_artifact_ref = _artifact_ref(empty_item)
            try:
                _citizen(empty_runtime).invoke(
                    "workitem_accept", empty_ref, empty_artifact_ref, empty_item["revision"])
                raise AssertionError("empty Artifact Index must not be accepted")
            # 这条的校验在 **brain-mcp 侧**的 `artifact_index` 端口里
            # (`wiring._validated_index` 跑 Artifact Index 自己的 schema 闸),
            # 所以仍是 `WorkItemValidationError` —— 不是所有拒绝都来自公民。
            except WorkItemValidationError:
                pass
            assert empty_runtime.store.get(empty_ref)["status"] == "active"
        finally:
            shutil.rmtree(empty_root, ignore_errors=True)

        # Records are derived audit data: an outage is visible but cannot roll back accepted truth.
        receipt_root = tempfile.mkdtemp(prefix="oc-workitem-receipt-fail-")
        try:
            receipt_kanban = FakeKanban()

            def fail_receipt(*_args, **_kwargs):
                raise RuntimeError("records unavailable")

            receipt_runtime = make_service(
                receipt_root, receipt_kanban, receipt_writer=fail_receipt)
            receipt_item = _wire(receipt_runtime).create_with_root(
                draft(), request_id="d98f30e0-09f9-4f84-bf7e-0cd0087dd873")["workitem"]
            receipt_ref = "workitem://one-creator/%s" % receipt_item["id"]
            receipt_kanban.cards["41"]["status"] = "done"
            receipt_artifact_ref = _artifact_ref(receipt_item)
            degraded = _citizen(receipt_runtime).invoke(
                "workitem_accept", receipt_ref, receipt_artifact_ref, receipt_item["revision"])
            assert degraded["workitem"]["status"] == "accepted"
            assert degraded["receipt"]["ok"] is False
            assert "records unavailable" in degraded["receipt"]["error"]
            assert receipt_runtime.store.get(receipt_ref)["status"] == "accepted"
        finally:
            shutil.rmtree(receipt_root, ignore_errors=True)

        print("PASS WorkItem root saga/recovery/view/cancel/accept/fail-closed")
        return 0
    finally:
        shutil.rmtree(root, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
