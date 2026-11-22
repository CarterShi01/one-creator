"""System › 外部工具 status projection.

Team's external-tool forwarding (the AgentGateway channel and its MCP
bindings) was removed in 2026-11; the registry is built with no bindings, so
the System page shows an empty, honest list.
"""

from .projection import ExternalToolsProjection
from .status import BindingStatus, ExternalToolStatusRegistry

__all__ = ["BindingStatus", "ExternalToolStatusRegistry", "ExternalToolsProjection"]
