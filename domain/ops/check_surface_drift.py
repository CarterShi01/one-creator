#!/usr/bin/env python3
"""Mechanical drift gate for the canonical DomainSurface release."""
from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from domain.compiler.build_surfaces import main  # noqa: E402

if "--check" not in sys.argv:
    sys.argv.append("--check")
raise SystemExit(main())
