"""Generated from an MCP tools/list contract.  DO NOT EDIT."""

from __future__ import annotations

from typing import Any

from oc_app.capabilities.team.external_mcp.tool import ExternalMcpTool

CONTRACT_DIGEST = 'sha256:02b145d13964fdf97d91a6392e1253a09daf9c888156e27ca0d8bb6ebd440246'

class ContextureDiscover(ExternalMcpTool):
    binding_id = 'cointent'
    wire_name = 'contexture_discover'
    input_schema = {'properties': {}, 'type': 'object', 'title': 'contexture_discoverArguments'}

    def __init__(self) -> None:
        super().__init__(description='List the top-level capabilities this server serves, as short routing cards. Most are roles: open the one that matches the task; its sub-roles arrive with it, one level at a time, so a large tree costs only the branch you enter. A role card is a name, a sentence, and the ref that opens it — instructions and what a role holds arrive on opening, never here.', read_only=True)

    async def invoke(self, **arguments: Any) -> Any:
        return await self._call(arguments)


class ContextureInvoke(ExternalMcpTool):
    binding_id = 'cointent'
    wire_name = 'contexture_invoke'
    input_schema = {'properties': {'ref': {'title': 'Ref', 'type': 'string'}, 'arguments': {'anyOf': [{'additionalProperties': True, 'type': 'object'}, {'type': 'null'}], 'default': None, 'title': 'Arguments'}}, 'required': ['ref'], 'type': 'object', 'title': 'contexture_invokeArguments'}

    def __init__(self) -> None:
        super().__init__(description='Run a tool that changes something. Use this for every tool whose card says read_only: false. The ref and arguments come from that card. A read-only tool is refused here, so that a host can tell the two apart before a human is asked to approve anything.', read_only=False)

    async def invoke(self, **arguments: Any) -> Any:
        return await self._call(arguments)


class ContextureInvokeReadOnly(ExternalMcpTool):
    binding_id = 'cointent'
    wire_name = 'contexture_invoke_read_only'
    input_schema = {'properties': {'ref': {'title': 'Ref', 'type': 'string'}, 'arguments': {'anyOf': [{'additionalProperties': True, 'type': 'object'}, {'type': 'null'}], 'default': None, 'title': 'Arguments'}}, 'required': ['ref'], 'type': 'object', 'title': 'contexture_invoke_read_onlyArguments'}

    def __init__(self) -> None:
        super().__init__(description='Run a tool that leaves the world unchanged. Use this for every tool whose card says read_only: true. The ref and arguments come from that card. A tool that is not read-only is refused here.', read_only=True)

    async def invoke(self, **arguments: Any) -> Any:
        return await self._call(arguments)


class ContextureOpen(ExternalMcpTool):
    binding_id = 'cointent'
    wire_name = 'contexture_open'
    input_schema = {'properties': {'ref': {'title': 'Ref', 'type': 'string'}}, 'required': ['ref'], 'type': 'object', 'title': 'contexture_openArguments'}

    def __init__(self) -> None:
        super().__init__(description="Open one role, skill or tool by ref. Opening a role returns its instructions and a card for every skill, tool and sub-role it holds, each with the ref that opens it and each tool with the schema needed to call it. Opening a skill returns its complete procedure, available here and nowhere else. A tool's card is already complete, so run the tool rather than opening it. Pass a ref taken from a card; never assemble one.", read_only=True)

    async def invoke(self, **arguments: Any) -> Any:
        return await self._call(arguments)


TOOLS = (ContextureDiscover, ContextureInvoke, ContextureInvokeReadOnly, ContextureOpen)

__all__ = ['ContextureDiscover', 'ContextureInvoke', 'ContextureInvokeReadOnly', 'ContextureOpen', 'TOOLS', 'CONTRACT_DIGEST']
