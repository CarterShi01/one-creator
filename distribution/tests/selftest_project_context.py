#!/usr/bin/env python3
"""Offline parity gate for Project identity plan/render/apply."""

import os
import sys


REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if REPO not in sys.path:
    sys.path.insert(0, REPO)

from distribution.apply import project_context  # noqa: E402


if __name__ == "__main__":
    raise SystemExit(0 if project_context.selftest() else 1)
