"""Compatibility import for Runner-owned automated claim policy."""

import sys
from pathlib import Path

_REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
if str(_REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPOSITORY_ROOT))

from runner.oc_runner import policy as _policy  # noqa: E402

globals().update({name: value for name, value in vars(_policy).items()
                  if not name.startswith("__")})
__all__ = _policy.__all__
