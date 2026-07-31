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
import records_tools as R  # noqa: E402


def main():
    root = tempfile.mkdtemp(prefix="oc-records-")
    os.environ["OC_RECORDS_ROOT"] = root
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
    task_record = R.append(
        "task:task_opaque", "task", "2026-07-28T10:03:00+08:00", "agent://dev-codex",
        ["task://task_opaque", "project://one-creator"], "completed",
        ["task://task_opaque", "repo://one-creator/P8", "records://run:one-creator:17"])
    workitem_record = R.append(
        "workitem:wi_opaque:accepted", "workitem", "2026-07-28T10:04:00+08:00",
        "principal://founder", ["workitem://one-creator/wi_opaque", "project://one-creator"],
        "accepted", ["kanban://one-creator/42", "repo://one-creator/docs/work/wi_opaque/artifact-index.yaml"])
    listed = R.list_()

    check("首次追加返回 records ref", first["ref"] == "records://cmd-001")
    check("同 ID 同内容幂等", duplicate["deduped"] is True and listed["count"] == 5)
    check("列表按最新优先", [item["receipt_id"] for item in listed["records"]]
          == ["workitem:wi_opaque:accepted", "task:task_opaque", "cmd-003", "cmd-002", "cmd-001"])
    check("memory 回执可回链原 Run receipt",
          linked["record"]["evidence_refs"] == ["records://run:one-creator:17"])
    check("Task receipt 接受 task target + Artifact/Run refs",
          task_record["record"]["type"] == "task"
          and task_record["record"]["target_refs"][0] == "task://task_opaque"
          and task_record["record"]["evidence_refs"][-1] == "records://run:one-creator:17")
    check("WorkItem receipt 接受业务 target + Hermes/Artifact Index refs",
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

    with open(os.path.join(root, R.INDEX_FILE), "a", encoding="utf-8") as handle:
        handle.write(json.dumps({"receipt_id": "partial"}) + "\n")
    try:
        R.list_()
        corrupt = False
    except R.Corrupt:
        corrupt = True
    check("损坏行让整源失败而非静默丢证据", corrupt)

    passed = sum(checks)
    print(f"records selftest: {passed} 过 · {len(checks) - passed} 败")
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())