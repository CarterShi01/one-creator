#!/usr/bin/env python3
"""Checks for Desk/provider snapshot creation, verification and empty-root restore."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


REPO = Path(__file__).resolve().parents[2]
SCRIPT = Path(__file__).with_name("backup_snapshot.py")
sys.path.insert(0, str(REPO))
from storage import FileStore  # noqa: E402


def main():
    checks = []

    def check(name, condition, got=None):
        ok = bool(condition)
        checks.append(ok)
        print(("PASS " if ok else "FAIL ") + name)
        if not ok and got is not None:
            print("  got: %r" % (got,))

    def run(*args):
        done = subprocess.run([sys.executable, str(SCRIPT), "--json", *map(str, args)],
                              cwd=REPO, capture_output=True, text=True)
        try:
            payload = json.loads(done.stdout)
        except json.JSONDecodeError:
            payload = {"stdout": done.stdout, "stderr": done.stderr}
        return done, payload

    with tempfile.TemporaryDirectory(prefix="oc-snapshot-") as temporary:
        base = Path(temporary)
        storage = base / "storage"
        desk_root = storage / "durable/git/desk"
        files = FileStore(desk_root)
        files.write("keep.txt", b"keep")
        # Frozen historical payload, not a runtime Desk writer/restore engine.
        trash = desk_root / ".oc-storage/trash" / ("a" * 32)
        trash.mkdir(parents=True)
        (trash / "payload").write_bytes(b"hello")
        (trash / "meta.json").write_text(json.dumps({
            "original_path": "notes/a.txt",
            "etag": "sha256:" + hashlib.sha256(b"hello").hexdigest(),
        }), encoding="utf-8")
        snapshot = base / "backups/desk-1"
        created, payload = run("--storage-root", storage, "--channel", "desk",
                               "--principal", "carter", "--output", snapshot, "--create")
        check("Desk snapshot 创建后立即 checksum 自证",
              created.returncode == 0 and payload.get("verify", {}).get("ok"), payload)
        restored = base / "restore/desk"
        replay, replay_payload = run("--snapshot", snapshot, "--restore-target", restored,
                                     "--restore")
        check("Desk 空根恢复包含正文与 trash metadata",
              replay.returncode == 0 and (restored / "keep.txt").read_bytes() == b"keep"
              and any((restored / ".oc-storage/trash").iterdir()), replay_payload)
        check("Desk runtime lock 不进入 snapshot payload",
              not (snapshot / "payload/.oc-storage/write.lock").exists())
        internal, internal_payload = run(
            "--storage-root", storage, "--channel", "desk", "--principal", "carter",
            "--output", storage / "snapshots/forbidden", "--create")
        check("snapshot 目标不得与 authority 共用 OC_STORAGE_ROOT",
              internal.returncode != 0 and "outside OC_STORAGE_ROOT" in
              internal_payload.get("error", ""), internal_payload)

        wrong_mode = base / "backups/desk-wrong-mode"
        shutil.copytree(snapshot, wrong_mode)
        os.chmod(wrong_mode / "payload/keep.txt", 0o777)
        mode_check, mode_payload = run("--snapshot", wrong_mode, "--verify")
        check("snapshot mode 漂移会红，不只校验正文 hash",
              mode_check.returncode != 0 and any(
                  "mode mismatch" in error for error in
                  mode_payload.get("verify", {}).get("errors", [])), mode_payload)

        malicious = base / "backups/desk-symlink-parent"
        shutil.copytree(snapshot, malicious)
        manifest_path = malicious / "snapshot.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["entries"].extend([
            {"path": "escape", "kind": "symlink", "mode": 0o777,
             "link": "../../outside"},
            {"path": "escape/pwn", "kind": "file", "mode": 0o600,
             "bytes": 0, "sha256": hashlib.sha256(b"").hexdigest()},
        ])
        manifest["entries"].sort(key=lambda row: row["path"])
        manifest["symlinks"] += 1
        manifest["files"] += 1
        encoded = json.dumps(manifest["entries"], ensure_ascii=False,
                             sort_keys=True, separators=(",", ":")).encode("utf-8")
        manifest["payload_digest"] = "sha256:" + hashlib.sha256(encoded).hexdigest()
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False,
                                            sort_keys=True) + "\n", encoding="utf-8")
        escaped, escaped_payload = run("--snapshot", malicious, "--verify")
        check("自洽恶意 manifest 不能在 symlink 下声明子项",
              escaped.returncode != 0 and "unsafe/missing parent" in
              escaped_payload.get("error", ""), escaped_payload)

        (snapshot / "payload/keep.txt").write_bytes(b"tampered")
        tampered, tampered_payload = run("--snapshot", snapshot, "--verify")
        check("snapshot payload 篡改会红",
              tampered.returncode != 0 and not tampered_payload.get("verify", {}).get("ok"),
              tampered_payload)

        unsafe_root = base / "unsafe-storage"
        unsafe_files = FileStore(unsafe_root / "durable/git/desk")
        unsafe_files.write(".env", b"TOKEN=not-real")
        rejected, rejected_payload = run("--storage-root", unsafe_root, "--channel", "desk",
                                         "--principal", "carter", "--output",
                                         base / "backups/desk-secret", "--create")
        check("Desk secret filename 在 snapshot 出境前被拒",
              rejected.returncode != 0 and "secret-filename" in
              rejected_payload.get("error", "") and "not-real" not in
              json.dumps(rejected_payload), rejected_payload)

        provider_storage = base / "provider-storage"
        home = provider_storage / "providers/hermes/home"
        for directory in ("cron", "memories", "profiles/dev", "sessions",
                          "scripts", "skills", "plugins", "workflows"):
            (home / directory).mkdir(parents=True)
        (home / "config.yaml").write_text("model: safe\n", encoding="utf-8")
        (home / "SOUL.md").write_text("resident\n", encoding="utf-8")
        (home / "cron/jobs.json").write_text('{"jobs": []}\n', encoding="utf-8")
        (home / "memories/MEMORY.md").write_text("private\n", encoding="utf-8")
        (home / "memories/USER.md").write_text("user\n", encoding="utf-8")
        (home / "skills/custom.md").write_text("skill\n", encoding="utf-8")
        (home / "profiles/dev/private.bin").write_bytes(b"rebuildable")
        provider_snapshot = base / "backups/provider-1"
        provider, provider_payload = run(
            "--storage-root", provider_storage, "--channel", "provider",
            "--source-stopped", "--output", provider_snapshot, "--create")
        check("provider 白名单 snapshot 创建并自证",
              provider.returncode == 0 and provider_payload.get("verify", {}).get("ok"),
              provider_payload)
        provider_restore = base / "restore/provider"
        replay, replay_payload = run("--snapshot", provider_snapshot, "--restore-target",
                                     provider_restore, "--restore")
        check("provider 空 Home 恢复通过原生 contract smoke",
              replay.returncode == 0 and replay_payload.get("contract", {}).get("ok"),
              replay_payload)
        check("profiles 只恢复 shape，不混入可重建/私密运行态",
              (provider_restore / "profiles").is_dir()
              and not (provider_restore / "profiles/dev/private.bin").exists()
              and (provider_restore / "skills/custom.md").is_file())

        legacy_home = base / "legacy-provider-home"
        shutil.copytree(home, legacy_home)
        legacy_snapshot = base / "backups/provider-pre-adoption"
        legacy, legacy_payload = run(
            "--storage-root", provider_storage, "--channel", "provider",
            "--legacy-provider-home", legacy_home, "--source-stopped",
            "--output", legacy_snapshot, "--create")
        check("adoption 前可对停写 legacy provider 建白名单 snapshot",
              legacy.returncode == 0 and legacy_payload.get("verify", {}).get("ok"),
              legacy_payload)

        (home / "config.yaml").write_text("api_key: literal-secret-value\n", encoding="utf-8")
        secret, secret_payload = run(
            "--storage-root", provider_storage, "--channel", "provider",
            "--source-stopped", "--output", base / "backups/provider-secret", "--create")
        check("provider config literal secret 被普通备份拒绝",
              secret.returncode != 0 and "literal-secret-field" in
              secret_payload.get("error", "") and "literal-secret-value" not in
              json.dumps(secret_payload), secret_payload)

    print("\nsnapshot backup selftest: %d 过 · %d 败" %
          (sum(checks), len(checks) - sum(checks)))
    return 0 if all(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
