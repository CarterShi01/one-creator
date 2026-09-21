from __future__ import annotations

from contexture import Role

from oc_app.capabilities.team.external_mcp.generated.a_browser import (
    TOOLS as BROWSER_TOOLS,
)
from oc_app.capabilities.team.external_mcp.generated.a_cu import (
    TOOLS as COMPUTER_USE_TOOLS,
)
from oc_app.capabilities.team.external_mcp.generated.a_win import (
    TOOLS as WINDOWS_UI_TOOLS,
)

from .. import bodies
from ..external_mcp.binding import McpBinding
from ..hands import CODEX
from ..profile import Profile

BROWSER_BINDING = McpBinding(
    binding_id="a-browser", target="a-browser", route="/bindings/a-browser",
    contract="oc_app/capabilities/team/external_mcp/contracts/a-browser.json",
    exposure="native-all", role_ref="team/windows-vps-operation/browser",
)
WINDOWS_UI_BINDING = McpBinding(
    binding_id="a-win", target="a-win", route="/bindings/a-win",
    contract="oc_app/capabilities/team/external_mcp/contracts/a-win.json",
    exposure="native-all", role_ref="team/windows-vps-operation/windows-ui",
)
COMPUTER_USE_BINDING = McpBinding(
    binding_id="a-cu", target="a-cu", route="/bindings/a-cu",
    contract="oc_app/capabilities/team/external_mcp/contracts/a-cu.json",
    exposure="native-all", role_ref="team/windows-vps-operation/computer-use",
)


class Browser(Role):
    def __init__(self) -> None:
        super().__init__(
            name="browser",
            description="通过持久登录的远端 Windows 浏览器执行网页操作。",
            instructions=(
                "Prefer DOM and accessibility evidence. Observe before acting, keep element "
                "references within the same page state, and verify the resulting page state."
            ),
            tools=[factory() for factory in BROWSER_TOOLS],
        )


class WindowsUi(Role):
    def __init__(self) -> None:
        super().__init__(
            name="windows-ui",
            description="通过 Windows UI Automation 与系统 primitive 操作原生应用。",
            instructions=(
                "Take Snapshot before acting and verify state after acting. All contracted a-win "
                "tools, including PowerShell, Registry, Process and FileSystem, are available in "
                "this execution surface; keep actions bounded to the assigned task."
            ),
            tools=[factory() for factory in WINDOWS_UI_TOOLS],
        )


class ComputerUse(Role):
    def __init__(self) -> None:
        super().__init__(
            name="computer-use",
            description="结构化浏览器与 UIA 无法可靠操作时的视觉 Computer Use 兜底。",
            instructions=(
                "Use only when structured browser or Windows UI inspection cannot identify the "
                "target. Inspect again after switching execution surfaces and verify every result."
            ),
            tools=[factory() for factory in COMPUTER_USE_TOOLS],
        )


class WindowsVpsOperation(Profile):
    hand = CODEX
    division = "operations"
    model = "tc-code"
    mcp_bindings = (BROWSER_BINDING, WINDOWS_UI_BINDING, COMPUTER_USE_BINDING)

    def __init__(self) -> None:
        super().__init__(
            name="windows-vps-operation",
            description=(
                "通过持久登录的远端 Windows 工作环境完成网页与原生桌面应用操作；统一组织结构化浏览器、"
                "Windows UI Automation 和视觉 Computer Use 三个执行面，选择最可靠、最可审查的路径完成操作。"
                "不负责机器生命周期、基础设施维护、代码开发或业务内容决策。"
            ),
            instructions=bodies.profile("windows-vps-operation"),
            children=[Browser(), WindowsUi(), ComputerUse()],
        )


__all__ = ["WindowsVpsOperation"]
