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


def paths():
    storage.root(required=True)
    storage.require_activation(storage.OC_CORE_SCOPE)
    return (
        storage.location("storage.repository", purpose="admin").path,
        storage.container_path("ledger.usage") / "usage-sweep-state.json",
        storage.container_path("ledger.usage") / "learning-report-state.json",
    )


def main():
    for path in paths():
        print(os.fspath(path))


if __name__ == "__main__":
    main()
