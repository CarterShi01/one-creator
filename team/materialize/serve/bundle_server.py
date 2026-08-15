#!/usr/bin/env python3
"""Compatibility entrypoint. Canonical implementation is distribution/bundle/bundle_server.py."""
from pathlib import Path
import runpy

REPO = Path(__file__).resolve().parents[3]
runpy.run_path(str(REPO / "distribution" / "bundle" / "bundle_server.py"), run_name="__main__")
