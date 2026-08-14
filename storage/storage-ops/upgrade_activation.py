#!/usr/bin/env python3
"""Explicitly upgrade Storage activation evidence after layout v2 review."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from storage.activation import upgrade_v1_activation  # noqa: E402
from storage.api import StorageCatalog  # noqa: E402


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--storage-root", required=True)
    parser.add_argument("--source-layout-digest", required=True)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        catalog = StorageCatalog(storage_root=args.storage_root)
        document = upgrade_v1_activation(
            source_layout_digest=args.source_layout_digest, value=catalog)
        payload = {"ok": True, "layout_version": document["layout_version"],
                   "classification_upgrade": document["classification_upgrade"],
                   "scope_count": len(document.get("scopes") or {})}
    except Exception as error:  # noqa: BLE001 - admin CLI must render failures.
        payload = {"ok": False, "error": str(error)}
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))
    else:
        print(("PASS " if payload["ok"] else "FAIL ") +
              ("Storage activation upgraded to layout v2" if payload["ok"]
               else payload["error"]))
    return 0 if payload["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
