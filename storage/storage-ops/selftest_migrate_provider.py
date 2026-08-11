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

    print("\nprovider migration selftest: %d 过 · %d 败" %
          (sum(checks), len(checks) - sum(checks)))
    return 0 if all(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
