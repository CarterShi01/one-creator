"""Driving a real browser, narrowed to what frontend was already granted.

The twelve operations here are exactly the allow-list the retired roster carried
for this connector. They are a coherent set: navigate, look, act, wait — enough
to walk a page like a user and nothing else. Screenshot and snapshot are the two
ways of looking, and `read_only` separates them from everything that changes the
page.
"""
from __future__ import annotations

from contexture import Tool

from oc_app.capabilities.access import agent_gateway

_ROUTE = "playwright"


class _Browser(Tool):
    binding_id = _ROUTE
    _wire: str

    async def _call(self, arguments: dict) -> dict:
        return await agent_gateway(self).call(
            _ROUTE, type(self)._wire, arguments, read_only=self.read_only,
        )


class TakePageSnapshot(_Browser):
    _wire = "browser_snapshot"

    def __init__(self) -> None:
        super().__init__(name="take-page-snapshot", read_only=True,
                         description="取当前页的可访问性快照。**先做这个再动手** —— 后续操作要用它给出的元素 ref。")

    async def invoke(self) -> dict:
        return await self._call({})


class TakeScreenshot(_Browser):
    _wire = "browser_take_screenshot"

    def __init__(self) -> None:
        super().__init__(name="take-screenshot", read_only=True,
                         description="截当前页。给人看用；判断页面结构用快照，不用截图。")

    async def invoke(self, full_page: bool = False) -> dict:
        return await self._call({"fullPage": full_page})


class Navigate(_Browser):
    _wire = "browser_navigate"

    def __init__(self) -> None:
        super().__init__(name="navigate", read_only=False, description="打开一个 URL。")

    async def invoke(self, url: str) -> dict:
        return await self._call({"url": url})


class NavigateBack(_Browser):
    _wire = "browser_navigate_back"

    def __init__(self) -> None:
        super().__init__(name="navigate-back", read_only=False, description="后退一步。")

    async def invoke(self) -> dict:
        return await self._call({})


class Click(_Browser):
    _wire = "browser_click"

    def __init__(self) -> None:
        super().__init__(name="click", read_only=False,
                         description="点一个元素。element 是给人读的描述，ref 来自页面快照。")

    async def invoke(self, element: str, ref: str) -> dict:
        return await self._call({"element": element, "ref": ref})


class Hover(_Browser):
    _wire = "browser_hover"

    def __init__(self) -> None:
        super().__init__(name="hover", read_only=False,
                         description="悬停在一个元素上，用来触发只在 hover 时出现的东西。")

    async def invoke(self, element: str, ref: str) -> dict:
        return await self._call({"element": element, "ref": ref})


class TypeText(_Browser):
    _wire = "browser_type"

    def __init__(self) -> None:
        super().__init__(name="type-text", read_only=False,
                         description="往一个输入框里打字。")

    async def invoke(self, element: str, ref: str, text: str, submit: bool = False) -> dict:
        """submit: 打完是否按回车。"""
        return await self._call({"element": element, "ref": ref,
                                 "text": text, "submit": submit})


class FillForm(_Browser):
    _wire = "browser_fill_form"

    def __init__(self) -> None:
        super().__init__(name="fill-form", read_only=False,
                         description="一次填多个字段。比逐个 type 少几轮往返。")

    async def invoke(self, fields: list) -> dict:
        """fields: [{name, ref, value}, …]。"""
        return await self._call({"fields": fields})


class SelectOption(_Browser):
    _wire = "browser_select_option"

    def __init__(self) -> None:
        super().__init__(name="select-option", read_only=False,
                         description="在一个下拉里选值。")

    async def invoke(self, element: str, ref: str, values: list) -> dict:
        return await self._call({"element": element, "ref": ref, "values": values})


class PressKey(_Browser):
    _wire = "browser_press_key"

    def __init__(self) -> None:
        super().__init__(name="press-key", read_only=False,
                         description="按一个键，如 Escape / Enter / Tab。")

    async def invoke(self, key: str) -> dict:
        return await self._call({"key": key})


class ResizeViewport(_Browser):
    _wire = "browser_resize"

    def __init__(self) -> None:
        super().__init__(name="resize-viewport", read_only=False,
                         description="改视口尺寸。验响应式断点用。")

    async def invoke(self, width: int, height: int) -> dict:
        return await self._call({"width": width, "height": height})


class WaitFor(_Browser):
    _wire = "browser_wait_for"

    def __init__(self) -> None:
        super().__init__(name="wait-for", read_only=False,
                         description="等某段文字出现或消失。**别用固定时长的睡眠代替它** —— 那是不稳定测试的主要来源。")

    async def invoke(self, text: str = "", text_gone: str = "", seconds: float = 0) -> dict:
        return await self._call({"text": text, "textGone": text_gone, "time": seconds})


__all__ = [
    "Click", "FillForm", "Hover", "Navigate", "NavigateBack", "PressKey",
    "ResizeViewport", "SelectOption", "TakePageSnapshot", "TakeScreenshot",
    "TypeText", "WaitFor",
]
