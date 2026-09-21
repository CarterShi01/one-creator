"""External MCP implementation bindings for Team capabilities.

This package is capability-side integration metadata.  It is deliberately
separate from both the Team business Module and the runtime gateway Channel.
"""

from .binding import McpBinding, validate_bindings

__all__ = ["McpBinding", "validate_bindings"]
