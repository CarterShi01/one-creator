from __future__ import annotations

from .. import bodies
from ..hands import CODEX
from ..profile import Profile


class WindowsVpsOperation(Profile):
    """Its browser / Windows UI / Computer Use tool containers were removed in 2026-11."""

    hand = CODEX
    division = "operations"
    model = "tc-code"

    def __init__(self) -> None:
        super().__init__(
            name="windows-vps-operation",
            description=(
                "通过持久登录的远端 Windows 工作环境完成网页与原生桌面应用操作；统一组织结构化浏览器、"
                "Windows UI Automation 和视觉 Computer Use 三个执行面，选择最可靠、最可审查的路径完成操作。"
                "不负责机器生命周期、基础设施维护、代码开发或业务内容决策。"
            ),
            instructions=bodies.profile("windows-vps-operation"),
        )


__all__ = ["WindowsVpsOperation"]
