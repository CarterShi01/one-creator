"""Compatibility import for WorkExecution-owned append-only run events."""

import sys
from pathlib import Path

_REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
if str(_REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPOSITORY_ROOT))

from oc_app.domains.work_execution.infrastructure import events as _events  # noqa: E402

globals().update({name: value for name, value in vars(_events).items()
                  if not name.startswith("__")})
__all__ = _events.__all__
