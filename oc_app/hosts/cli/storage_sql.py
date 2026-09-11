"""Explicit production-callable OC SQL init/upgrade/check (no provider access)."""

from __future__ import annotations

import argparse
import json
import sqlite3

from oc_app.bootstrap.storage import storage_runtime, configure_storage, activate_sql_storage
from storage import StorageError


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("init", "upgrade", "check", "activate", "checkpoint"))
    parser.add_argument("--database", help="explicit target; otherwise require OC_STORAGE_ROOT")
    parser.add_argument('--storage-root', help='explicit Catalog root for activation/startup check')
    parser.add_argument('--mode', choices=('fresh', 'migrated'))
    parser.add_argument('--source-digest')
    parser.add_argument('--approved', action='store_true', help='human approval of physical cutover')
    parser.add_argument('--restart', action='store_true', help='bounded checkpoint at a reader gap')
    args = parser.parse_args(argv)
    try:
        runtime = storage_runtime(args.database)
        if args.action == 'activate':
            if not args.approved or not args.mode or not args.source_digest:
                raise ValueError('activation requires explicit approval, mode and source digest')
            catalog, runtime = configure_storage(path=args.database, storage_root=args.storage_root)
            result = activate_sql_storage(catalog=catalog, runtime=runtime,
                mode=args.mode, source_digest=args.source_digest)
        elif args.action == 'checkpoint':
            result = runtime.relational.checkpoint(restart=args.restart)
            if result['busy']:
                print(json.dumps({'status': 'blocked', **result}, sort_keys=True))
                return 2
        else:
            if args.action == 'check':
                _, runtime = configure_storage(path=args.database, storage_root=args.storage_root)
            action = {"init": runtime.initialize, "upgrade": runtime.upgrade, "check": runtime.check}
            result = action[args.action]()
        print(json.dumps(result, sort_keys=True))
        return 0
    except (StorageError, sqlite3.Error, OSError, ValueError) as exc:
        print(json.dumps({"status": "blocked", "error": str(exc)}, sort_keys=True))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())