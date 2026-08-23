"""Cockpit snapshot is a native projection and fails soft per source."""
from __future__ import annotations

import tempfile
from pathlib import Path

from .snapshot import build


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="oc-cockpit-backend-") as directory:
        root = Path(directory)
        # The empty root is intentional: unavailable data must be marked in
        # sources, never fabricated as an empty authoritative collection.
        document = build(principal="founder", storage_root=root)
    assert document["generator"] == "cockpit/backend"
    assert {"projects", "workitems", "team", "goals", "boards"} <= set(document["sources"])
    assert all("ok" in value and "fetched_at" in value for value in document["sources"].values())
    assert "brain-mcp" not in Path(__file__).with_name("snapshot.py").read_text(encoding="utf-8")
    print("cockpit backend: native fail-soft snapshot projection passes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
