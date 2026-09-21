"""Generated from an MCP tools/list contract.  DO NOT EDIT."""

from __future__ import annotations

from typing import Any

from oc_app.capabilities.team.external_mcp.tool import ExternalMcpTool

CONTRACT_DIGEST = 'sha256:f602a8dd05a728b26a3c507586e460b39ea6161513e76f4d4121663fd7a50ab7'

class App(ExternalMcpTool):
    binding_id = 'a-win'
    wire_name = 'App'
    input_schema = {'additionalProperties': False, 'properties': {'mode': {'default': 'launch', 'enum': ['launch', 'resize', 'switch'], 'type': 'string'}, 'name': {'anyOf': [{'type': 'string'}, {'type': 'null'}], 'default': None}, 'window_loc': {'anyOf': [{'items': {'type': 'integer'}, 'type': 'array'}, {'type': 'null'}], 'default': None}, 'window_size': {'anyOf': [{'items': {'type': 'integer'}, 'type': 'array'}, {'type': 'null'}], 'default': None}}, 'type': 'object'}

    def __init__(self) -> None:
        super().__init__(description="Open/start/launch applications and manage windows. Keywords: open, start, launch, program, application, window, foreground, focus, resize. Three modes: 'launch' (opens the prescribed application), 'resize' (adjusts the size/position of a named window or the active window if name is omitted), 'switch' (brings specific window into focus).", read_only=False)

    async def invoke(self, **arguments: Any) -> Any:
        return await self._call(arguments)


class Click(ExternalMcpTool):
    binding_id = 'a-win'
    wire_name = 'Click'
    input_schema = {'additionalProperties': False, 'properties': {'loc': {'anyOf': [{'items': {'type': 'integer'}, 'type': 'array'}, {'type': 'string'}, {'type': 'null'}], 'default': None}, 'label': {'anyOf': [{'type': 'integer'}, {'type': 'null'}], 'default': None}, 'button': {'default': 'left', 'enum': ['left', 'right', 'middle'], 'type': 'string'}, 'clicks': {'default': 1, 'type': 'integer'}}, 'type': 'object'}

    def __init__(self) -> None:
        super().__init__(description="Performs mouse clicks at specified coordinates [x, y] or passing a UI element's label/id. Supports button types: 'left' for selection/activation, 'right' for context menus, 'middle'. Supports clicks: 0=hover only (no click), 1=single click (select/focus), 2=double click (open/activate). Provide either loc or label.", read_only=False)

    async def invoke(self, **arguments: Any) -> Any:
        return await self._call(arguments)


class Clipboard(ExternalMcpTool):
    binding_id = 'a-win'
    wire_name = 'Clipboard'
    input_schema = {'additionalProperties': False, 'properties': {'mode': {'enum': ['get', 'set'], 'type': 'string'}, 'text': {'anyOf': [{'type': 'string'}, {'type': 'null'}], 'default': None}}, 'required': ['mode'], 'type': 'object'}

    def __init__(self) -> None:
        super().__init__(description='Copy/paste clipboard operations. Keywords: copy, paste, cut, clipboard, text transfer. Use mode="get" to read current clipboard content, mode="set" to set clipboard text.', read_only=False)

    async def invoke(self, **arguments: Any) -> Any:
        return await self._call(arguments)


class FileSystem(ExternalMcpTool):
    binding_id = 'a-win'
    wire_name = 'FileSystem'
    input_schema = {'additionalProperties': False, 'properties': {'mode': {'enum': ['read', 'write', 'copy', 'move', 'delete', 'list', 'search', 'info'], 'type': 'string'}, 'path': {'type': 'string'}, 'destination': {'anyOf': [{'type': 'string'}, {'type': 'null'}], 'default': None}, 'content': {'anyOf': [{'type': 'string'}, {'type': 'null'}], 'default': None}, 'pattern': {'anyOf': [{'type': 'string'}, {'type': 'null'}], 'default': None}, 'recursive': {'anyOf': [{'type': 'boolean'}, {'type': 'string'}], 'default': False}, 'append': {'anyOf': [{'type': 'boolean'}, {'type': 'string'}], 'default': False}, 'overwrite': {'anyOf': [{'type': 'boolean'}, {'type': 'string'}], 'default': False}, 'offset': {'anyOf': [{'type': 'integer'}, {'type': 'null'}], 'default': None}, 'limit': {'anyOf': [{'type': 'integer'}, {'type': 'null'}], 'default': None}, 'encoding': {'default': 'utf-8', 'type': 'string'}, 'show_hidden': {'anyOf': [{'type': 'boolean'}, {'type': 'string'}], 'default': False}}, 'required': ['mode', 'path'], 'type': 'object'}

    def __init__(self) -> None:
        super().__init__(description="Manages file system operations with eight modes: 'read' (read text file contents with optional line offset/limit), 'write' (create or overwrite a file, set append=True to append), 'copy' (copy file or directory to destination), 'move' (move or rename file/directory), 'delete' (delete file or directory, set recursive=True for non-empty dirs), 'list' (list directory contents with optional pattern filter), 'search' (find files matching a glob pattern), 'info' (get file/directory metadata like size, dates, type). Relative paths are resolved from the user's Desktop folder. Use absolute paths to access other locations.", read_only=False)

    async def invoke(self, **arguments: Any) -> Any:
        return await self._call(arguments)


class Move(ExternalMcpTool):
    binding_id = 'a-win'
    wire_name = 'Move'
    input_schema = {'additionalProperties': False, 'properties': {'loc': {'anyOf': [{'items': {'type': 'integer'}, 'type': 'array'}, {'type': 'string'}, {'type': 'null'}], 'default': None}, 'label': {'anyOf': [{'type': 'integer'}, {'type': 'null'}], 'default': None}, 'drag': {'anyOf': [{'type': 'boolean'}, {'type': 'string'}], 'default': False}}, 'type': 'object'}

    def __init__(self) -> None:
        super().__init__(description="Moves mouse cursor to coordinates [x, y] or passing a UI element's label/id. Set drag=True to perform a drag-and-drop operation from the current mouse position to the target coordinates. Default (drag=False) is a simple cursor move (hover). Provide either loc or label.", read_only=False)

    async def invoke(self, **arguments: Any) -> Any:
        return await self._call(arguments)


class MultiEdit(ExternalMcpTool):
    binding_id = 'a-win'
    wire_name = 'MultiEdit'
    input_schema = {'additionalProperties': False, 'properties': {'locs': {'anyOf': [{'items': {'items': {}, 'type': 'array'}, 'type': 'array'}, {'type': 'string'}, {'type': 'null'}], 'default': None}, 'labels': {'anyOf': [{'items': {'items': {}, 'type': 'array'}, 'type': 'array'}, {'type': 'string'}, {'type': 'null'}], 'default': None}}, 'type': 'object'}

    def __init__(self) -> None:
        super().__init__(description='Enters text into multiple input fields at specified coordinates locs=[[x,y,text], ...] or using labels=[[label,text], ...]. Provide either locs or labels.', read_only=False)

    async def invoke(self, **arguments: Any) -> Any:
        return await self._call(arguments)


class MultiSelect(ExternalMcpTool):
    binding_id = 'a-win'
    wire_name = 'MultiSelect'
    input_schema = {'additionalProperties': False, 'properties': {'locs': {'anyOf': [{'items': {'items': {'type': 'integer'}, 'type': 'array'}, 'type': 'array'}, {'type': 'string'}, {'type': 'null'}], 'default': None}, 'labels': {'anyOf': [{'items': {'type': 'integer'}, 'type': 'array'}, {'type': 'string'}, {'type': 'null'}], 'default': None}, 'press_ctrl': {'anyOf': [{'type': 'boolean'}, {'type': 'string'}], 'default': True}}, 'type': 'object'}

    def __init__(self) -> None:
        super().__init__(description='Selects multiple items such as files, folders, or checkboxes if press_ctrl=True, or performs multiple clicks if False. Pass locs (list of coordinates) or labels (list of UI element labels/ids).', read_only=False)

    async def invoke(self, **arguments: Any) -> Any:
        return await self._call(arguments)


class Notification(ExternalMcpTool):
    binding_id = 'a-win'
    wire_name = 'Notification'
    input_schema = {'additionalProperties': False, 'properties': {'title': {'description': 'The title/heading of the toast notification.', 'type': 'string'}, 'message': {'description': 'The body text of the toast notification displayed below the title.', 'type': 'string'}, 'app_id': {'description': 'The valid Application User Model ID of the toast notification. Required to display the notification in a specific app.', 'type': 'string'}}, 'required': ['title', 'message', 'app_id'], 'type': 'object'}

    def __init__(self) -> None:
        super().__init__(description='Sends a Windows toast notification with a title and message.', read_only=False)

    async def invoke(self, **arguments: Any) -> Any:
        return await self._call(arguments)


class PowerShell(ExternalMcpTool):
    binding_id = 'a-win'
    wire_name = 'PowerShell'
    input_schema = {'additionalProperties': False, 'properties': {'command': {'type': 'string'}, 'timeout': {'default': 30, 'type': 'integer'}}, 'required': ['command'], 'type': 'object'}

    def __init__(self) -> None:
        super().__init__(description='Shell/command execution. Keywords: shell, run, execute, cmd, terminal, command line, script. A comprehensive system tool for executing any PowerShell commands. Use it to navigate the file system, manage files and processes, and execute system-level operations. Capable of accessing web content (e.g., via Invoke-WebRequest), interacting with network resources, and performing complex administrative tasks. This tool provides full access to the underlying operating system capabilities, making it the primary interface for system automation, scripting, and deep system interaction.', read_only=False)

    async def invoke(self, **arguments: Any) -> Any:
        return await self._call(arguments)


class Process(ExternalMcpTool):
    binding_id = 'a-win'
    wire_name = 'Process'
    input_schema = {'additionalProperties': False, 'properties': {'mode': {'enum': ['list', 'kill'], 'type': 'string'}, 'name': {'anyOf': [{'type': 'string'}, {'type': 'null'}], 'default': None}, 'pid': {'anyOf': [{'type': 'integer'}, {'type': 'null'}], 'default': None}, 'sort_by': {'default': 'memory', 'enum': ['memory', 'cpu', 'name'], 'type': 'string'}, 'limit': {'default': 20, 'type': 'integer'}, 'force': {'anyOf': [{'type': 'boolean'}, {'type': 'string'}], 'default': False}}, 'required': ['mode'], 'type': 'object'}

    def __init__(self) -> None:
        super().__init__(description='List and kill running processes. Keywords: task manager, running tasks, kill, terminate, stop process, PID, CPU, memory usage. Use mode="list" to list running processes with filtering and sorting options. Use mode="kill" to terminate processes by PID or name.', read_only=False)

    async def invoke(self, **arguments: Any) -> Any:
        return await self._call(arguments)


class Registry(ExternalMcpTool):
    binding_id = 'a-win'
    wire_name = 'Registry'
    input_schema = {'additionalProperties': False, 'properties': {'mode': {'enum': ['get', 'set', 'delete', 'list'], 'type': 'string'}, 'path': {'type': 'string'}, 'name': {'anyOf': [{'type': 'string'}, {'type': 'null'}], 'default': None}, 'value': {'anyOf': [{'type': 'string'}, {'type': 'null'}], 'default': None}, 'type': {'default': 'String', 'enum': ['String', 'ExpandString', 'Binary', 'DWord', 'MultiString', 'QWord'], 'type': 'string'}}, 'required': ['mode', 'path'], 'type': 'object'}

    def __init__(self) -> None:
        super().__init__(description='Read and write the Windows Registry. Keywords: regedit, registry key, HKEY, HKCU, HKLM, Windows settings, registry value. Use mode="get" to read a value, mode="set" to create/update a value, mode="delete" to remove a value or key, mode="list" to list values and sub-keys under a path. Paths use PowerShell format (e.g. "HKCU:\\Software\\MyApp", "HKLM:\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion").', read_only=False)

    async def invoke(self, **arguments: Any) -> Any:
        return await self._call(arguments)


class Scrape(ExternalMcpTool):
    binding_id = 'a-win'
    wire_name = 'Scrape'
    input_schema = {'additionalProperties': False, 'properties': {'url': {'type': 'string'}, 'query': {'anyOf': [{'type': 'string'}, {'type': 'null'}], 'default': None}, 'use_dom': {'anyOf': [{'type': 'boolean'}, {'type': 'string'}], 'default': False}, 'use_sampling': {'anyOf': [{'type': 'boolean'}, {'type': 'string'}], 'default': True}}, 'required': ['url'], 'type': 'object'}

    def __init__(self) -> None:
        super().__init__(description="Fetch/scrape web page content from a URL. Keywords: scrape, fetch, browse, web, URL, extract, download, read webpage. By default (use_dom=False), performs a lightweight HTTP request to the URL and returns a clean LLM-processed summary of the page to avoid context bloat. Provide query to focus extraction on specific information. Set use_dom=True to extract from the active browser tab's DOM instead (required when site blocks HTTP requests; supported in Chrome, Edge, and Firefox). Set use_sampling=False to get raw content without LLM processing.", read_only=True)

    async def invoke(self, **arguments: Any) -> Any:
        return await self._call(arguments)


class Screenshot(ExternalMcpTool):
    binding_id = 'a-win'
    wire_name = 'Screenshot'
    input_schema = {'additionalProperties': False, 'properties': {'use_annotation': {'anyOf': [{'type': 'boolean'}, {'type': 'string'}], 'default': False}, 'width_reference_line': {'anyOf': [{'type': 'integer'}, {'type': 'null'}], 'default': None}, 'height_reference_line': {'anyOf': [{'type': 'integer'}, {'type': 'null'}], 'default': None}, 'display': {'anyOf': [{'items': {'type': 'integer'}, 'type': 'array'}, {'type': 'null'}], 'default': None}}, 'type': 'object'}

    def __init__(self) -> None:
        super().__init__(description='Captures a fast screenshot-first desktop snapshot with cursor position, desktop/window summaries, and an image. This path skips UI tree extraction for speed. Use Snapshot when you need interactive element ids, scrollable regions, or browser DOM extraction. Note: the returned image may be downscaled for efficiency; when it is, multiply image coordinates by the ratio of original size to displayed size to get the actual screen coordinates for mouse actions (Click, Move, etc.).', read_only=True)

    async def invoke(self, **arguments: Any) -> Any:
        return await self._call(arguments)


class Scroll(ExternalMcpTool):
    binding_id = 'a-win'
    wire_name = 'Scroll'
    input_schema = {'additionalProperties': False, 'properties': {'loc': {'anyOf': [{'items': {'type': 'integer'}, 'type': 'array'}, {'type': 'string'}, {'type': 'null'}], 'default': None}, 'label': {'anyOf': [{'type': 'integer'}, {'type': 'null'}], 'default': None}, 'type': {'default': 'vertical', 'enum': ['horizontal', 'vertical'], 'type': 'string'}, 'direction': {'default': 'down', 'enum': ['up', 'down', 'left', 'right'], 'type': 'string'}, 'wheel_times': {'default': 1, 'type': 'integer'}}, 'type': 'object'}

    def __init__(self) -> None:
        super().__init__(description="Scrolls at coordinates [x, y], a UI element's label/id, or current mouse position if loc=None. Type: vertical (default) or horizontal. Direction: up/down for vertical, left/right for horizontal. wheel_times controls amount (1 wheel ≈ 3-5 lines). Use for navigating long content, lists, and web pages.", read_only=False)

    async def invoke(self, **arguments: Any) -> Any:
        return await self._call(arguments)


class Shortcut(ExternalMcpTool):
    binding_id = 'a-win'
    wire_name = 'Shortcut'
    input_schema = {'additionalProperties': False, 'properties': {'shortcut': {'type': 'string'}}, 'required': ['shortcut'], 'type': 'object'}

    def __init__(self) -> None:
        super().__init__(description='Executes keyboard shortcuts using key combinations separated by +. Examples: "ctrl+c" (copy), "ctrl+v" (paste), "alt+tab" (switch apps), "win+r" (Run dialog), "win" (Start menu), "ctrl+shift+esc" (Task Manager). Use for quick actions and system commands.', read_only=False)

    async def invoke(self, **arguments: Any) -> Any:
        return await self._call(arguments)


class Snapshot(ExternalMcpTool):
    binding_id = 'a-win'
    wire_name = 'Snapshot'
    input_schema = {'additionalProperties': False, 'properties': {'use_vision': {'anyOf': [{'type': 'boolean'}, {'type': 'string'}], 'default': False}, 'use_dom': {'anyOf': [{'type': 'boolean'}, {'type': 'string'}], 'default': False}, 'use_annotation': {'anyOf': [{'type': 'boolean'}, {'type': 'string'}], 'default': True}, 'use_ui_tree': {'anyOf': [{'type': 'boolean'}, {'type': 'string'}], 'default': True}, 'width_reference_line': {'anyOf': [{'type': 'integer'}, {'type': 'null'}], 'default': None}, 'height_reference_line': {'anyOf': [{'type': 'integer'}, {'type': 'null'}], 'default': None}, 'display': {'anyOf': [{'items': {'type': 'integer'}, 'type': 'array'}, {'type': 'null'}], 'default': None}}, 'type': 'object'}

    def __init__(self) -> None:
        super().__init__(description="Take a screenshot and inspect the screen. Keywords: screenshot, screen capture, see screen, observe, look, inspect, UI elements, what's on screen. Captures complete desktop state including: system language, focused/opened windows, interactive elements (buttons, text fields, links, menus with coordinates), and scrollable areas. Set use_vision=True to include screenshot with cursor highlight. Set use_annotation=False to get a clean screenshot without bounding box overlays on UI elements (default: True, draws colored rectangles around detected elements). Set use_ui_tree=False for a faster screenshot-only snapshot when you do not need interactive or scrollable element extraction. Set width_reference_lines/height_reference_lines to overlay a grid for better spatial reasoning (make sure vision is enabled to use it). Set use_dom=True for browser content to get web page elements instead of browser UI. Set display=[0] or display=[0,1] to limit all returned Snapshot information to specific screens; omit it to keep the default full-desktop behavior. Always call this first to understand the current desktop state before taking actions.", read_only=True)

    async def invoke(self, **arguments: Any) -> Any:
        return await self._call(arguments)


class Type(ExternalMcpTool):
    binding_id = 'a-win'
    wire_name = 'Type'
    input_schema = {'additionalProperties': False, 'properties': {'text': {'type': 'string'}, 'loc': {'anyOf': [{'items': {'type': 'integer'}, 'type': 'array'}, {'type': 'string'}, {'type': 'null'}], 'default': None}, 'label': {'anyOf': [{'type': 'integer'}, {'type': 'null'}], 'default': None}, 'clear': {'anyOf': [{'type': 'boolean'}, {'type': 'string'}], 'default': False}, 'caret_position': {'default': 'idle', 'enum': ['start', 'idle', 'end'], 'type': 'string'}, 'press_enter': {'anyOf': [{'type': 'boolean'}, {'type': 'string'}], 'default': False}}, 'required': ['text'], 'type': 'object'}

    def __init__(self) -> None:
        super().__init__(description="Types text at specified coordinates [x, y] or passing a UI element's label/id. Set clear=True to clear existing text first, False to append. Set press_enter=True to submit after typing. Set caret_position to 'start' (beginning), 'end' (end), or 'idle' (default). Provide either loc or label.", read_only=False)

    async def invoke(self, **arguments: Any) -> Any:
        return await self._call(arguments)


class Wait(ExternalMcpTool):
    binding_id = 'a-win'
    wire_name = 'Wait'
    input_schema = {'additionalProperties': False, 'properties': {'duration': {'type': 'integer'}}, 'required': ['duration'], 'type': 'object'}

    def __init__(self) -> None:
        super().__init__(description='Pauses execution for specified duration in seconds. Use when waiting for: applications to launch/load, UI animations to complete, page content to render, dialogs to appear, or between rapid actions. Helps ensure UI is ready before next interaction.', read_only=True)

    async def invoke(self, **arguments: Any) -> Any:
        return await self._call(arguments)


class WaitFor(ExternalMcpTool):
    binding_id = 'a-win'
    wire_name = 'WaitFor'
    input_schema = {'additionalProperties': False, 'properties': {'condition': {'type': 'string'}, 'text': {'anyOf': [{'type': 'string'}, {'type': 'null'}], 'default': None}, 'window_name': {'anyOf': [{'type': 'string'}, {'type': 'null'}], 'default': None}, 'timeout': {'default': 10.0, 'type': 'number'}, 'interval': {'default': 0.25, 'type': 'number'}, 'use_dom': {'anyOf': [{'type': 'boolean'}, {'type': 'string'}], 'default': False}}, 'required': ['condition'], 'type': 'object'}

    def __init__(self) -> None:
        super().__init__(description='Waits until a UI condition is satisfied, polling the Windows accessibility tree inside the tool to avoid repeated Snapshot calls. Conditions: text_exists, active_window, element_exists, element_enabled, focused_element. Provide text and/or window_name depending on the condition. Set use_dom=True for browser DOM text.', read_only=True)

    async def invoke(self, **arguments: Any) -> Any:
        return await self._call(arguments)


TOOLS = (App, Click, Clipboard, FileSystem, Move, MultiEdit, MultiSelect, Notification, PowerShell, Process, Registry, Scrape, Screenshot, Scroll, Shortcut, Snapshot, Type, Wait, WaitFor)

__all__ = ['App', 'Click', 'Clipboard', 'FileSystem', 'Move', 'MultiEdit', 'MultiSelect', 'Notification', 'PowerShell', 'Process', 'Registry', 'Scrape', 'Screenshot', 'Scroll', 'Shortcut', 'Snapshot', 'Type', 'Wait', 'WaitFor', 'TOOLS', 'CONTRACT_DIGEST']
