"""Compatibility import for native OC Schedule immediate-run semantics."""
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[3]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from oc_app.domains.schedule.infrastructure import run_now as _native  # noqa: E402

globals().update({name: value for name, value in vars(_native).items() if not name.startswith("__")})
__all__ = [name for name in vars(_native) if not name.startswith("__")]
