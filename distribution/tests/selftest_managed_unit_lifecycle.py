#!/usr/bin/env python3
"""Managed-unit ledger owns native integrations and preserves user modifications."""

from __future__ import annotations

import hashlib
import json
import tempfile
from pathlib import Path

from distribution.client.managed_units import record, remove


def digest(body: bytes) -> str:
    return "sha256:" + hashlib.sha256(body).hexdigest()


def main() -> int:
    with tempfile.TemporaryDirectory() as temporary:
        base = Path(temporary)
        root, state, unit = base / "component", base / "state" / "user.json", base / "unit.service"
        root.mkdir(); state.parent.mkdir()
        owned = root / "owned.py"; owned.write_text("owned\n")
        changed = root / "changed.py"; changed.write_text("before\n")
        unit.write_text("unit\n")
        runtime = root / ".runtime"; runtime.mkdir(); (runtime / "stamp").write_text("1")
        state.write_text(json.dumps({
            "schema": "oc.installed-state/1", "target": "example",
            "owned_files": [
                {"path": "owned.py", "digest": digest(b"owned\n")},
                {"path": "changed.py", "digest": digest(b"before\n")},
            ],
        }))
        record(state, activation="disabled", integrations=[("service", unit)],
               runtime_paths=[".runtime"])
        ledger = json.loads(state.read_text())
        assert ledger["activation"] == "disabled" and ledger["integrations"][0]["path"] == str(unit)
        changed.write_text("user edit\n")
        result = remove(root, state)
        assert not result["ok"] and not owned.exists() and not unit.exists() and not runtime.exists()
        assert changed.read_text() == "user edit\n"
        assert not state.exists() and Path(result["archive"]).is_file()
        assert result["preserved"] == [{"path": str(changed), "reason": "modified"}]
    print("OC managed-unit lifecycle: integration ledger and modified-file preservation pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
