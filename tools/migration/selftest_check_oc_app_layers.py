#!/usr/bin/env python3
"""Regression check for the layer guard's import parser."""

from __future__ import annotations

import tempfile
from pathlib import Path

from check_oc_app_layers import forbidden


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="oc-app-layer-") as directory:
        path = Path(directory) / "probe.py"
        path.write_text("from oc_app.persistence import object_db\nimport contexture\n", encoding="utf-8")
        assert set(forbidden(path, ("contexture", "persistence"))) == {"contexture", "oc_app.persistence"}
    print("oc_app layering selftest: import boundary parser passes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
