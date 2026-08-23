"""Compatibility import for WorkExecution-owned lease truth."""

import sys
from pathlib import Path

_REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
if str(_REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPOSITORY_ROOT))

from oc_app.domains.work_execution.infrastructure import lease as _lease  # noqa: E402

globals().update({name: value for name, value in vars(_lease).items()
                  if not name.startswith("__")})
__all__ = _lease.__all__
