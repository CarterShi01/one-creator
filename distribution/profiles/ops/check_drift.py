#!/usr/bin/env python3
"""Compatibility command for checking the Distribution profile release."""
from __future__ import annotations

import runpy
import sys
from pathlib import Path

if "--check" not in sys.argv:
    sys.argv.append("--check")
module = runpy.run_path(str(Path(__file__).with_name("compile.py")))
raise SystemExit(module["main"]())
