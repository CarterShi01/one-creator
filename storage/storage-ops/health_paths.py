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
    if storage.configured():
        storage.root(required=True)
        storage.require_activation(storage.OC_CORE_SCOPE)
        return (
            storage.location("storage.repository", purpose="admin").path,
            storage.container_path("ledger.usage") / "resource-usage.jsonl",
            storage.container_path("ledger.reflux") / "pending.md",
        )
    # This compatibility branch is contained inside Storage and disappears after cutover.
    home = (os.environ.get("OC_HERMES_HOME") or os.environ.get("HERMES_HOME")
            or os.fspath(REPO / "hermes-home"))
    legacy = Path(home).expanduser().resolve()
    return (
        legacy,
        legacy / "projects/one-creator/resource-usage.jsonl",
        legacy / "memories/.reflux/pending.md",
    )


def main():
    for path in paths():
        print(os.fspath(path))


if __name__ == "__main__":
    main()
