#!/usr/bin/env python3
"""Checks for the one-way durable Git backup route."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path


REPO = Path(__file__).resolve().parents[2]
SCRIPT = Path(__file__).with_name("backup_git.py")


def git(*args, cwd=None):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True,
                          text=True, check=True).stdout.strip()


def main() -> int:
    checks = []

    def check(name, condition, got=None):
        ok = bool(condition)
        checks.append(ok)
        print(("PASS " if ok else "FAIL ") + name)
        if not ok and got is not None:
            print("  got: %r" % (got,))

    def backup(root, *args):
        done = subprocess.run([sys.executable, str(SCRIPT), "--storage-root", str(root),
                               "--json", *args], cwd=REPO,
                              capture_output=True, text=True)
        return done, json.loads(done.stdout)

    with tempfile.TemporaryDirectory(prefix="oc-storage-backup-") as tmp:
        base = Path(tmp)
        storage = base / "storage"
        durable = storage / "durable/git"
        remote = base / "remote.git"
        durable.mkdir(parents=True)
        git("init", "-q", "--initial-branch=main", str(durable))
        git("init", "-q", "--bare", "--initial-branch=main", str(remote))
        git("remote", "add", "origin", str(remote), cwd=durable)
        (durable / "projects/demo/memory").mkdir(parents=True)
        (durable / "projects/demo/memory/memory.md").write_text("v1\n", encoding="utf-8")

        first, payload = backup(storage, "--commit", "--push")
        check("首次 commit + push + remote ref 验证通过",
              first.returncode == 0 and payload.get("push", {}).get("remote_verified"), payload)
        check("裸远端确实收到同一 HEAD",
              git("rev-parse", "HEAD", cwd=durable) ==
              git("--git-dir", str(remote), "rev-parse", "refs/heads/main"))
        receipt = json.loads((durable / ".git/oc-storage-last-push.json")
                             .read_text(encoding="utf-8"))
        check("真实远端核验写入 content-free 新鲜度回执",
              receipt.get("head") == git("rev-parse", "HEAD", cwd=durable)
              and receipt.get("branch") == "main"
              and bool(receipt.get("remote_verified_at")))

        second, second_payload = backup(storage, "--commit", "--push")
        check("无变化重复备份不制造空 commit", second.returncode == 0
              and second_payload.get("commit", {}).get("created") is False, second_payload)

        (durable / "projects/demo/memory/memory.md").write_text("v2\n", encoding="utf-8")
        third, third_payload = backup(storage, "--commit", "--push")
        check("后续 authority 变化能继续推进远端", third.returncode == 0
              and third_payload.get("push", {}).get("remote_verified"), third_payload)

        credentials = durable / "platform/credentials.json"
        credentials.parent.mkdir(parents=True)
        credentials.write_text(json.dumps({
            "schema": "oc.account-credentials/1",
            "credentials": [{
                "label": "founder-bootstrap",
                "hash": "a" * 64,
                "owner": "founder",
                "engine": "hermes",
                "kind": "hand",
                "issued_at": "2026-08-27T00:00:00Z",
                "expires_at": None,
                "projects": [],
                "revoked": False,
                "migrated": True,
            }],
        }), encoding="utf-8")
        (durable / "platform/credentials.json.lock").write_text("", encoding="utf-8")
        digest_ledger, digest_payload = backup(storage, "--commit", "--push")
        check("Account 摘要账本可走 catalog 声明的 Git 恢复路线",
              digest_ledger.returncode == 0
              and digest_payload.get("push", {}).get("remote_verified"), digest_payload)

        credentials.write_text(json.dumps({
            "schema": "oc.account-credentials/1",
            "credentials": [{"hash": "a" * 64, "token": "not-real-secret"}],
        }), encoding="utf-8")
        unsafe_ledger, unsafe_payload = backup(storage, "--commit")
        check("Account 摘要账本混入明文凭据仍被拒绝",
              unsafe_ledger.returncode != 0
              and "secret-filename" in unsafe_payload.get("error", "")
              and "not-real-secret" not in json.dumps(unsafe_payload), unsafe_payload)
        git("reset", "--hard", "HEAD", cwd=durable)

        (durable / ".env").write_text("TOKEN=not-real\n", encoding="utf-8")
        secret, secret_payload = backup(storage, "--commit")
        check("secret 文件名在 commit 前被拒且不泄漏正文", secret.returncode != 0
              and "secret-filename" in secret_payload.get("error", "")
              and "not-real" not in json.dumps(secret_payload), secret_payload)

    print("\ndurable Git backup selftest: %d 过 · %d 败" %
          (sum(checks), len(checks) - sum(checks)))
    return 0 if all(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
