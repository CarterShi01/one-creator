from __future__ import annotations

from .. import bodies
from ..hands import CLAUDE_CODE
from ..profile import Profile
from ..tools.browser import Click, FillForm, Hover, Navigate, NavigateBack, PressKey, ResizeViewport, SelectOption, TakePageSnapshot, TakeScreenshot, TypeText, WaitFor
from ..tools.docs import LookUpLibraryDocs, ResolveLibraryId
from ..skills.engineering import SoftwareDevelopment


class Frontend(Profile):
    hand = CLAUDE_CODE
    division = "engineering"
    model = "tc-code"
    connectors = ("a11y-mcp", "chrome-devtools", "codebase-memory", "context7", "figma-context", "playwright", "serena", "shadcn-ui")
    plugins = ("anthropics-skills/document-skills", "official/frontend-design", "superpowers/superpowers")

    def __init__(self) -> None:
        super().__init__(
            name="frontend",
            description="前端:Web/移动端实现,交互/可视化/分享/可访问性",
            instructions=bodies.profile("frontend"),
            skills=[
                SoftwareDevelopment(),
            ],
            tools=[
                Click(),
                FillForm(),
                Hover(),
                Navigate(),
                NavigateBack(),
                PressKey(),
                ResizeViewport(),
                SelectOption(),
                TakePageSnapshot(),
                TakeScreenshot(),
                TypeText(),
                WaitFor(),
                LookUpLibraryDocs(),
                ResolveLibraryId(),
            ],
        )


__all__ = ["Frontend"]
