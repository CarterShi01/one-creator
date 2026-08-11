#!/usr/bin/env python3
"""Create, verify and restore Desk / Hermes provider filesystem snapshots."""

from __future__ import annotations

import argparse
import fcntl
import json
import os
import sys
from contextlib import nullcontext
from pathlib import Path


REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from storage.api import StorageCatalog  # noqa: E402
from storage.provider_home import verify_hermes_contract  # noqa: E402
from storage.snapshot import (SnapshotError, create_snapshot, restore_snapshot,
                              verify_snapshot)  # noqa: E402


_PROVIDER_SELECTIONS = (
    "config.yaml", "SOUL.md", "cron/jobs.json", "memories/MEMORY.md",
    "memories/USER.md", "scripts", "skills", "plugins", "workflows",
)
_PROVIDER_EMPTY_DIRECTORIES = ("profiles", "sessions")


class _DeskLock:
    def __init__(self, root: Path):
        self.path = root / ".oc-storage/write.lock"
        self.stream = None

    def __enter__(self):
        if not self.path.is_file() or self.path.is_symlink():
            raise SnapshotError("Desk lock is missing or unsafe")
        self.stream = self.path.open("r+")
        fcntl.flock(self.stream.fileno(), fcntl.LOCK_SH)
        return self

    def __exit__(self, *_):
        fcntl.flock(self.stream.fileno(), fcntl.LOCK_UN)
        self.stream.close()


def _absolute(value, label):
    if not value:
        raise SnapshotError("%s is required" % label)
    path = Path(value).expanduser()
    if not path.is_absolute():
        raise SnapshotError("%s must be absolute" % label)
    return path


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--storage-root")
    parser.add_argument("--channel", choices=("desk", "provider"))
    parser.add_argument("--principal")
    parser.add_argument("--legacy-provider-home",
                        help="stopped pre-adoption Hermes Home; provider create only")
    parser.add_argument("--output")
    parser.add_argument("--snapshot")
    parser.add_argument("--restore-target")
    parser.add_argument("--create", action="store_true")
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--restore", action="store_true")
    parser.add_argument("--source-stopped", action="store_true",
                        help="required for provider snapshots; proves a coherent maintenance snapshot")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    report = {}
    failed = False
    try:
        actions = sum((args.create, args.verify, args.restore))
        if actions != 1:
            raise SnapshotError("select exactly one of --create/--verify/--restore")
        snapshot = _absolute(args.snapshot or args.output,
                             "--snapshot/--output")
        if args.create:
            root = _absolute(args.storage_root or os.environ.get("OC_STORAGE_ROOT"),
                             "--storage-root/OC_STORAGE_ROOT")
            if not args.channel:
                raise SnapshotError("--channel is required for create")
            catalog = StorageCatalog(storage_root=root)
            try:
                snapshot.resolve(strict=False).relative_to(catalog.instance_root)
            except ValueError:
                pass
            else:
                raise SnapshotError("snapshot output must be outside OC_STORAGE_ROOT")
            if args.channel == "desk":
                if args.legacy_provider_home:
                    raise SnapshotError("--legacy-provider-home is provider-only")
                if not args.principal:
                    raise SnapshotError("--principal is required for a Desk snapshot")
                source = catalog.location("desk.files", principal=args.principal,
                                          purpose="admin").path
                selections = None
                allow_symlinks = False
                lock = _DeskLock(source)
                exclude = (".oc-storage/write.lock",)
                empty_directories = ()
            else:
                if not args.source_stopped:
                    raise SnapshotError("provider snapshot requires explicit --source-stopped")
                source = (_absolute(args.legacy_provider_home,
                                    "--legacy-provider-home")
                          if args.legacy_provider_home else
                          catalog.provider_home("hermes").path)
                if args.legacy_provider_home:
                    try:
                        source.resolve().relative_to(catalog.instance_root)
                    except ValueError:
                        pass
                    else:
                        raise SnapshotError(
                            "legacy provider source must be outside OC_STORAGE_ROOT")
                contract = verify_hermes_contract(source)
                if not contract["ok"]:
                    raise SnapshotError("provider source contract failed: %s" %
                                        contract["errors"][:3])
                selections = _PROVIDER_SELECTIONS
                allow_symlinks = True
                lock = nullcontext()
                exclude = ()
                # Preserve native contract shape while profile/session content
                # stays deliberately rebuildable/outside ordinary backup.
                empty_directories = _PROVIDER_EMPTY_DIRECTORIES
            with lock:
                report["create"] = create_snapshot(
                    source, snapshot, channel=args.channel, selections=selections,
                    empty_directories=empty_directories,
                    allow_symlinks=allow_symlinks, scan_secrets=True,
                    exclude=exclude)
            report["verify"] = verify_snapshot(snapshot)
        elif args.verify:
            report["verify"] = verify_snapshot(snapshot)
        else:
            target = _absolute(args.restore_target, "--restore-target")
            report["restore"] = restore_snapshot(snapshot, target)
            report["verify"] = verify_snapshot(snapshot)
            if report["verify"].get("channel") == "provider":
                report["contract"] = verify_hermes_contract(target)
                if not report["contract"]["ok"]:
                    raise SnapshotError("restored provider contract failed: %s" %
                                        report["contract"]["errors"][:3])
    except (OSError, SnapshotError) as exc:
        failed = True
        report["error"] = str(exc)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
    else:
        if report.get("error"):
            print("ERROR: %s" % report["error"])
        else:
            print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
    return 1 if failed or ("verify" in report and not report["verify"]["ok"]) else 0


if __name__ == "__main__":
    raise SystemExit(main())
