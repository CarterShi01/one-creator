"""Generated from an MCP tools/list contract.  DO NOT EDIT."""

from __future__ import annotations

from typing import Any

from oc_app.capabilities.team.external_mcp.tool import ExternalMcpTool

CONTRACT_DIGEST = 'sha256:0e980c3e4229b17b5db984706fa34ea345d4cbd1de2f675b1159aafb83468970'

class BrowserClick(ExternalMcpTool):
    binding_id = 'playwright'
    wire_name = 'browser_click'
    input_schema = {'$schema': 'https://json-schema.org/draft/2020-12/schema', 'type': 'object', 'properties': {'element': {'description': 'Human-readable element description used to obtain permission to interact with the element', 'type': 'string'}, 'target': {'type': 'string', 'description': 'Exact target element reference from the page snapshot, or a unique element selector'}, 'doubleClick': {'description': 'Whether to perform a double click instead of a single click', 'type': 'boolean'}, 'button': {'description': 'Button to click, defaults to left', 'type': 'string', 'enum': ['left', 'right', 'middle']}, 'modifiers': {'description': 'Modifier keys to press', 'type': 'array', 'items': {'type': 'string', 'enum': ['Alt', 'Control', 'ControlOrMeta', 'Meta', 'Shift']}}}, 'required': ['target'], 'additionalProperties': False}

    def __init__(self) -> None:
        super().__init__(description='Perform click on a web page', read_only=False)

    async def invoke(self, **arguments: Any) -> Any:
        return await self._call(arguments)


class BrowserFillForm(ExternalMcpTool):
    binding_id = 'playwright'
    wire_name = 'browser_fill_form'
    input_schema = {'$schema': 'https://json-schema.org/draft/2020-12/schema', 'type': 'object', 'properties': {'fields': {'type': 'array', 'items': {'type': 'object', 'properties': {'element': {'description': 'Human-readable element description used to obtain permission to interact with the element', 'type': 'string'}, 'target': {'type': 'string', 'description': 'Exact target element reference from the page snapshot, or a unique element selector'}, 'name': {'type': 'string', 'description': 'Human-readable field name'}, 'type': {'type': 'string', 'enum': ['textbox', 'checkbox', 'radio', 'combobox', 'slider'], 'description': 'Type of the field'}, 'value': {'type': 'string', 'description': 'Value to fill in the field. If the field is a checkbox, the value should be `true` or `false`. If the field is a combobox, the value should be the text of the option.'}}, 'required': ['target', 'name', 'type', 'value'], 'additionalProperties': False}, 'description': 'Fields to fill in'}}, 'required': ['fields'], 'additionalProperties': False}

    def __init__(self) -> None:
        super().__init__(description='Fill multiple form fields', read_only=False)

    async def invoke(self, **arguments: Any) -> Any:
        return await self._call(arguments)


class BrowserHover(ExternalMcpTool):
    binding_id = 'playwright'
    wire_name = 'browser_hover'
    input_schema = {'$schema': 'https://json-schema.org/draft/2020-12/schema', 'type': 'object', 'properties': {'element': {'description': 'Human-readable element description used to obtain permission to interact with the element', 'type': 'string'}, 'target': {'type': 'string', 'description': 'Exact target element reference from the page snapshot, or a unique element selector'}}, 'required': ['target'], 'additionalProperties': False}

    def __init__(self) -> None:
        super().__init__(description='Hover over element on page', read_only=False)

    async def invoke(self, **arguments: Any) -> Any:
        return await self._call(arguments)


class BrowserNavigate(ExternalMcpTool):
    binding_id = 'playwright'
    wire_name = 'browser_navigate'
    input_schema = {'$schema': 'https://json-schema.org/draft/2020-12/schema', 'type': 'object', 'properties': {'url': {'type': 'string', 'description': 'The URL to navigate to'}}, 'required': ['url'], 'additionalProperties': False}

    def __init__(self) -> None:
        super().__init__(description='Navigate to a URL', read_only=False)

    async def invoke(self, **arguments: Any) -> Any:
        return await self._call(arguments)


class BrowserNavigateBack(ExternalMcpTool):
    binding_id = 'playwright'
    wire_name = 'browser_navigate_back'
    input_schema = {'$schema': 'https://json-schema.org/draft/2020-12/schema', 'type': 'object', 'properties': {}, 'additionalProperties': False}

    def __init__(self) -> None:
        super().__init__(description='Go back to the previous page in the history', read_only=False)

    async def invoke(self, **arguments: Any) -> Any:
        return await self._call(arguments)


class BrowserPressKey(ExternalMcpTool):
    binding_id = 'playwright'
    wire_name = 'browser_press_key'
    input_schema = {'$schema': 'https://json-schema.org/draft/2020-12/schema', 'type': 'object', 'properties': {'key': {'type': 'string', 'description': 'Name of the key to press or a character to generate, such as `ArrowLeft` or `a`'}}, 'required': ['key'], 'additionalProperties': False}

    def __init__(self) -> None:
        super().__init__(description='Press a key on the keyboard', read_only=False)

    async def invoke(self, **arguments: Any) -> Any:
        return await self._call(arguments)


class BrowserResize(ExternalMcpTool):
    binding_id = 'playwright'
    wire_name = 'browser_resize'
    input_schema = {'$schema': 'https://json-schema.org/draft/2020-12/schema', 'type': 'object', 'properties': {'width': {'type': 'number', 'description': 'Width of the browser window'}, 'height': {'type': 'number', 'description': 'Height of the browser window'}}, 'required': ['width', 'height'], 'additionalProperties': False}

    def __init__(self) -> None:
        super().__init__(description='Resize the browser window', read_only=False)

    async def invoke(self, **arguments: Any) -> Any:
        return await self._call(arguments)


class BrowserSelectOption(ExternalMcpTool):
    binding_id = 'playwright'
    wire_name = 'browser_select_option'
    input_schema = {'$schema': 'https://json-schema.org/draft/2020-12/schema', 'type': 'object', 'properties': {'element': {'description': 'Human-readable element description used to obtain permission to interact with the element', 'type': 'string'}, 'target': {'type': 'string', 'description': 'Exact target element reference from the page snapshot, or a unique element selector'}, 'values': {'type': 'array', 'items': {'type': 'string'}, 'description': 'Array of values to select in the dropdown. This can be a single value or multiple values.'}}, 'required': ['target', 'values'], 'additionalProperties': False}

    def __init__(self) -> None:
        super().__init__(description='Select an option in a dropdown', read_only=False)

    async def invoke(self, **arguments: Any) -> Any:
        return await self._call(arguments)


class BrowserSnapshot(ExternalMcpTool):
    binding_id = 'playwright'
    wire_name = 'browser_snapshot'
    input_schema = {'$schema': 'https://json-schema.org/draft/2020-12/schema', 'type': 'object', 'properties': {'target': {'description': 'Exact target element reference from the page snapshot, or a unique element selector', 'type': 'string'}, 'filename': {'description': 'Save snapshot to markdown file instead of returning it in the response.', 'type': 'string'}, 'depth': {'description': 'Limit the depth of the snapshot tree', 'type': 'number'}, 'boxes': {'description': "Include each element's bounding box as [box=x,y,width,height] in the snapshot. Coordinates are viewport-relative, in CSS pixels (Element.getBoundingClientRect)", 'type': 'boolean'}}, 'additionalProperties': False}

    def __init__(self) -> None:
        super().__init__(description='Capture accessibility snapshot of the current page, this is better than screenshot', read_only=True)

    async def invoke(self, **arguments: Any) -> Any:
        return await self._call(arguments)


class BrowserTakeScreenshot(ExternalMcpTool):
    binding_id = 'playwright'
    wire_name = 'browser_take_screenshot'
    input_schema = {'$schema': 'https://json-schema.org/draft/2020-12/schema', 'type': 'object', 'properties': {'element': {'description': 'Human-readable element description used to obtain permission to interact with the element', 'type': 'string'}, 'target': {'description': 'Exact target element reference from the page snapshot, or a unique element selector', 'type': 'string'}, 'type': {'default': 'png', 'description': 'Image format for the screenshot. Default is png.', 'type': 'string', 'enum': ['png', 'jpeg']}, 'filename': {'description': 'File name to save the screenshot to. Defaults to `page-{timestamp}.{png|jpeg}` if not specified. Prefer relative file names to stay within the output directory.', 'type': 'string'}, 'fullPage': {'description': 'When true, takes a screenshot of the full scrollable page, instead of the currently visible viewport. Cannot be used with element screenshots.', 'type': 'boolean'}}, 'required': ['type'], 'additionalProperties': False}

    def __init__(self) -> None:
        super().__init__(description="Take a screenshot of the current page. You can't perform actions based on the screenshot, use browser_snapshot for actions.", read_only=True)

    async def invoke(self, **arguments: Any) -> Any:
        return await self._call(arguments)


class BrowserType(ExternalMcpTool):
    binding_id = 'playwright'
    wire_name = 'browser_type'
    input_schema = {'$schema': 'https://json-schema.org/draft/2020-12/schema', 'type': 'object', 'properties': {'element': {'description': 'Human-readable element description used to obtain permission to interact with the element', 'type': 'string'}, 'target': {'type': 'string', 'description': 'Exact target element reference from the page snapshot, or a unique element selector'}, 'text': {'type': 'string', 'description': 'Text to type into the element'}, 'submit': {'description': 'Whether to submit entered text (press Enter after)', 'type': 'boolean'}, 'slowly': {'description': 'Whether to type one character at a time. Useful for triggering key handlers in the page. By default entire text is filled in at once.', 'type': 'boolean'}}, 'required': ['target', 'text'], 'additionalProperties': False}

    def __init__(self) -> None:
        super().__init__(description='Type text into editable element', read_only=False)

    async def invoke(self, **arguments: Any) -> Any:
        return await self._call(arguments)


class BrowserWaitFor(ExternalMcpTool):
    binding_id = 'playwright'
    wire_name = 'browser_wait_for'
    input_schema = {'$schema': 'https://json-schema.org/draft/2020-12/schema', 'type': 'object', 'properties': {'time': {'description': 'The time to wait in seconds', 'type': 'number'}, 'text': {'description': 'The text to wait for', 'type': 'string'}, 'textGone': {'description': 'The text to wait for to disappear', 'type': 'string'}}, 'additionalProperties': False}

    def __init__(self) -> None:
        super().__init__(description='Wait for text to appear or disappear or a specified time to pass', read_only=True)

    async def invoke(self, **arguments: Any) -> Any:
        return await self._call(arguments)


TOOLS = (BrowserClick, BrowserFillForm, BrowserHover, BrowserNavigate, BrowserNavigateBack, BrowserPressKey, BrowserResize, BrowserSelectOption, BrowserSnapshot, BrowserTakeScreenshot, BrowserType, BrowserWaitFor)

__all__ = ['BrowserClick', 'BrowserFillForm', 'BrowserHover', 'BrowserNavigate', 'BrowserNavigateBack', 'BrowserPressKey', 'BrowserResize', 'BrowserSelectOption', 'BrowserSnapshot', 'BrowserTakeScreenshot', 'BrowserType', 'BrowserWaitFor', 'TOOLS', 'CONTRACT_DIGEST']
