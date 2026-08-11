#!/usr/bin/env python3
"""Adversarial checks for native Hermes provider-home custody migration."""

from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path


REPO = Path(__file__).resolve().parents[2]
SCRIPT = Path(__file__).with_name("migrate_provider.py")


def main():
    checks = []

    def check(name, condition, got=None):
        ok = bool(condition)
        checks.append(ok)
        print(("PASS " if ok else "FAIL ") + name)
        if not ok and got is not None:
            print("  got: %r" % (got,))

    def run(source, target, *args):
        done = subprocess.run(
            [sys.executable, str(SCRIPT), "--legacy-home", str(source),
             "--storage-root", str(target), "--json", *args],
            cwd=REPO, capture_output=True, text=True)
        try:
            payload = json.loads(done.stdout)
        except json.JSONDecodeError:
            payload = {"stdout": done.stdout, "stderr": done.stderr}
        return done, payload

    with tempfile.TemporaryDirectory(prefix="oc-provider-migrate-") as temporary:
        base = Path(temporary)
        source, target = base / "legacy", base / "storage"
        for directory in ("cron", "memories", "profiles/dev/claude-code", "sessions"):
            (source / directory).mkdir(parents=True)
        (source / "config.yaml").write_text("model: old\n", encoding="utf-8")
        (source / "SOUL.md").write_text("resident agent\n", encoding="utf-8")
        (source / ".env").write_text("SECRET=provider-only\n", encoding="utf-8")
        (source / "cron/jobs.json").write_text('{"jobs": []}\n', encoding="utf-8")
        (source / "memories/MEMORY.md").write_text("private copy\n", encoding="utf-8")
        os.symlink("../../../shared-credentials.json",
                   source / "profiles/dev/claude-code/.credentials.json")
        (source / "_platform").mkdir()
        (source / "_platform/users.json").write_text("{}\n", encoding="utf-8")
        (source / "memory").mkdir()
        (source / "memory/project.md").write_text("oc authority\n", encoding="utf-8")
        (source / "kanban").mkdir()
        (source / "kanban/card.md").write_text("retired\n", encoding="utf-8")
        with sqlite3.connect(source / "state.db") as connection:
            connection.execute("CREATE TABLE session(id TEXT PRIMARY KEY)")
            connection.execute("INSERT INTO session VALUES ('one')")

        dry, dry_payload = run(source, target, "--dry-run")
        check("provider dry-run 不创建目标", dry.returncode == 0 and not target.exists(),
              dry_payload)
        copied, copied_payload = run(source, target, "--copy", "--verify")
        check("provider pre-copy + 原生 contract 通过",
              copied.returncode == 0 and copied_payload.get("verify", {}).get("ok")
              and copied_payload.get("contract", {}).get("ok"), copied_payload)
        home = target / "providers/hermes/home"
        check("OC authority / retired Kanban 不搭 provider 迁移",
              not (home / "_platform").exists() and not (home / "memory").exists()
              and not (home / "kanban").exists())
        check("provider secret 原位托管但未被解释",
              (home / ".env").read_text() == "SECRET=provider-only\n")
        check("provider symlink 保留 link text、不跟随复制",
              (home / "profiles/dev/claude-code/.credentials.json").is_symlink()
              and os.readlink(home / "profiles/dev/claude-code/.credentials.json") ==
              "../../../shared-credentials.json")

        (source / "config.yaml").write_text("model: final\n", encoding="utf-8")
        with sqlite3.connect(source / "state.db") as connection:
            connection.execute("INSERT INTO session VALUES ('two')")
        final, final_payload = run(source, target, "--final-copy", "--verify",
                                   "--activate", "--cutover-check")
        check("provider final-copy 收敛文件/SQLite 后激活",
              final.returncode == 0 and final_payload.get("cutover_check", {}).get("ok")
              and final_payload.get("final_copy", {}).get("files_refreshed") == 2,
              final_payload)
        with sqlite3.connect(home / "state.db") as connection:
            rows = connection.execute("SELECT count(*) FROM session").fetchone()[0]
        check("provider 维护窗快照完整", rows == 2
              and (home / "config.yaml").read_text() == "model: final\n")

        (source / "SOUL.md").write_text("changed after activation\n", encoding="utf-8")
        stale, stale_payload = run(source, target, "--cutover-check")
        check("provider 激活后源变化阻断 cutover",
              stale.returncode != 0 and not stale_payload.get("cutover_check", {}).get("ok"),
              stale_payload)
        refused, refused_payload = run(source, target, "--final-copy", "--verify")
        check("已激活 provider 拒绝再次 final-copy",
              refused.returncode != 0 and "cannot be final-copied" in
              refused_payload.get("operation_error", ""), refused_payload)

    with tempfile.TemporaryDirectory(prefix="oc-provider-stale-") as temporary:
        base = Path(temporary)
        source, target = base / "legacy", base / "storage"
        for directory in ("cron", "memories", "profiles", "sessions"):
            (source / directory).mkdir(parents=True)
        (source / "config.yaml").write_text("model: x\n", encoding="utf-8")
        (source / "SOUL.md").write_text("x\n", encoding="utf-8")
        copied, _ = run(source, target, "--copy", "--verify")
        extra = target / "providers/hermes/home/stale.bin"
        extra.write_bytes(b"stale")
        stale, payload = run(source, target, "--verify")
        check("provider target 多余字节 fail-closed、不自动删除",
              copied.returncode == 0 and stale.returncode != 0
              and any("stale file" in error for error in
                      payload.get("verify", {}).get("errors", [])), payload)

    with tempfile.TemporaryDirectory(prefix="oc-provider-adopt-") as temporary:
        base = Path(temporary)
        source, target = base / "legacy", base / "storage"
        for directory in ("cron", "memories", "profiles/dev", "sessions"):
            (source / directory).mkdir(parents=True)
        (source / "config.yaml").write_text("model: adopted\n", encoding="utf-8")
        (source / "SOUL.md").write_text("resident\n", encoding="utf-8")
        (source / ".env").write_text("SECRET=never-in-journal\n", encoding="utf-8")
        (source / "cron/jobs.json").write_text('{"jobs": []}\n', encoding="utf-8")
        (source / "memory").mkdir()
        (source / "memory/legacy.md").write_text("OC truth\n", encoding="utf-8")
        (source / "kanban").mkdir()
        (source / "kanban/retired.md").write_text("old\n", encoding="utf-8")
        (source / "claude-code/plugins/cache/vendor").mkdir(parents=True)
        unreadable_cache = source / "claude-code/plugins/cache/vendor/pack.bin"
        unreadable_cache.write_bytes(b"rebuildable")
        unreadable_cache.chmod(0)
        (source / "home/.cache/tool").mkdir(parents=True)
        (source / "home/.cache/tool/blob").write_bytes(b"cache")
        inode_before = (source / "config.yaml").stat().st_ino

        refused, refused_payload = run(source, target, "--adopt", "--verify")
        check("provider adoption 必须显式确认 source 已停写",
              refused.returncode != 0 and source.is_dir()
              and "--source-stopped" in refused_payload.get("operation_error", ""),
              refused_payload)

        adopted, payload = run(source, target, "--adopt", "--source-stopped",
                               "--verify", "--activate", "--cutover-check")
        home = target / "providers/hermes/home"
        quarantine = target / "recovery/legacy/providers/hermes"
        adoption = payload.get("adoption", {})
        check("低磁盘 provider adoption 以 rename 完成并通过 cutover",
              adopted.returncode == 0 and not source.exists() and home.is_dir()
              and payload.get("cutover_check", {}).get("ok")
              and adoption.get("payload_bytes_copied") == 0, payload)
        check("adoption 保留 inode，未复制 provider payload",
              (home / "config.yaml").stat().st_ino == inode_before)
        check("排除项进入 Catalog recovery 隔离区",
              (quarantine / "memory/legacy.md").is_file()
              and (quarantine / "kanban/retired.md").is_file()
              and (quarantine / "claude-code/plugins/cache/vendor/pack.bin").is_file()
              and (quarantine / "home/.cache/tool/blob").is_file()
              and not (home / "memory").exists() and not (home / "kanban").exists()
              and not (home / "claude-code/plugins/cache").exists()
              and not (home / "home/.cache").exists())
        journal = (quarantine / "adoption.json").read_text(encoding="utf-8")
        check("adoption journal 只有清单元数据、不收 provider secret",
              "never-in-journal" not in journal
              and (home / ".env").read_text() == "SECRET=never-in-journal\n")

        checked, checked_payload = run(source, target, "--cutover-check")
        check("adoption 后 legacy 路径消失仍可重复 cutover-check",
              checked.returncode == 0
              and checked_payload.get("cutover_check", {}).get("ok"), checked_payload)

        rollback_refused, rollback_refused_payload = run(
            source, target, "--rollback-adopt")
        check("adoption rollback 同样必须显式确认停写",
              rollback_refused.returncode != 0 and home.is_dir()
              and "--source-stopped" in
              rollback_refused_payload.get("operation_error", ""),
              rollback_refused_payload)
        rolled, rolled_payload = run(source, target, "--rollback-adopt",
                                     "--source-stopped")
        check("journal 驱动 adoption 反向 rename 恢复完整 legacy Home",
              rolled.returncode == 0 and source.is_dir() and not home.exists()
              and not quarantine.exists()
              and (source / "memory/legacy.md").is_file()
              and (source / "kanban/retired.md").is_file()
              and (source / "claude-code/plugins/cache/vendor/pack.bin").is_file()
              and (source / "home/.cache/tool/blob").is_file()
              and (source / "config.yaml").stat().st_ino == inode_before
              and rolled_payload.get("rollback_adoption", {}).get(
                  "payload_bytes_copied") == 0, rolled_payload)
        activation = json.loads((target / "durable/git/_storage/activation.json")
                                .read_text(encoding="utf-8"))
        check("物理 rollback 同步撤销 provider activation",
              activation["scopes"]["provider-hermes"]["status"] == "revoked"
              and rolled_payload.get("activation_revocation", {}).get("revoked"),
              rolled_payload)
        after_rollback, after_payload = run(source, target, "--cutover-check")
        check("rollback 后 cutover-check 必须转红",
              after_rollback.returncode != 0
              and not after_payload.get("cutover_check", {}).get("ok"), after_payload)

    print("\nprovider migration selftest: %d 过 · %d 败" %
          (sum(checks), len(checks) - sum(checks)))
    return 0 if all(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
