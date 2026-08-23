"""Compatibility import for Runner-owned execution checkpoints.

External-run attempt/recovery state is owned by ``runner.oc_runner.execution``.
This shim exists only until the legacy Brain-MCP handlers are removed.
"""

import sys
from pathlib import Path


_REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
if str(_REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPOSITORY_ROOT))

from runner.oc_runner.execution import *  # noqa: F403,E402
from runner.oc_runner.execution import __all__
