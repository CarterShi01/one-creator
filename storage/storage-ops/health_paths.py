#!/usr/bin/env python3
"""Resolve learning-heartbeat inputs through the Storage custody boundary."""

from __future__ import annotations

import os
import sys
from pathlib import Path


REPO = Path(__file__).resolve().parents[2]
if os.fspath(REPO) not in sys.path:
    sys.path.insert(0, os.fspath(REPO))

import storage  # noqa: E402


def paths(*, catalog=None, runtime=None):
    from oc_app.bootstrap.storage import configure_storage
    from oc_app.modules.team.adapters.sql_usage import UsageStore
    catalog, runtime = configure_storage(catalog=catalog, runtime=runtime,
        path=runtime.relational.path if runtime is not None else None)
    results, at = UsageStore(factory=runtime.relational).read_state()
    # A failed probe is not a healthy fresh sweep.
    healthy = results is not None and not any('__error__' in v for v in results.values())
    return (
        catalog.location("storage.repository", purpose="admin").path,
        str(int(at) if healthy else 0),
    )


def main():
    for path in paths():
        print(str(path))


if __name__ == "__main__":
    main()
