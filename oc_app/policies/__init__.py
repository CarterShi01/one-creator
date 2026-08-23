"""Application-wide policies shared by Contexture controllers and use cases.

Policies hold cross-domain decisions.  They are deliberately not a second
domain-model framework: each domain still owns its own business invariants.
"""

from .principal import Caller, caller_from_current_principal

__all__ = ["Caller", "caller_from_current_principal"]
