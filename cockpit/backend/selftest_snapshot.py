"""Cockpit snapshot is a native projection and fails soft per source."""
from __future__ import annotations

import tempfile
from pathlib import Path

from .snapshot import build
from . import http_api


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
    # Cockpit may only issue control operations which do not forge a Runner
    # lease holder.  Completion/blocking remain Runner-owned until an explicit
    # human-control use case exists.
    assert http_api._board_control("founder", {"action": "board.complete"}).get("error") == "unsupported_board_action"
    assert http_api._board_control("founder", {"action": "board.block"}).get("error") == "unsupported_board_action"
    source = Path(http_api.__file__).read_text(encoding="utf-8")
    assert '"goal": "goal/upsert-goal"' in source
    assert '"area": "goal/upsert-area"' in source
    assert 'path == "/v1/attention"' in source
    assert '"audit/append"' in source and 'path == "/v1/receipts"' in source
    assert '"notebook/capture"' in source and 'path == "/v1/notebook/captures"' in source
    assert '"team/create-draft"' in source and '"team/decide-draft"' in source
    print("cockpit backend: native fail-soft snapshot projection passes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
