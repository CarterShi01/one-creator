#!/usr/bin/env python3
"""Runner materializes only real Gateway toolsets under the lane ceiling."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from runner.oc_runner.tool_policy import materialize


def main() -> int:
    automation = {
        "version": 1, "filesystem": "workspace-write", "shell": True,
        "network": False, "derived_from": {"kind": "automation"},
    }
    receipt = materialize(automation, {"gateway": {}}, "hermes-acp")
    assert receipt["effective"]["toolsets"] == ["file", "terminal"]
    assert "oc-app-runner" not in receipt["effective"]["toolsets"]

    narrowed = materialize(
        automation, {"gateway": {"toolsets": ["file"]}}, "hermes-acp"
    )
    assert narrowed["effective"]["toolsets"] == ["file"]

    read_only = {**automation, "filesystem": "read-only", "shell": False}
    assert materialize(read_only, {"gateway": {}}, "hermes-acp")["effective"]["toolsets"] == []
    print("Runner tool policy: real Gateway aliases and lane ceilings pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
