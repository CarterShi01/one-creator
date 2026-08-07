#!/usr/bin/env python3
"""Ensure the generated domain capability catalog matches domain.yaml files."""
from __future__ import annotations

import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))

cmd = [
    sys.executable,
    os.path.join(REPO, "capability", "materialize", "compile", "domain_catalog.py"),
    "--check",
]
result = subprocess.run(cmd, cwd=REPO, text=True, capture_output=True)
if result.returncode != 0:
    sys.stdout.write(result.stdout)
    sys.stderr.write(result.stderr)
    raise SystemExit(result.returncode)
print(result.stdout.strip())
print("domain catalog selftest: 1 过 · 0 败")
