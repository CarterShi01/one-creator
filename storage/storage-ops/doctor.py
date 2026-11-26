#!/usr/bin/env python3
"""Compatibility CLI for the importable Storage Doctor implementation."""

from __future__ import annotations

import sys
from pathlib import Path


REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from storage.doctor import build_report, main  # noqa: E402,F401


if __name__ == "__main__":
    raise SystemExit(main())
