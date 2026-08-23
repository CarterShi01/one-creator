"""Compatibility import for the WorkExecution Backlog physical adapter."""

import sys
from pathlib import Path

_REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
if str(_REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPOSITORY_ROOT))

from oc_app.domains.work_execution.infrastructure import backlog as _backlog  # noqa: E402

globals().update({name: value for name, value in vars(_backlog).items()
                  if not name.startswith("__")})
__all__ = _backlog.__all__
