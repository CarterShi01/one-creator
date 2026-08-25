#!/usr/bin/env python3
"""Audit/import the retired Distribution hash ledger into Account.

This is a one-time repository migration utility, not an Account runtime host.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from oc_app.modules.account.adapters.credentials import reconcile_legacy


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("legacy", type=Path)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    report = reconcile_legacy(args.legacy, apply=args.apply)
    print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
