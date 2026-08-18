#!/usr/bin/env python3
"""End-to-end smoke test of the WorkItem operation interface.

    python3 project/workitem/workitem-ops/selftest_manager.py

Drives all six write paths of `WorkItemManager` from invoke down to store:
idempotent create, CAS update, deduped ledger append, ack, accept (state and
evidence in one write), cancel.

`InjectedStore` is an injected implementation, so this file injects an in-memory
one plus fake runtime ports (fixed clock, fixed closed sets, counting kanban and
receipt). What it exercises is therefore the declaration layer's own half: state
machine, field merge, invariants, idempotency, CAS, write-family contract. The
real `oc.db` half is held by selftest_workitem_store / _service, which need
`jsonschema`; both sides share one contract (`rows`/`get_row`/`put_row`), so
swapping the implementation here does not weaken that side.

stdlib only.
"""
import copy
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
if REPO not in sys.path:
    sys.path.insert(0, REPO)

from domain import ConflictError, InvariantError                      # noqa: E402
from domain import ContextEnvironment                                # noqa: E402
from domain.citizen import CitizenError                               # noqa: E402
from project.workitem.manager import WorkItemManager, configure_ports         # noqa: E402
from project.workitem.model import (WorkItem, artifact_index_ref_for_work_unit,
                            board_ref_for_work_unit, work_unit_ref,
                            workitem_ref)                             # noqa: E402

OK = []
CLOCK = "2026-08-10T00:00:00.000Z"
REQUEST = "6f1c9a2e-0000-4000-8000-000000000001"


def chk(label, cond, got=None):
    print(("  ✓ " if cond else "  ✗ ") + label + ("" if cond else "\n      got: %r" % (got,)))
    OK.append(bool(cond))


def expect(label, exc, fn):
    try:
        fn()
    except exc:
        chk(label, True)
        return
    except Exception as error:                                        # noqa: BLE001
        chk(label, False, "抛了 %s(%s)不是 %s" % (type(error).__name__, error, exc.__name__))
        return
    chk(label, False, "没抛")


class MemoryRows:
    """In-memory `InjectedStore`. CAS is compared inside put_row, not check-then-act."""

    label = "memory://workitem"

    def __init__(self):
        self.data = {}

    def rows(self):
        return [copy.deepcopy(row) for row in self.data.values()]

    def get_row(self, key):
        row = self.data.get(key)
        return copy.deepcopy(row) if row else None

    def put_row(self, key, entry, expected=None):
        current = self.data.get(key)
        if expected is not None:
            if current is None:
                raise KeyError(key)
            if current.get("revision") != expected:
                raise ConflictError("CAS 在实现里失败")
        created = current is None
        self.data[key] = dict(copy.deepcopy(entry), ref=key)
        return created

    def lock(self, key=None):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeRuntime:
    """Fake runtime counting each action, so ordering and failure handling can be
    asserted."""

    def __init__(self):
        self.calls = []
        self.card_status = "done"
        self.cancel_result = {"archived": ["c2"]}
        self.orphans = []
        self.index = None

    def ports(self):
        return dict(
            clock=lambda: CLOCK,
            authorities=lambda: {
                "project_refs": ["project://oc"],
                "goal_refs": ["goal://first-3-users"],
                "role_refs": [], "hand_refs": [], "workflow_refs": [],
            },
            context_unit=lambda manifest, by: self.calls.append("context_unit"),
            bind_root=self._bind_root,
            card_done=lambda manifest: self.card_status == "done",
            cancel_subgraph=lambda manifest: self.cancel_result,
            artifact_index=lambda ref, index_ref: (self.index or {"workitem_ref": ref}),
            orphan_gate=lambda: self.orphans,
            receipt=lambda m, outcome, actor, evidence: self.calls.append(
                "receipt:%s" % outcome) or {"outcome": outcome},
            harvest=self._harvest,
            context_pack=self._context_pack,
        )

    def _context_pack(self, protocol, subject, visibility):
        self.calls.append("context_pack:%s" % visibility)
        environment = ContextEnvironment(
            principal_ref="principal://founder", receiver="assistant",
            visibility=visibility, budget=3)
        return protocol.compile(subject, environment).to_dict()

    def _bind_root(self, ref):
        self.calls.append("bind_root")
        row = WorkItem.__store__.impl.data[ref]
        row["runtime"] = {**row["runtime"],
                          "root_card_ref": row["runtime"]["board_ref"] + "/root",
                          "binding_state": "bound"}
        return copy.deepcopy(row)

    def _harvest(self, manifest):
        self.calls.append("harvest")
        if getattr(self, "harvest_raises", False):
            raise RuntimeError("收割算不出来")
        return {"documents": []}


DRAFT = dict(
    project_ref="project://oc", title="打样一件活",
    objective="验证 manager 的六条写路径从 invoke 一路走到 store。",
    goal_refs=["goal://first-3-users"],
    success_criteria=["六条写路径全通"], constraints=[],
    labels={"kind": "feature", "intent": "build", "source": "founder",
            "impact": "medium", "urgency": "normal", "risk": "low",
            "horizon": "this-week", "tags": ["oc"]},
    execution_policy={}, autonomy=None, ask=None)


def main():
    runtime = FakeRuntime()
    WorkItem.__store__.bind(MemoryRows())
    configure_ports(**runtime.ports())
    manager = WorkItemManager()

    print("── @write(mode=create):幂等建 ──────────────────────────────")
    out = manager.invoke("workitem_create", request_id=REQUEST, **DRAFT)
    ref = out[WorkItem.__key__]
    chk("① 建成功,主键是 typed ref", out["created"] and ref.startswith("workitem://oc/wi_"), out)
    chk("① 服务端字段由基座填(时钟 · id · 板 · context 身份)",
        (lambda r: r["created_at"] == CLOCK and r["revision"] == 1
         and r["runtime"]["board_ref"] == board_ref_for_work_unit(
             work_unit_ref(r["context"]))
         and work_unit_ref(r["context"]).startswith("work://oc/%s-" % r["id"]))(
            WorkItem.get(ref).to_dict()))
    chk("① 建完绑了 root Card、建了 Context 单元",
        runtime.calls == ["context_unit", "bind_root"], runtime.calls)
    pack = manager.invoke("workitem_context", project="oc", workitem=WorkItem.get(ref).id,
                          visibility="scoped")
    required = [source for source in pack["inventory"]["sources"]
                if source.get("required")]
    chk("① Context Resource 转发 visibility 并保留必需的 WorkItem 与 Work Unit",
        runtime.calls[-1] == "context_pack:scoped"
        and {source["id"] for source in required} == {"workitem", "work-unit"}
        and pack["truncated"] is True, pack)
    created_policy = WorkItem.get(ref).to_dict()["execution_policy"]["tool_policy"]
    chk("① autonomy + labels 在 WorkItem authority 内编译为 tool_policy",
        created_policy["filesystem"] == "read-only"
        and created_policy["shell"] is False
        and created_policy["derived_from"]["autonomy"] == "unset",
        created_policy)

    again = manager.invoke("workitem_create", request_id=REQUEST, **DRAFT)
    chk("② 同一个 request_id 重放 = 幂等 no-op(不是第二件活)",
        again["deduped"] and not again["created"] and len(WorkItem.rows()) == 1, again)

    other = manager.invoke("workitem_create",
                           request_id="6f1c9a2e-0000-4000-8000-000000000002", **DRAFT)
    chk("③ 换一个 request_id 是另一件活", other["created"] and len(WorkItem.rows()) == 2)

    print("── @write + CAS:改业务字段 ─────────────────────────────────")
    rev = WorkItem.get(ref).revision
    manager.invoke("workitem_update", ref, title="改过的标题", expected_revision=rev)
    row = WorkItem.get(ref)
    chk("④ 改中了,revision 前进一格", row.title == "改过的标题" and row.revision == rev + 1)
    chk("④ 没给的字段一个没丢(合并语义,不是整条替换)",
        row.objective == DRAFT["objective"] and row.labels["kind"] == "feature")
    chk("④ 执行绑定没被客户端碰到",
        row.runtime["binding_state"] == "bound" and row.runtime["root_card_ref"])
    expect("⑤ CAS 过期要抛 ConflictError", ConflictError,
           lambda: manager.invoke("workitem_update", ref, title="又改", expected_revision=1))
    expect("⑥ 归属不存在的领域要拒(跨域外键走端口查闭集)", InvariantError,
           lambda: manager.invoke("workitem_update", ref,
                                  goal_refs=["goal://no-such"],
                                  expected_revision=WorkItem.get(ref).revision))

    print("── @append:台账只增不改 ────────────────────────────────────")
    rev = WorkItem.get(ref).revision
    entries = [{"ref": "success:0", "verdict": "met", "one_line": "通了"},
               {"ref": "success:0", "verdict": "broken", "one_line": "又不通了"}]
    out = manager.invoke("ledger_append", ref, entries, rev)
    ledger = WorkItem.get(ref).ledger
    chk("⑦ 两条都进(同一关注点先 met 后 broken,历史两条都留着)",
        out["appended"] == 2 and len(ledger) == 2, out)
    chk("⑦ 服务端盖 at / acked,调用方给不了",
        all(r["at"] == CLOCK and r["acked"] is False for r in ledger), ledger)
    out = manager.invoke("ledger_append", ref, entries, WorkItem.get(ref).revision)
    chk("⑧ 同一批重放 = 幂等(identity 去重)", out["appended"] == 0 and out["skipped"] == 2, out)
    expect("⑨ 台账 ref 指不到已有关注点要拒", Exception,
           lambda: manager.invoke("ledger_append", ref,
                                  [{"ref": "success:9", "verdict": "met", "one_line": "x"}],
                                  WorkItem.get(ref).revision))

    print("── @amend:ack 回执 ────────────────────────────────────────")
    rev = WorkItem.get(ref).revision
    out = manager.invoke("ledger_ack", ref, [1], rev)
    ledger = WorkItem.get(ref).ledger
    chk("⑩ 选中的那条盖上回执,别的没动",
        out["changed"] == 1 and ledger[1]["acked"] is True and ledger[0]["acked"] is False)
    chk("⑩ 历史键一个没改",
        (ledger[1]["ref"], ledger[1]["verdict"], ledger[1]["one_line"])
        == ("success:0", "broken", "又不通了"), ledger[1])
    # `InvariantError`, not a bare `ValueError`: ValueError is outside the citizen
    #   exception family, so the boundary (`workitem_api._citizen_code`) cannot
    #   map it and reports this contract refusal as `workitem-runtime-unavailable`
    #   — a transient failure, which callers retry.
    expect("⑪ ack 一条非 broken 要抛(不许静默跳过)", InvariantError,
           lambda: manager.invoke("ledger_ack", ref, [0], WorkItem.get(ref).revision))
    out = manager.invoke("ledger_ack", ref, [1], WorkItem.get(ref).revision)
    chk("⑫ 重放没有真改动 → 不落盘、不 bump revision", out["changed"] == 0, out)

    print("── @transition(sets=):验收 ────────────────────────────────")
    index_ref = artifact_index_ref_for_work_unit(work_unit_ref(WorkItem.get(ref).context))
    runtime.calls.clear()
    rev = WorkItem.get(ref).revision
    out = manager.invoke("workitem_accept", ref, index_ref, rev)
    row = WorkItem.get(ref)
    chk("⑬ 状态与证据**同一次**落下(拆开会留下一个非法中间态)",
        row.status == "accepted" and row.artifact_index_ref == index_ref
        and row.revision == rev + 1, out)
    chk("⑬ 回执与收割都跑了", runtime.calls == ["receipt:accepted", "harvest"], runtime.calls)

    print("── 验收的四道运行期前置 ────────────────────────────────────")
    second = other[WorkItem.__key__]
    runtime.card_status = "doing"
    expect("⑭ root Card 没 done 要拒", ConflictError,
           lambda: manager.invoke("workitem_accept", second, index_ref,
                                  WorkItem.get(second).revision))
    runtime.card_status = "done"
    runtime.orphans = ["有一条 carrier 没有去向"]
    expect("⑮ 孤儿闸不过要拒(且在状态迁移**之前**)", InvariantError,
           lambda: manager.invoke("workitem_accept", second, index_ref,
                                  WorkItem.get(second).revision))
    chk("⑮ 拦住的是「还没落盘」,不是「已经落了再回滚」",
        WorkItem.get(second).status == "active")
    runtime.orphans = []
    expect("⑯ Artifact Index 不在本 Work Unit 要拒", InvariantError,
           lambda: manager.invoke("workitem_accept", second,
                                  "repo://other/index.yaml",
                                  WorkItem.get(second).revision))
    other_unit_ref = "work://oc/%s-other/artifact-index.yaml" % WorkItem.get(second).id
    expect("⑰ 同项目的其它 Work Unit 也要拒", InvariantError,
           lambda: manager.invoke("workitem_accept", second, other_unit_ref,
                                  WorkItem.get(second).revision))
    runtime.index = {"workitem_ref": "workitem://oc/wi_deadbeef"}
    canonical_index_ref = artifact_index_ref_for_work_unit(
        work_unit_ref(WorkItem.get(second).context))
    expect("⑱ Artifact Index 内容指向别的 WorkItem 要拒", InvariantError,
           lambda: manager.invoke("workitem_accept", second,
                                  canonical_index_ref,
                                  WorkItem.get(second).revision))
    runtime.index = None

    print("── 终态不可改 ──────────────────────────────────────────────")
    expect("⑱ 已 accepted 的不能再改业务字段", RuntimeError,
           lambda: manager.invoke("workitem_update", ref, title="改历史",
                                  expected_revision=WorkItem.get(ref).revision))
    expect("⑲ 已 accepted 的不能再 accept(from_ 闸)", CitizenError,
           lambda: manager.invoke("workitem_accept", ref, index_ref,
                                  WorkItem.get(ref).revision))
    expect("⑳ 已 accepted 的不能记台账", RuntimeError,
           lambda: manager.invoke("ledger_append", ref,
                                  [{"ref": "success:0", "verdict": "met", "one_line": "x"}],
                                  WorkItem.get(ref).revision))

    print("── @transition:取消 ──────────────────────────────────────")
    runtime.calls.clear()
    rev = WorkItem.get(second).revision
    out = manager.invoke("workitem_cancel", second, rev)
    chk("㉑ 进终态 canceled + 子图作废结果带出来",
        WorkItem.get(second).status == "canceled"
        and out["execution"] == runtime.cancel_result, out)
    chk("㉑ 写了回执", runtime.calls == ["receipt:canceled"], runtime.calls)

    third = manager.invoke("workitem_create",
                           request_id="6f1c9a2e-0000-4000-8000-000000000003", **DRAFT)
    third_ref = third[WorkItem.__key__]
    runtime.cancel_result = {"error": "kanban 不可达"}
    expect("㉒ 子图作废失败 → 整件不迁(不留「已 canceled 但卡还在跑」)", RuntimeError,
           lambda: manager.invoke("workitem_cancel", third_ref,
                                  WorkItem.get(third_ref).revision))
    chk("㉒ 状态原样", WorkItem.get(third_ref).status == "active")
    runtime.cancel_result = {"archived": []}

    print("── 收割失败只吞成 warning(与孤儿闸的失败处置刻意不同)──────")
    runtime.harvest_raises = True
    runtime.calls.clear()
    third_index_ref = artifact_index_ref_for_work_unit(
        work_unit_ref(WorkItem.get(third_ref).context))
    out = manager.invoke("workitem_accept", third_ref, third_index_ref,
                         WorkItem.get(third_ref).revision)
    chk("㉓ 收割算不出来不该把已经 done 的单卡住",
        WorkItem.get(third_ref).status == "accepted" and "error" in out["harvest"], out["harvest"])

    print("── 注册期的注入契约(不需要 pydantic,所以处处跑得动)────────")
    #
    # Every tool fed an `inject=` table must itself declare `injected=`, or it
    # TypeErrors at registration. Without pydantic installed `_bind_tool` fails
    # earlier inside `_runtime_annotation` and hides that, so the contract check
    # is kept separate from the runtime dependency and surfaces on any machine.
    import sys as _sys, os as _os                                 # noqa: PLC0415
    _sys.path.insert(0, _os.path.join(REPO, "brain-mcp"))
    import _paths                                                 # noqa: F401,PLC0415
    import citizen_reflect as _reflect                            # noqa: PLC0415
    four = {"workitem_create", "workitem_update", "workitem_accept", "workitem_cancel"}
    try:
        _reflect.check_injection(WorkItemManager,
                                 {"created_by_ref": lambda: "principal://x"}, only=four)
        chk("㉔ 一张供给表喂给四个工具 —— **用不上的供给不抛**", True)
    except TypeError as error:
        chk("㉔ 一张供给表喂给四个工具 —— 用不上的供给不抛", False, error)
    try:
        _reflect.check_injection(WorkItemManager, {}, only=four)
        chk("㉕ 声明了 injected 却没给 → 必须抛(那是安全边界)", False, "没抛")
    except TypeError:
        chk("㉕ 声明了 injected 却没给 → 必须抛(那是安全边界)", True)

    print("\nworkitem manager selftest: %d 过 · %d 败" % (sum(OK), len(OK) - sum(OK)))
    return all(OK)


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
