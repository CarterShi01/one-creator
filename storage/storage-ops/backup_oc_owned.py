#!/usr/bin/env python3
"""Explicit local-only OC backup/verify/restore; JSON receipts, no env defaults."""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from storage.owned_backup import (OwnedBackupError, RECEIPT_SCHEMA, create_owned_backup,
                                 load_sources, restore_owned_backup, verify_owned_backup)
from storage.snapshot import SnapshotError
from storage.sqlite_backup import SQLiteBackupError


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("backup", "verify", "restore"))
    parser.add_argument("--root", required=True,
                        help="backup: explicit live boundary; verify/restore: local bundle")
    parser.add_argument("--sources", required=True, help="explicit selection JSON, required for ALL actions")
    parser.add_argument("--target", help="new absolute local directory; no default; parent must exist")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--expected-manifest-sha256",
                        help="verify/restore: hash from separately retained trusted Ops receipt")
    parser.add_argument("--source-stopped", action="store_true",
                        help="operator confirms ALL DB/file/native writers stopped and drained")
    args = parser.parse_args(argv)
    try:
        if args.action == "backup" and args.expected_manifest_sha256:
            raise OwnedBackupError("trusted manifest hash is verify/restore-only")
        if args.action == "verify" and (args.apply or args.source_stopped or args.target):
            raise OwnedBackupError("verify is strictly read-only")
        if args.action != "backup" and args.source_stopped:
            raise OwnedBackupError("source-stopped is backup-only")
        if args.action != "verify" and not args.target:
            raise OwnedBackupError("explicit target is required")
        sources = load_sources(args.sources)
        if args.action == "backup":
            result = create_owned_backup(args.root, sources, args.target,
                                         apply=args.apply, source_stopped=args.source_stopped)
        elif args.action == "verify":
            result = verify_owned_backup(args.root, sources,
                                         expected_manifest_sha256=args.expected_manifest_sha256)
        else:
            result = restore_owned_backup(args.root, sources, args.target, apply=args.apply,
                                          expected_manifest_sha256=args.expected_manifest_sha256)
    except (OwnedBackupError, SQLiteBackupError, SnapshotError, OSError, ValueError,
            TypeError, KeyError, RecursionError, sqlite3.Error) as exc:
        # Never emit source/credential content or arbitrary exception strings.
        print(json.dumps({"schema": RECEIPT_SCHEMA, "action": args.action, "ok": False,
                          "error": "local-recovery-rejected", "error_type": type(exc).__name__,
                          "production_gate": "blocked", "publication": "denied-local-export-only"}))
        return 1
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())