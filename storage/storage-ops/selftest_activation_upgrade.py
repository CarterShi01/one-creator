#!/usr/bin/env python3
"""Activation v1 evidence is preserved only through an explicit v2 upgrade."""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path


REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from storage.activation import (StorageActivationError, read_activation,  # noqa: E402
                                require_activation, upgrade_v1_activation)
from storage.api import StorageCatalog  # noqa: E402


def main():
    checks = []

    def check(name, condition):
        checks.append(bool(condition))
        print(("PASS " if condition else "FAIL ") + name)

    with tempfile.TemporaryDirectory(prefix="oc-storage-activation-v2-") as temporary:
        catalog = StorageCatalog(storage_root=temporary)
        path = catalog.location("storage.activation", purpose="admin").path
        path.parent.mkdir(parents=True)
        scopes = {
            "memory-work": {"status": "verified", "mode": "migrated",
                            "source_digest": "sha256:memory", "evidence": {"count": 3}},
            "oc-core": {"status": "verified", "mode": "fresh",
                        "source_digest": "sha256:core", "evidence": {"empty": True}},
        }
        path.write_text(json.dumps({"schema": 1, "layout_version": 1,
                                    "scopes": scopes}), encoding="utf-8")
        try:
            require_activation("memory-work", catalog)
        except StorageActivationError:
            check("runtime rejects stale layout v1 activation", True)
        else:
            check("runtime rejects stale layout v1 activation", False)

        upgraded = upgrade_v1_activation(
            source_layout_digest="sha256:reviewed-layout-v1", value=catalog)
        check("explicit upgrade records a classification-only receipt",
              upgraded.get("layout_version") == 2
              and upgraded.get("classification_upgrade", {}).get("classification_only") is True)
        check("explicit upgrade preserves every scope evidence byte-for-byte",
              upgraded.get("scopes") == scopes)
        check("upgraded activation is accepted by runtime",
              require_activation("memory-work", catalog).get("source_digest") == "sha256:memory")
        check("persisted activation is layout v2", read_activation(catalog) == upgraded)

    print("\nStorage activation v2 selftest: %d passed, %d failed" %
          (sum(checks), len(checks) - sum(checks)))
    return 0 if all(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
