#!/usr/bin/env python3
"""Print the read-only Message cutover report for one explicit Object DB path."""

from __future__ import annotations

import argparse
import json

from oc_app.bootstrap.message_migration import (
    commit_message_cutover,
    inspect_message_predecessor,
)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("database", help="existing Object DB path; opened read-only")
    parser.add_argument(
        "--recipient-ref",
        help="explicit active owner principal:// ref for predecessor messages",
    )
    parser.add_argument(
        "--commit", action="store_true",
        help="atomically consume the migration intent and upgrade Message v1",
    )
    args = parser.parse_args()
    if args.commit:
        if not args.recipient_ref:
            parser.error("--commit requires --recipient-ref")
        report = commit_message_cutover(
            args.database, recipient_ref=args.recipient_ref,
        )
    else:
        report = inspect_message_predecessor(
            args.database, recipient_ref=args.recipient_ref,
        )
    print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
    return 0 if report.get("ready", report.get("status") in {"committed", "already-current"}) else 2


if __name__ == "__main__":
    raise SystemExit(main())
