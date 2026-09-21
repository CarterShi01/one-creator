"""Generated from an MCP tools/list contract.  DO NOT EDIT."""

from __future__ import annotations

from typing import Any

from oc_app.capabilities.team.external_mcp.tool import ExternalMcpTool

CONTRACT_DIGEST = 'sha256:5284097351cf97f6d9903cfb6490ed9b008875af9422e4896b3f7f6e6135ac7b'

class Click(ExternalMcpTool):
    binding_id = 'a-cu'
    wire_name = 'click'
    input_schema = {'additionalProperties': False, 'properties': {'app': {'description': 'App name or bundle identifier', 'type': 'string'}, 'click_count': {'description': 'Number of clicks. Defaults to 1', 'type': 'integer'}, 'element_index': {'description': 'Element index to click', 'type': 'string'}, 'mouse_button': {'description': 'Mouse button to click. Defaults to left.', 'enum': ['left', 'right', 'middle'], 'type': 'string'}, 'x': {'description': 'X coordinate in screenshot pixel coordinates', 'type': 'number'}, 'y': {'description': 'Y coordinate in screenshot pixel coordinates', 'type': 'number'}}, 'required': ['app'], 'type': 'object'}

    def __init__(self) -> None:
        super().__init__(description='Click an element by index or pixel coordinates from screenshot. This tool is part of plugin `Computer Use`.', read_only=False)

    async def invoke(self, **arguments: Any) -> Any:
        return await self._call(arguments)


class Drag(ExternalMcpTool):
    binding_id = 'a-cu'
    wire_name = 'drag'
    input_schema = {'additionalProperties': False, 'properties': {'app': {'description': 'App name or bundle identifier', 'type': 'string'}, 'from_x': {'description': 'Start X coordinate', 'type': 'number'}, 'from_y': {'description': 'Start Y coordinate', 'type': 'number'}, 'to_x': {'description': 'End X coordinate', 'type': 'number'}, 'to_y': {'description': 'End Y coordinate', 'type': 'number'}}, 'required': ['app', 'from_x', 'from_y', 'to_x', 'to_y'], 'type': 'object'}

    def __init__(self) -> None:
        super().__init__(description='Drag from one point to another using pixel coordinates. This tool is part of plugin `Computer Use`.', read_only=False)

    async def invoke(self, **arguments: Any) -> Any:
        return await self._call(arguments)


class GetAppState(ExternalMcpTool):
    binding_id = 'a-cu'
    wire_name = 'get_app_state'
    input_schema = {'additionalProperties': False, 'properties': {'app': {'description': 'App name or bundle identifier', 'type': 'string'}}, 'required': ['app'], 'type': 'object'}

    def __init__(self) -> None:
        super().__init__(description="Get the state of an already running app's key window and return a screenshot and accessibility tree. This must be called once per assistant turn before interacting with the app. This tool is part of plugin `Computer Use`.", read_only=True)

    async def invoke(self, **arguments: Any) -> Any:
        return await self._call(arguments)


class ListApps(ExternalMcpTool):
    binding_id = 'a-cu'
    wire_name = 'list_apps'
    input_schema = {'additionalProperties': False, 'properties': {}, 'type': 'object'}

    def __init__(self) -> None:
        super().__init__(description='List the apps on this computer. Returns the set of apps that are currently running, as well as any that have been used in the last 14 days, including details on usage frequency. This tool is part of plugin `Computer Use`.', read_only=True)

    async def invoke(self, **arguments: Any) -> Any:
        return await self._call(arguments)


class PerformSecondaryAction(ExternalMcpTool):
    binding_id = 'a-cu'
    wire_name = 'perform_secondary_action'
    input_schema = {'additionalProperties': False, 'properties': {'action': {'description': 'Secondary accessibility action name', 'type': 'string'}, 'app': {'description': 'App name or bundle identifier', 'type': 'string'}, 'element_index': {'description': 'Element identifier', 'type': 'string'}}, 'required': ['app', 'element_index', 'action'], 'type': 'object'}

    def __init__(self) -> None:
        super().__init__(description='Invoke a secondary accessibility action exposed by an element. This tool is part of plugin `Computer Use`.', read_only=False)

    async def invoke(self, **arguments: Any) -> Any:
        return await self._call(arguments)


class PressKey(ExternalMcpTool):
    binding_id = 'a-cu'
    wire_name = 'press_key'
    input_schema = {'additionalProperties': False, 'properties': {'app': {'description': 'App name or bundle identifier', 'type': 'string'}, 'key': {'description': 'Key or key-combination to press', 'type': 'string'}}, 'required': ['app', 'key'], 'type': 'object'}

    def __init__(self) -> None:
        super().__init__(description='Press a key or key-combination on the keyboard, including modifier and navigation keys.\n  - This supports xdotool\'s `key` syntax.\n  - Examples: "a", "Return", "Tab", "super+c", "Up", "KP_0" (for the numpad 0). This tool is part of plugin `Computer Use`.', read_only=False)

    async def invoke(self, **arguments: Any) -> Any:
        return await self._call(arguments)


class Scroll(ExternalMcpTool):
    binding_id = 'a-cu'
    wire_name = 'scroll'
    input_schema = {'additionalProperties': False, 'properties': {'app': {'description': 'App name or bundle identifier', 'type': 'string'}, 'direction': {'description': 'Scroll direction: up, down, left, or right', 'type': 'string'}, 'element_index': {'description': 'Element identifier', 'type': 'string'}, 'pages': {'description': 'Number of pages to scroll. Fractional values are supported. Defaults to 1', 'type': 'number'}}, 'required': ['app', 'element_index', 'direction'], 'type': 'object'}

    def __init__(self) -> None:
        super().__init__(description='Scroll an element in a direction by a number of pages. This tool is part of plugin `Computer Use`.', read_only=False)

    async def invoke(self, **arguments: Any) -> Any:
        return await self._call(arguments)


class SetValue(ExternalMcpTool):
    binding_id = 'a-cu'
    wire_name = 'set_value'
    input_schema = {'additionalProperties': False, 'properties': {'app': {'description': 'App name or bundle identifier', 'type': 'string'}, 'element_index': {'description': 'Element identifier', 'type': 'string'}, 'value': {'description': 'Value to assign', 'type': 'string'}}, 'required': ['app', 'element_index', 'value'], 'type': 'object'}

    def __init__(self) -> None:
        super().__init__(description='Set the value of a settable accessibility element. This tool is part of plugin `Computer Use`.', read_only=False)

    async def invoke(self, **arguments: Any) -> Any:
        return await self._call(arguments)


class TypeText(ExternalMcpTool):
    binding_id = 'a-cu'
    wire_name = 'type_text'
    input_schema = {'additionalProperties': False, 'properties': {'app': {'description': 'App name or bundle identifier', 'type': 'string'}, 'text': {'description': 'Literal text to type', 'type': 'string'}}, 'required': ['app', 'text'], 'type': 'object'}

    def __init__(self) -> None:
        super().__init__(description='Type literal text using keyboard input. This tool is part of plugin `Computer Use`.', read_only=False)

    async def invoke(self, **arguments: Any) -> Any:
        return await self._call(arguments)


TOOLS = (Click, Drag, GetAppState, ListApps, PerformSecondaryAction, PressKey, Scroll, SetValue, TypeText)

__all__ = ['Click', 'Drag', 'GetAppState', 'ListApps', 'PerformSecondaryAction', 'PressKey', 'Scroll', 'SetValue', 'TypeText', 'TOOLS', 'CONTRACT_DIGEST']
