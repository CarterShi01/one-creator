"""Compatibility import for WorkExecution Card mailbox edges."""

import sys
from pathlib import Path

_REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
if str(_REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPOSITORY_ROOT))

from oc_app.domains.work_execution.infrastructure import mailbox as _mailbox  # noqa: E402

globals().update({name: value for name, value in vars(_mailbox).items()
                  if not name.startswith("__")})
__all__ = _mailbox.__all__
