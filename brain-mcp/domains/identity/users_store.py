"""Compatibility import for the Account user-table authority."""

import sys
from pathlib import Path

_REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
if str(_REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPOSITORY_ROOT))

from oc_app.domains.account.infrastructure import users as _users  # noqa: E402

globals().update({name: value for name, value in vars(_users).items()
                  if not name.startswith("__")})
