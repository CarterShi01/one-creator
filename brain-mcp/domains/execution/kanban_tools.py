"""Facade re-exporting card and run semantics from backend modules.

Card semantics (markdown-based) are in kanban_backlog_facade.
Run semantics (lease+event based) are in kanban_backlog_run.

This module shields 16+ callsites from backend implementation details.
Import order matters: kanban_backlog_run must come after facade (board_activity override).

See docs/design/1-citizens/workitem.md.
"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

# WARN: Import order matters (see module docstring; run must come after facade).
from kanban_backlog_facade import *    # noqa: F401,F403
from kanban_backlog_run import *       # noqa: F401,F403

import kanban_backlog_run as _RUN      # noqa: E402 —— 下面两处要按名取,不能靠 `import *`

# Note: `import *` excludes names starting with underscore (internal helpers).
# Callsites needing backend internals should import those modules directly.

BRIDGE_SKILL = _RUN.BRIDGE_SKILL


def register_external_executor(fn):
    """Register predicate for external hand executor identification.

    WARN: This IS register_run_plane(external_executor=…), not a separate registration point.
    Delegates to the run plane to maintain single source of truth.
    """
    _RUN.register_run_plane(external_executor=fn)
