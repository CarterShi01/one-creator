"""Small, dependency-free types shared across OC App business modules."""

from .context import ContextBinding, ContextConfig, ContextEnvironment, validate_host
from .identity import Identifier, Revision

__all__ = [
    "ContextBinding",
    "ContextConfig",
    "ContextEnvironment",
    "Identifier",
    "Revision",
    "validate_host",
]
