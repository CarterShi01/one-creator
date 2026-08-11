#!/usr/bin/env python3
"""Adversarial checks for the Memory/Work Unit legacy migration gate."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path


REPO = Path(__file__).resolve().parents[2]
SCRIPT = Path(__file__).with_name("migrate_legacy.py")


def main() -> int:
    checks = []

    def check(name, condition, got=None):
        ok = bool(condition)
        checks.append(ok)
        print(("PASS " if ok else "FAIL ") + name)
        if not ok and got is not None:
            print("  got: %r" % (got,))

    def run(legacy, storage, *args):
        done = subprocess.run(
            [sys.executable, str(SCRIPT), "--legacy-home", str(legacy),
             "--storage-root", str(storage), "--json", *args],
            cwd=REPO, capture_output=True, text=True)
        try:
            payload = json.loads(done.stdout)
        except json.JSONDecodeError:
            payload = {"stdout": done.stdout, "stderr": done.stderr}
        return done, payload

    with tempfile.TemporaryDirectory(prefix="oc-migrate-test-") as tmp:
        base = Path(tmp)
        legacy = base / "legacy-home"
        storage = base / "storage"
        memory = legacy / "memory"
        project = memory / "one-creator"
        unit = project / "wi_123-demo"
        (memory / "_global").mkdir(parents=True)
        (memory / "_global/global-notes.md").write_text("global\n", encoding="utf-8")
        project.mkdir(parents=True, exist_ok=True)
        (project / "memory.md").write_text("project\n", encoding="utf-8")
        (unit / "context").mkdir(parents=True)
        (unit / "reports/dev").mkdir(parents=True)
        (unit / "backlog/tasks").mkdir(parents=True)
        (unit / "context/spec.md").write_text("spec\n", encoding="utf-8")
        (unit / "backlog/tasks/task-1.md").write_text("card\n", encoding="utf-8")

        dry, dry_payload = run(legacy, storage, "--dry-run")
        check("dry-run 只列映射、不创建目标", dry.returncode == 0 and not storage.exists(),
              dry_payload)
        check("inventory 区分 project/unit/card",
              dry_payload.get("inventory", {}).get("projects") == ["one-creator"]
              and dry_payload.get("inventory", {}).get("units") ==
              ["one-creator/wi_123-demo"]
              and dry_payload.get("inventory", {}).get("cards") == 1,
              dry_payload)

        copied, payload = run(legacy, storage, "--copy", "--verify", "--activate",
                              "--cutover-check")
        check("copy→verify→activate→cutover-check 整链通过",
              copied.returncode == 0
              and payload.get("verify", {}).get("ok")
              and payload.get("cutover_check", {}).get("ok"), payload)
        check("Project Memory 分到 memory 子树",
              (storage / "durable/git/projects/one-creator/memory/memory.md").read_text() ==
              "project\n")
        check("Work Unit/Backlog 分到 work 子树",
              (storage / "durable/git/projects/one-creator/work/wi_123-demo/"
               "backlog/tasks/task-1.md").read_text() == "card\n")
        check("空 Context 目录也被保留",
              (storage / "durable/git/projects/one-creator/work/wi_123-demo/"
               "reports/dev").is_dir())
        check("activation manifest 记录源摘要而非绝对路径",
              "source_digest" in payload.get("activation", {})
              and str(legacy) not in json.dumps(payload.get("activation", {})),
              payload.get("activation"))

        again, again_payload = run(legacy, storage, "--copy", "--verify", "--cutover-check")
        check("重复 copy 幂等（只认逐字相同）", again.returncode == 0
              and again_payload.get("copy", {}).get("files_copied") == 0,
              again_payload)

        (project / "memory.md").write_text("changed after activation\n", encoding="utf-8")
        stale, stale_payload = run(legacy, storage, "--cutover-check")
        check("源在 activation 后变化会阻断 cutover", stale.returncode != 0
              and not stale_payload.get("cutover_check", {}).get("ok"), stale_payload)

    with tempfile.TemporaryDirectory(prefix="oc-migrate-red-") as tmp:
        base = Path(tmp)
        legacy = base / "legacy"
        storage = base / "storage"
        ambiguous = legacy / "memory/one-creator/not-a-unit"
        ambiguous.mkdir(parents=True)
        (ambiguous / "x.md").write_text("x", encoding="utf-8")
        red, red_payload = run(legacy, storage, "--copy")
        check("不认识的 project 子目录 fail-closed，不猜分类",
              red.returncode != 0 and red_payload.get("inventory", {}).get("errors"), red_payload)

        outside = base / "outside.md"
        outside.write_text("outside", encoding="utf-8")
        os.symlink(outside, legacy / "memory/one-creator/escape.md")
        symlink, symlink_payload = run(legacy, storage, "--inventory")
        check("legacy symlink authority 被拒", symlink.returncode != 0
              and any("symlink" in item for item in
                      symlink_payload.get("inventory", {}).get("errors", [])), symlink_payload)

    print("\nlegacy migration selftest: %d 过 · %d 败" %
          (sum(checks), len(checks) - sum(checks)))
    return 0 if all(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
