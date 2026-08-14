#!/usr/bin/env python3
"""Run the isolated P13 safety contract test.

The tool's fixture lives only under temporary directories and exercises both
the non-destructive gates and a fully receipt-bound destructive retry.  No
configured Storage root or production principal is read.
"""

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
