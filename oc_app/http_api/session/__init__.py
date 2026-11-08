"""Browser cookie sessions, official identity handoff and desktop app sessions."""

from .application import SESSION_PATHS, SessionHttpApplication, safe_return_to
from .config import HandoffIdentityConfig, SessionConfig

__all__ = [
    "HandoffIdentityConfig", "SESSION_PATHS", "SessionConfig", "SessionHttpApplication",
    "safe_return_to",
]
