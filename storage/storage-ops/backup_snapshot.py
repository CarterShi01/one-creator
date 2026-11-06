#!/usr/bin/env python3
"""Create, verify and restore generic Desk filesystem snapshots."""
import argparse
import fcntl
import json
import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
from storage.api import StorageCatalog
from storage.snapshot import SnapshotError, create_snapshot, restore_snapshot, verify_snapshot

def _absolute(value, label):
    if not value:
        raise SnapshotError(label + " is required")
    path = Path(value).expanduser()
    if not path.is_absolute():
        raise SnapshotError(label + " must be absolute")
    return path

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("storage-root", "principal", "output", "snapshot", "restore-target"):
        parser.add_argument("--" + name)
    parser.add_argument("--channel", choices=("desk",))
    for name in ("create", "verify", "restore", "json"):
        parser.add_argument("--" + name, action="store_true")
    args = parser.parse_args(argv)
    report = {}
    try:
        if sum((args.create, args.verify, args.restore)) != 1:
            raise SnapshotError("select exactly one of --create/--verify/--restore")
        snapshot = _absolute(args.snapshot or args.output, "--snapshot/--output")
        if args.create:
            root = _absolute(args.storage_root or os.environ.get("OC_STORAGE_ROOT"), "--storage-root/OC_STORAGE_ROOT")
            if args.channel != "desk":
                raise SnapshotError("--channel is required for create")
            catalog = StorageCatalog(storage_root=root)
            try:
                snapshot.resolve(strict=False).relative_to(catalog.instance_root)
            except ValueError:
                pass
            else:
                raise SnapshotError("snapshot output must be outside OC_STORAGE_ROOT")
            source = catalog.location("desk.files", purpose="admin").path
            lock = source / ".oc-storage/write.lock"
            if lock.is_symlink() or not lock.is_file():
                raise SnapshotError("Desk lock is missing or unsafe")
            with lock.open("r+") as stream:
                fcntl.flock(stream.fileno(), fcntl.LOCK_SH)
                report["create"] = create_snapshot(source, snapshot, channel="desk",
                    selections=None, empty_directories=(), allow_symlinks=False,
                    scan_secrets=True, exclude=(".oc-storage/write.lock",))
        elif args.restore:
            target = _absolute(args.restore_target, "--restore-target")
            report["restore"] = restore_snapshot(snapshot, target)
        report["verify"] = verify_snapshot(snapshot)
    except (OSError, SnapshotError) as error:
        report["error"] = str(error)
    print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
    return int(bool(report.get("error")) or not report.get("verify", {}).get("ok"))

if __name__ == "__main__":
    raise SystemExit(main())
