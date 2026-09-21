"""Shared execution plumbing for contract-generated external MCP proxy Tools."""

from __future__ import annotations

from typing import Any, ClassVar

from contexture import ExplicitSchemaTool

from oc_app.capabilities.access import agent_gateway


class ExternalMcpTool(ExplicitSchemaTool):
    """A native upstream Tool whose public signature is generated from a snapshot."""

    binding_id: ClassVar[str]
    wire_name: ClassVar[str]
    input_schema: ClassVar[dict[str, Any]]

    def __init__(self, *, description: str, read_only: bool) -> None:
        super().__init__(name=type(self).wire_name, description=description,
                         input_schema=type(self).input_schema, read_only=read_only)

    async def _call(self, arguments: dict[str, Any]) -> Any:
        return await agent_gateway(self).call(
            type(self).binding_id,
            type(self).wire_name,
            arguments,
            read_only=self.read_only,
        )


__all__ = ["ExternalMcpTool"]
