"""Compatibility import for the retired Brain-MCP execution package.

The HITL format and its pending/resolved state machine are owned by
``oc_app.domains.work_execution``. This remains only while legacy handlers
still import the historical flat module name.
"""

import sys
from pathlib import Path


# Legacy launchers historically set only ``PYTHONPATH=brain-mcp``. Keep that
# invocation working while this temporary shim exists; native callers import
# ``oc_app`` directly and never traverse this path.
_REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
if str(_REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPOSITORY_ROOT))

from oc_app.domains.work_execution.models.pending import *  # noqa: F403,E402
from oc_app.domains.work_execution.models.pending import __all__
