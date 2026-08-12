"""brain-mcp - red/green cases for the upstream resource-ownership side table (implementation plan W2).

Thin wrapper around `tenancy/ownership.selftest()` -- the logic lives in
that module (so it can be run standalone); this file just wires it into
the `run-selftests.sh` gate.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import _paths  # noqa: F401,E402

import ownership  # noqa: E402

sys.exit(0 if ownership.selftest() else 1)
