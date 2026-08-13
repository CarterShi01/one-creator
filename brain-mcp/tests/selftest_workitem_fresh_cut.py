#!/usr/bin/env python3
"""Run the read-only P13 deletion-manifest contract test."""

import os
import subprocess
import sys


BRAIN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(BRAIN)
result = subprocess.run(
    [sys.executable, os.path.join(REPO, "tools", "workitem_fresh_cut.py"), "--selftest"],
    check=False,
)
raise SystemExit(result.returncode)
