#!/usr/bin/env python3
"""Compatibility entrypoint. Canonical test is distribution/tests/selftest_bundle.py."""
from pathlib import Path
import runpy

REPO = Path(__file__).resolve().parents[3]
runpy.run_path(str(REPO / "distribution" / "tests" / "selftest_bundle.py"), run_name="__main__")
