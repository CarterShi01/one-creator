"""Compatibility import for WorkExecution runtime/card lifecycle services."""

import sys
from pathlib import Path

_REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
if str(_REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPOSITORY_ROOT))

from oc_app.domains.work_execution.infrastructure import run as _run  # noqa: E402

globals().update({name: value for name, value in vars(_run).items()
                  if not name.startswith("__")})
__all__ = _run.__all__
