"""Omnigent provider adapter and AgentSpec materializer."""

from .agent_spec import (
    AgentSpecRequest, CompiledAgentSpec, ManagedAgentSpec,
    compile_agent_spec, materialize_execution_grant,
)
from .provider import (
    DisabledHandsProvider, OmnigentHandsProvider, configured_hands_provider,
)

__all__ = [
    "AgentSpecRequest", "CompiledAgentSpec", "DisabledHandsProvider",
    "ManagedAgentSpec", "OmnigentHandsProvider", "compile_agent_spec",
    "configured_hands_provider", "materialize_execution_grant",
]
