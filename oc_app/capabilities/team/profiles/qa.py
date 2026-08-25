from __future__ import annotations

from .. import bodies
from ..hands import CLAUDE_CODE
from ..profile import Profile
from ..tools.browser import Click, FillForm, Hover, Navigate, NavigateBack, PressKey, ResizeViewport, SelectOption, TakePageSnapshot, TakeScreenshot, TypeText, WaitFor
from ..tools.docs import LookUpLibraryDocs, ResolveLibraryId
from ..skills.engineering import SoftwareDevelopment


class Qa(Profile):
    hand = CLAUDE_CODE
    division = "engineering"
    model = "tc-code"
    connectors = ("a11y-mcp", "codebase-memory", "context7", "mcp-k6", "playwright", "serena")
    plugins = ("anthropics-skills/document-skills", "superpowers/superpowers", "wshobson/qa-orchestra")

    def __init__(self) -> None:
        super().__init__(
            name="qa",
            description="测试/质量保障:复现用户缺陷与偶发故障、回归验证,审 PR 的 build/健康/运行正确性→人话总结,如实报失败(测运行行为,不评代码质量)",
            instructions=bodies.profile("qa"),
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


__all__ = ["Qa"]
