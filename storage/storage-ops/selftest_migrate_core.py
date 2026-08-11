#!/usr/bin/env python3
"""Adversarial checks for OC core file/SQLite migration."""

from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path


REPO = Path(__file__).resolve().parents[2]
SCRIPT = Path(__file__).with_name("migrate_core.py")
sys.path.insert(0, str(REPO / "brain-mcp"))
import _paths  # noqa: F401,E402
import oc_store  # noqa: E402


def main():
    checks = []

    def check(name, condition, got=None):
        ok = bool(condition)
        checks.append(ok)
        print(("PASS " if ok else "FAIL ") + name)
        if not ok and got is not None:
            print("  got: %r" % (got,))

    def run(legacy, target, *args):
        done = subprocess.run(
            [sys.executable, str(SCRIPT), "--legacy-home", str(legacy),
             "--storage-root", str(target), "--principal", "carter", "--json", *args],
            cwd=REPO, capture_output=True, text=True)
        try:
            payload = json.loads(done.stdout)
        except json.JSONDecodeError:
            payload = {"stdout": done.stdout, "stderr": done.stderr}
        return done, payload

    with tempfile.TemporaryDirectory(prefix="oc-core-migrate-") as temporary:
        base = Path(temporary)
        legacy, target = base / "legacy", base / "storage"
        (legacy / "_platform").mkdir(parents=True)
        (legacy / "_platform/users.json").write_text('{"users": []}\n', encoding="utf-8")
        project = legacy / "projects/one-creator"
        (project / "docs").mkdir(parents=True)
        (project / "project.yaml").write_text("slug: one-creator\n", encoding="utf-8")
        (project / "squad.yaml").write_text("roles: []\n", encoding="utf-8")
        (project / "docs/runbook.md").write_text("runbook\n", encoding="utf-8")
        (project / "resource-usage.jsonl").write_text('{"name":"x"}\n', encoding="utf-8")
        portfolio = legacy / "projects/acme"
        portfolio.mkdir()
        (portfolio / "project.yaml").write_text("slug: acme\n", encoding="utf-8")
        (portfolio / ".oc-suggestions.json").write_text(
            '[{"id":"proj-01"}]\n', encoding="utf-8")
        (legacy / "audit").mkdir()
        (legacy / "audit/mutations.jsonl").write_text('{"ok":true}\n', encoding="utf-8")
        (legacy / "resources/common").mkdir(parents=True)
        (legacy / "resources/common/a.md").write_text("a\n", encoding="utf-8")
        (legacy / "memory/.reflux").mkdir(parents=True)
        (legacy / "memory/.reflux/pending.md").write_text("pending\n", encoding="utf-8")

        connection = oc_store.connect(os.fspath(legacy / "oc.db"))
        receipt = {
            "schema_version": 1, "receipt_id": "receipt-1", "type": "answer",
            "timestamp": "2026-08-11T10:00:00+08:00", "actor": "brain-mcp",
            "target_refs": ["cockpit://snapshot"], "outcome": "answered",
            "evidence_refs": ["snapshot://1"],
        }
        connection.execute(
            "INSERT INTO record(id,at,kind,actor,target_ref,outcome,owner,doc)"
            " VALUES (?,?,?,?,?,?,?,?)",
            ("receipt-1", receipt["timestamp"], "answer", "brain-mcp",
             "cockpit://snapshot", "answered", "carter",
             json.dumps(receipt, ensure_ascii=False)))
        connection.commit()  # Keep the WAL-capable source open while the subprocess snapshots it.
        try:
            dry, dry_payload = run(legacy, target, "--dry-run")
            check("dry-run 盘点文件 + SQLite 且不创建目标",
                  dry.returncode == 0 and not target.exists()
                  and dry_payload.get("inventory", {}).get("databases") == 1,
                  dry_payload)
            copied, payload = run(legacy, target, "--copy", "--verify")
            (project / "project.yaml").write_text(
                "slug: one-creator\nupdated: true\n", encoding="utf-8")
            receipt2 = dict(receipt, receipt_id="receipt-2")
            connection.execute(
                "INSERT INTO record(id,at,kind,actor,target_ref,outcome,owner,doc)"
                " VALUES (?,?,?,?,?,?,?,?)",
                ("receipt-2", receipt2["timestamp"], "answer", "brain-mcp",
                 "cockpit://snapshot", "answered", "carter",
                 json.dumps(receipt2, ensure_ascii=False)))
            connection.commit()
            final, payload = run(legacy, target, "--final-copy", "--verify", "--activate",
                                 "--cutover-check")
        finally:
            connection.close()
        check("pre-copy 后 final-copy→activate→cutover-check 整链通过",
              copied.returncode == 0 and final.returncode == 0
              and payload.get("verify", {}).get("ok")
              and payload.get("cutover_check", {}).get("ok"), payload)
        check("final-copy 收敛文本与 WAL 中的新业务状态",
              payload.get("final_copy", {}).get("files_refreshed", 0) >= 1
              and payload.get("final_copy", {}).get("databases_refreshed") == 1,
              payload)
        check("platform/project/resource/audit/reflux 分到 Catalog 地址",
              (target / "durable/git/platform/users.json").is_file()
              and (target / "durable/git/projects/one-creator/project.yaml").is_file()
              and (target / "durable/git/projects/one-creator/docs/runbook.md").is_file()
              and (target / "durable/git/projects/acme/suggestions.json").is_file()
              and (target / "durable/git/global/resources/common/a.md").is_file()
              and (target / "durable/git/ledgers/audit/mutations.jsonl").is_file()
              and (target / "durable/git/ledgers/reflux/pending.md").is_file())
        db = target / "state/tenants/carter/oc.db"
        with sqlite3.connect(db) as copied_db:
            check("SQLite backup 含 WAL 可见业务状态且 integrity=ok",
                  copied_db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
                  and copied_db.execute("SELECT count(*) FROM record").fetchone()[0] == 2)
            check("Recovery JSONL 往返保留 record owner",
                  copied_db.execute("SELECT owner FROM record").fetchone()[0] == "carter"
                  and (target / "durable/git/exports/tenants/carter/records/index.jsonl").is_file())
        again, again_payload = run(legacy, target, "--copy", "--verify", "--cutover-check")
        check("重复 copy 幂等", again.returncode == 0
              and again_payload.get("copy", {}).get("files_copied") == 0
              and again_payload.get("copy", {}).get("databases_copied") == 0,
              again_payload)
        (project / "project.yaml").write_text("slug: changed\n", encoding="utf-8")
        stale, stale_payload = run(legacy, target, "--cutover-check")
        check("激活后源文件变化会阻断 cutover",
              stale.returncode != 0 and not stale_payload.get("cutover_check", {}).get("ok"),
              stale_payload)
        refused, refused_payload = run(legacy, target, "--final-copy", "--verify")
        check("已激活 core scope 拒绝再次 final-copy",
              refused.returncode != 0 and "cannot be final-copied" in
              refused_payload.get("operation_error", ""), refused_payload)

    with tempfile.TemporaryDirectory(prefix="oc-core-migrate-red-") as temporary:
        base = Path(temporary)
        legacy, target = base / "legacy", base / "storage"
        (legacy / "projects/one-creator").mkdir(parents=True)
        (legacy / "projects/one-creator/unknown.bin").write_bytes(b"unknown")
        red, red_payload = run(legacy, target, "--copy")
        check("未分类 OC project 字节 fail-closed",
              red.returncode != 0 and red_payload.get("inventory", {}).get("errors"), red_payload)
        outside = base / "outside"
        outside.write_text("outside", encoding="utf-8")
        (legacy / "audit").mkdir()
        os.symlink(outside, legacy / "audit/escape")
        symlink, symlink_payload = run(legacy, target, "--inventory")
        check("OC authority symlink 被拒",
              symlink.returncode != 0 and any("symlink" in item for item in
                  symlink_payload.get("inventory", {}).get("errors", [])), symlink_payload)

    print("\nOC core migration selftest: %d 过 · %d 败" %
          (sum(checks), len(checks) - sum(checks)))
    return 0 if all(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
