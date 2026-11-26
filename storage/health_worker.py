"""Refresh the safe Storage Health receipt once or as a supervised worker."""
from __future__ import annotations

import argparse
import json
import time

from storage.api import StorageCatalog
from storage.doctor import build_report
from storage.health import write_receipt


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--storage-root", required=True)
    parser.add_argument("--snapshot-root")
    parser.add_argument("--max-backup-age-hours", type=float, default=48.0)
    parser.add_argument("--require-activation", action="store_true")
    parser.add_argument("--require-backups", action="store_true")
    parser.add_argument("--watch-seconds", type=int, default=0,
                        help="refresh forever at this interval (managed runtime mode)")
    args = parser.parse_args(argv)
    if args.watch_seconds and not 60 <= args.watch_seconds <= 6 * 3600:
        parser.error("--watch-seconds must be between 60 and 21600")
    while True:
        report = build_report(
            storage_root=args.storage_root, snapshot_root=args.snapshot_root,
            max_backup_age_hours=args.max_backup_age_hours,
            require_activation=args.require_activation, require_backups=args.require_backups)
        receipt = write_receipt(report, catalog=StorageCatalog(storage_root=args.storage_root))
        print(json.dumps(receipt, ensure_ascii=False, sort_keys=True), flush=True)
        if not args.watch_seconds:
            return 0 if report.get("ok") else 1
        # An unhealthy Storage report is product data, not a worker crash. Keep
        # publishing it so the cockpit can show recovery as well as failure.
        time.sleep(args.watch_seconds)


if __name__ == "__main__":
    raise SystemExit(main())
