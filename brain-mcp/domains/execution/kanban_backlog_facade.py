"""Compatibility import for WorkExecution Card/DAG semantics."""

import sys
from pathlib import Path

_REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
if str(_REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPOSITORY_ROOT))

from oc_app.domains.work_execution.infrastructure import cards as _cards  # noqa: E402

# Historical selftests and integration code inspect selected implementation
# constants (for example ``_STATUS``).  Re-export the module namespace while
# this compatibility name remains; native consumers import ``cards`` directly.
globals().update({name: value for name, value in vars(_cards).items()
                  if not name.startswith("__")})
__all__ = _cards.__all__
