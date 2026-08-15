#!/usr/bin/env python3
"""Checks for the unified Storage production health gate."""

from __future__ import annotations

import json
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path


REPO = Path(__file__).resolve().parents[2]
DOCTOR = Path(__file__).with_name("doctor.py")
SNAPSHOT = Path(__file__).with_name("backup_snapshot.py")
BACKUP_GIT = Path(__file__).with_name("backup_git.py")
sys.path.insert(0, str(REPO))
from storage import (Desk, MEMORY_WORK_SCOPE, OC_CORE_SCOPE,  # noqa: E402
                     PROVIDER_HERMES_SCOPE, activate_scope)
from storage.api import StorageCatalog  # noqa: E402


def main():
    checks = []

    def check(name, condition, got=None):
        ok = bool(condition)
        checks.append(ok)
        print(("PASS " if ok else "FAIL ") + name)
        if not ok and got is not None:
            print("  got: %r" % (got,))

    def run_json(script, *args):
        done = subprocess.run([sys.executable, str(script), "--json", *map(str, args)],
                              cwd=REPO, capture_output=True, text=True)
        try:
            payload = json.loads(done.stdout)
        except json.JSONDecodeError:
            payload = {"stdout": done.stdout, "stderr": done.stderr}
        return done, payload

    with tempfile.TemporaryDirectory(prefix="oc-storage-doctor-") as temporary:
        base = Path(temporary)
        root = base / "storage"
        catalog = StorageCatalog(storage_root=root)
        git_root = catalog.location("storage.repository", purpose="admin").path
        git_root.mkdir(parents=True)
        remote = base / "remote.git"
        subprocess.run(["git", "init", "-q", "--initial-branch=main", str(git_root)],
                       check=True)
        subprocess.run(["git", "init", "-q", "--bare", "--initial-branch=main", str(remote)],
                       check=True)
        subprocess.run(["git", "-C", str(git_root), "remote", "add", "origin", str(remote)],
                       check=True)

        db = catalog.location("recovery.legacy-runtime-db", principal="carter",
                              purpose="recovery").path
        db.parent.mkdir(parents=True)
        with sqlite3.connect(db) as connection:
            connection.execute("CREATE TABLE workitem(id TEXT PRIMARY KEY)")

        desk = Desk(catalog.location("desk.files", principal="carter", purpose="admin").path,
                    "carter", free_reserve_bytes=0)
        desk.write("readme.txt", b"desk")

        home = catalog.provider_home("hermes").path
        for directory in ("cron", "memories", "profiles", "sessions", "scripts",
                          "skills", "plugins", "workflows"):
            (home / directory).mkdir(parents=True)
        (home / "config.yaml").write_text("model: safe\n", encoding="utf-8")
        (home / "SOUL.md").write_text("resident\n", encoding="utf-8")
        (home / "cron/jobs.json").write_text('{"jobs": []}\n', encoding="utf-8")
        (home / "memories/MEMORY.md").write_text("private\n", encoding="utf-8")
        (home / "memories/USER.md").write_text("user\n", encoding="utf-8")

        for scope in (MEMORY_WORK_SCOPE, OC_CORE_SCOPE, PROVIDER_HERMES_SCOPE):
            activate_scope(scope, mode="migrated", source_digest="sha256:test-" + scope,
                           value=catalog)

        subprocess.run(["git", "-C", str(git_root), "add", "-A"], check=True)
        subprocess.run(["git", "-C", str(git_root), "-c", "user.name=doctor-test",
                        "-c", "user.email=doctor@test", "commit", "-qm", "snapshot"], check=True)
        pushed, pushed_payload = run_json(BACKUP_GIT, "--storage-root", root, "--push")
        check("doctor fixture 的 Git remote 先形成可验证新鲜度回执",
              pushed.returncode == 0 and pushed_payload.get("push", {}).get(
                  "remote_verified"), pushed_payload)

        backups = base / "backups"
        desk_backup, desk_payload = run_json(
            SNAPSHOT, "--storage-root", root, "--channel", "desk", "--principal", "carter",
            "--output", backups / "desk/one", "--create")
        provider_backup, provider_payload = run_json(
            SNAPSHOT, "--storage-root", root, "--channel", "provider", "--source-stopped",
            "--output", backups / "provider/one", "--create")
        check("doctor fixture 两条 snapshot 先各自自证",
              desk_backup.returncode == 0 and provider_backup.returncode == 0
              and desk_payload.get("verify", {}).get("ok")
              and provider_payload.get("verify", {}).get("ok"),
              {"desk": desk_payload, "provider": provider_payload})

        # The backup root may include a full repository/application snapshot.
        # Files inside that payload are ordinary business data even if their
        # basename is snapshot.json; they must not impersonate Storage metadata.
        unrelated = backups / "application-git/e2e/report/snapshot.json"
        unrelated.parent.mkdir(parents=True)
        unrelated.write_text('{"schema_version": 7, "generated_at": "fixture"}\n',
                             encoding="utf-8")
        sibling = backups / "notebook/one"
        (sibling / "payload").mkdir(parents=True)
        (sibling / "snapshot.json").write_text(json.dumps({
            "schema": 1, "channel": "notebook",
            "created_at": "2026-08-14T00:00:00Z", "entries": [],
        }) + "\n", encoding="utf-8")

        healthy, payload = run_json(
            DOCTOR, "--storage-root", root, "--snapshot-root", backups,
            "--require-activation", "--require-backups")
        check("统一 doctor 对 activation/DB/Desk/provider/Git/snapshot 全绿",
              healthy.returncode == 0 and payload.get("ok")
              and all(row.get("ok") for row in payload.get("checks", {}).values()), payload)

        missing, missing_payload = run_json(
            DOCTOR, "--storage-root", root, "--require-activation", "--require-backups")
        check("cutover 模式缺 snapshot root 会红",
              missing.returncode != 0 and "snapshot backup root is required" in
              missing_payload.get("errors", []), missing_payload)

        db.write_bytes(b"not sqlite")
        broken, broken_payload = run_json(DOCTOR, "--storage-root", root)
        check("损坏 tenant DB 会阻断 doctor",
              broken.returncode != 0 and not broken_payload.get("checks", {}).get(
                  "databases", {}).get("ok"), broken_payload)

    print("\nStorage doctor selftest: %d 过 · %d 败" %
          (sum(checks), len(checks) - sum(checks)))
    return 0 if all(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
