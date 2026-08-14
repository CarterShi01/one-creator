#!/usr/bin/env python3
"""Vendor-free selftest for the Cockpit Records authority."""
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
BRAIN = os.path.dirname(HERE)
sys.path.insert(0, BRAIN)
import _paths  # noqa: F401,E402
import oc_store as S  # noqa: E402
import records_tools as R  # noqa: E402


def main():
    root = tempfile.mkdtemp(prefix="oc-records-")
    os.environ["OC_RECORDS_DB"] = os.path.join(root, "oc.db")
    S.reset_init_cache()
    checks = []

    def check(name, condition):
        checks.append(bool(condition))
        print(("  ✓ " if condition else "  ✗ ") + name)

    first = R.append(
        "cmd-001", "change", "2026-07-28T10:00:00+08:00", "cockpit",
        ["goal://north-star"], "applied", ["intent://intent-001"])
    duplicate = R.append(
        "cmd-001", "change", "2026-07-28T10:00:00+08:00", "cockpit",
        ["goal://north-star"], "applied", ["intent://intent-001"])
    R.append(
        "cmd-002", "run", "2026-07-28T10:01:00+08:00", "cockpit",
        ["project://one-creator"], "staged", ["kanban://one-creator/42"])
    linked = R.append(
        "cmd-003", "change", "2026-07-28T10:02:00+08:00", "cockpit",
        ["memory://one-creator"], "applied", ["records://run:one-creator:17"],
        memory_ref="memory://one-creator")
    approval = R.approval_prepare(
        "command:/do", "wi_1", ["project://one-creator"],
        ["brain-mcp://command/do"])
    next_draft_approval = R.approval_prepare(
        "command:/next", "trd_20260813010101_0001",
        ["team://draft/trd_20260813010101_0001"],
        ["brain-mcp://team-draft/trd_20260813010101_0001"])
    drafted = R.approval_prepare(
        "command:/project", target_refs=["project://alpha"],
        evidence_refs=["brain-mcp://command/project"],
        confirmation_prefix="project-alpha",
        draft_payload={"title": "Alpha", "goals": ["north-star"],
                       "division": "", "members": []})
    redrafted = R.approval_prepare(
        "command:/project", target_refs=["project://alpha"],
        evidence_refs=["brain-mcp://command/project"],
        confirmation_prefix="project-alpha",
        draft_payload={"goals": ["north-star"], "title": "Alpha"})
    workitem_record = R.append(
        "workitem:wi_opaque:accepted", "workitem", "2026-07-28T10:04:00+08:00",
        "principal://founder", ["workitem://one-creator/wi_opaque", "project://one-creator"],
        "accepted", ["kanban://one-creator/wi_opaque-work/42",
                     "work://one-creator/wi_opaque-work/artifact-index.yaml"])
    listed = R.list_()

    check("首次追加返回 records ref", first["ref"] == "records://cmd-001")
    check("同 ID 同内容幂等", duplicate["deduped"] is True and listed["count"] == 7)
    check("列表按最新优先", [item["receipt_id"] for item in listed["records"]]
          == ["workitem:wi_opaque:accepted", drafted["record"]["receipt_id"],
              next_draft_approval["record"]["receipt_id"],
              "approval:command:do:wi_1",
              "cmd-003", "cmd-002", "cmd-001"])
    check("memory 回执可回链原 Run receipt",
          linked["record"]["evidence_refs"] == ["records://run:one-creator:17"])
    check("approval_prepare 返回 mutation 可直接透传的三元组",
          approval["approval_ref"] == "records://approval:command:do:wi_1"
          and approval["approval_choice"] == "once"
          and approval["approval_source"] == "command:/do"
          and approval["confirmation_id"] == "wi_1"
          and approval["record"]["type"] == "answer"
          and approval["record"]["outcome"] == "answered")
    check("/next team draft 审批回执接受 team target + brain evidence",
          next_draft_approval["approval_source"] == "command:/next"
          and next_draft_approval["approval_choice"] == "once"
          and next_draft_approval["record"]["target_refs"]
              == ["team://draft/trd_20260813010101_0001"]
          and next_draft_approval["record"]["evidence_refs"]
              == ["brain-mcp://team-draft/trd_20260813010101_0001"])
    check("approval_prepare 可由工具端计算 draft hash 且键序/空值不影响幂等",
          drafted["confirmation_id"].startswith("project-alpha-")
          and len(drafted["draft_hash12"]) == 12
          and redrafted["approval_ref"] == drafted["approval_ref"]
          and redrafted["deduped"] is True)
    check("approval_prepare 不把 draft_payload 写进 metadata-only receipt",
          "draft_payload" not in json.dumps(drafted["record"], ensure_ascii=False)
          and "Alpha" not in json.dumps(drafted["record"], ensure_ascii=False))
    check("WorkItem receipt 接受业务 target + Backlog/Artifact Index refs",
          workitem_record["record"]["type"] == "workitem"
          and workitem_record["record"]["target_refs"][0] == "workitem://one-creator/wi_opaque"
          and workitem_record["record"]["outcome"] == "accepted")
    check("磁盘只含索引字段", set(listed["records"][0]) == {
        "schema_version", "receipt_id", "type", "timestamp", "actor",
        "target_refs", "outcome", "evidence_refs"})

    try:
        R.append("cmd-001", "change", "2026-07-28T10:00:00+08:00", "cockpit",
                 ["goal://other"], "applied", ["intent://intent-001"])
        conflict = False
    except R.Rejected:
        conflict = True
    check("同 ID 异内容拒绝", conflict)

    try:
        R.append("bad", "run", "2026-07-28 10:00", "cockpit",
                 ["not-a-ref"], "staged", ["kanban://board/1"])
        invalid = False
    except R.Rejected:
        invalid = True
    check("无时区或非语义引用拒绝", invalid)

    try:
        R.append("bad-url", "answer", "2026-07-28T10:02:00+08:00", "cockpit",
                 ["cockpit://inbox"], "answered", ["https://example.com/?token=secret"])
        external = False
    except R.Rejected:
        external = True
    check("外部 URL/查询参数不能冒充证据引用", external)

    try:
        R.approval_prepare("cockpit:intent", "x")
        cockpit_approval = True
    except R.Rejected:
        cockpit_approval = False
    check("approval_prepare 接受 cockpit source", cockpit_approval)

    long_approval = R.approval_prepare(
        "command:/project",
        confirmation_prefix="project-" + ("a" * 64),
        draft_payload={"slug": "a" * 64, "title": "Long Project"},
    )
    check("approval_prepare 会稳定收短过长 prefix",
          len(long_approval["confirmation_id"]) <= 64
          and long_approval["confirmation_id"].endswith("-" + long_approval["draft_hash12"]))

    try:
        R.approval_prepare("bad:intent", "x")
        bad_approval = False
    except R.Rejected:
        bad_approval = True
    check("approval_prepare 只接受 command:/ 或 cockpit: source", bad_approval)

    try:
        R.approval_prepare("command:/project", "x", confirmation_prefix="project-x",
                           draft_payload={"title": "X"})
        ambiguous_approval = False
    except R.Rejected:
        ambiguous_approval = True
    check("approval_prepare 拒绝同时传 confirmation_id 与 draft payload", ambiguous_approval)

    # Corruption injection (rewritten after the source of truth moved from a
    # JSONL file to a row in oc.db, so the injection point moved with it) --
    # the property being guarded hasn't changed at all: one bad row must make
    # the **entire returned page** fail, never silently swallow the evidence.
    # (list_() now only validates the returned page, not the whole ledger --
    #  see the records_tools module docstring -- so the bad row injected here
    #  must land within the most recent rows covered by limit, or the test
    #  won't catch it.)
    with S.connect_closing(os.environ["OC_RECORDS_DB"]) as conn:
        with S.txn(conn):
            conn.execute(
                "INSERT INTO record(id,owner_ref,at,kind,actor,target_ref,outcome,doc)"
                " VALUES (?,?,?,?,?,?,?,?)",
                ("partial", "principal://anonymous", "2026-07-28T10:05:00+08:00",
                 "change", "cockpit",
                 "goal://north-star", "applied", json.dumps({"receipt_id": "partial"})))
    try:
        R.list_()
        corrupt = False
    except R.Corrupt:
        corrupt = True
    check("损坏行让返回页失败而非静默丢证据", corrupt)

    # -- Ownership: cross-user leakage (storage-convergence M4) --------------
    #
    # * Must be a **behavioral** assertion: before this rework, records_api's
    #   only gate was is_orchestrator() (which had become an unconditional
    #   true after an earlier change), the record table had no owner column,
    #   and the snapshot didn't filter either -- none of the four layers
    #   enforced it, because **each layer assumed some other layer was doing
    #   the filtering**. Reading the code alone can't reveal this; only
    #   feeding in two different users' data can.
    import principal_ctx as P

    def as_(who, fn, *a, **kw):
        token = P.set_current(who) if hasattr(P, "set_current") else None
        try:
            return fn(*a, **kw)
        finally:
            if token is not None and hasattr(P, "reset"):
                P.reset(token)

    os.environ["OC_RECORDS_DB"] = os.path.join(root, "scoped.db")
    S.reset_init_cache()
    as_("alice", R.append, "a-1", "change", "2026-08-07T10:00:00+08:00", "cockpit",
        ["goal://alice-only"], "applied", ["intent://a-1"])
    as_("bob", R.append, "b-1", "change", "2026-08-07T10:01:00+08:00", "cockpit",
        ["goal://bob-only"], "applied", ["intent://b-1"])

    alice_ids = {r["receipt_id"] for r in as_("alice", R.list_)["records"]}
    bob_ids = {r["receipt_id"] for r in as_("bob", R.list_)["records"]}
    anon_ids = {r["receipt_id"] for r in R.list_()["records"]}
    check("★ alice 看得到自己的", "a-1" in alice_ids)
    check("★ alice 看不到 bob 的(此前四层都不裁 = 全库直通)", "b-1" not in alice_ids)
    check("★ bob 看不到 alice 的", "a-1" not in bob_ids)
    check("★ 匿名看不到任何有主的", not (anon_ids & {"a-1", "b-1"}))
    check("count 也按可见范围算(不泄漏别人的条数)",
          as_("alice", R.list_)["count"] == len(alice_ids))

    # The P13 fresh cut deliberately ends legacy unowned reads. A stale
    # compatibility owner column must never bypass the central owner_ref gate.
    with S.connect_closing(os.environ["OC_RECORDS_DB"]) as conn:
        with S.txn(conn):
            conn.execute(
                "INSERT INTO record(id,at,kind,actor,target_ref,outcome,owner,doc)"
                " VALUES (?,?,?,?,?,?,?,?)",
                ("legacy-1", "2026-08-07T09:00:00+08:00", "change", "cockpit",
                 "goal://legacy", "applied", "",
                 json.dumps({"schema_version": 1, "receipt_id": "legacy-1", "type": "change",
                             "timestamp": "2026-08-07T09:00:00+08:00", "actor": "cockpit",
                             "target_refs": ["goal://legacy"], "outcome": "applied",
                             "evidence_refs": ["intent://legacy"]}, ensure_ascii=False,
                            separators=(",", ":"), sort_keys=True)))
    check("旧 owner 空值不能绕过中央 owner_ref 作用域",
          "legacy-1" not in {r["receipt_id"] for r in as_("bob", R.list_)["records"]})

    passed = sum(checks)
    print(f"records selftest: {passed} 过 · {len(checks) - passed} 败")
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
