"""Compatibility import for Runner-owned dispatch wake-up hints."""

import sys
from pathlib import Path


_REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
if str(_REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPOSITORY_ROOT))

from runner.oc_runner.dispatch import *  # noqa: F403,E402
from runner.oc_runner.dispatch import __all__
