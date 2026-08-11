#!/usr/bin/env python3
"""Prove the Kanban↔Storage seam without editing Kanban's composition root.

Kanban owns Card/DAG behavior.  Storage owns the physical ``work.unit``
location.  The existing ``register_memory_space(unit_dir=...)`` port is the
only seam required between them.
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path


REPO = Path(__file__).resolve().parents[2]
BRAIN = REPO / "brain-mcp"
for item in (str(REPO), str(BRAIN)):
    if item not in sys.path:
        sys.path.insert(0, item)

import _paths  # noqa: F401,E402 — installs brain-mcp's flat internal imports
import backlog_backend  # noqa: E402
from storage.api import StorageCatalog  # noqa: E402


def main():
    checks = []

    def check(name, condition, got=None):
        ok = bool(condition)
        checks.append(ok)
        print(("PASS " if ok else "FAIL ") + name)
        if not ok and got is not None:
            print("  got: %r" % (got,))

    saved = {key: os.environ.get(key) for key in ("HERMES_HOME", "OC_MEMORY_ROOT")}
    try:
        # If the port is bypassed, either trap would visibly poison the result.
        os.environ["HERMES_HOME"] = "/trap/hermes-home"
        os.environ["OC_MEMORY_ROOT"] = "/trap/memory"
        with tempfile.TemporaryDirectory(prefix="oc-storage-backlog-seam-") as tmp:
            catalog = StorageCatalog(storage_root=tmp)

            def unit_dir(project, unit):
                return str(catalog.location("work.unit", project=project, unit=unit).path)

            backlog_backend.register_memory_space(
                projects=lambda: ["one-creator"],
                units=lambda project: ["wi_123-demo"] if project == "one-creator" else [],
                unit_dir=unit_dir,
            )
            got = Path(backlog_backend.backlog_dir("one-creator", "wi_123-demo"))
            expected = (Path(tmp) / "durable/git/projects/one-creator/work/wi_123-demo/backlog").resolve()
            check("BACKLOG_CWD 接缝只走 Storage work.unit", got == expected, got)
            check("Hermes/Memory 诱饵路径没有泄漏进结果",
                  "/trap/" not in str(got), got)
            check("接缝只寻址，不提前创建 Backlog authority", not got.exists())
    finally:
        for key, value in saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    print("\nBacklog seam selftest: %d 过 · %d 败" % (
        sum(checks), len(checks) - sum(checks)))
    return 0 if all(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
