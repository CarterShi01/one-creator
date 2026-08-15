#!/usr/bin/env python3
"""Compatibility spelling for the DomainSurface drift gate."""
from __future__ import annotations

import runpy
import sys
from pathlib import Path

path = Path(__file__).with_name("compile-surfaces.py")
module = runpy.run_path(str(path))
if "--check" not in sys.argv:
    sys.argv.append("--check")
raise SystemExit(module["main"]())
