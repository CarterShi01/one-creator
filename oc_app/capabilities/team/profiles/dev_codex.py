from __future__ import annotations

from .. import bodies
from ..hands import CODEX
from ..profile import Profile
from ..tools.docs import LookUpLibraryDocs, ResolveLibraryId
from ..skills.engineering import SoftwareDevelopment


class DevCodex(Profile):
    hand = CODEX
    division = "engineering"
    model = "tc-code"
    connectors = ("a-browser", "a-cu", "a-win", "context7")

    def __init__(self) -> None:
        super().__init__(
            name="dev-codex",
            description="targeted 实现手(Codex/GPT 系):1-3 文件的小步修复、快速原型/spike、第二模型实现对照;大规模实现/多模块改造走 dev",
            instructions=bodies.profile("dev-codex"),
            skills=[
                SoftwareDevelopment(),
            ],
            tools=[
                LookUpLibraryDocs(),
                ResolveLibraryId(),
            ],
        )


__all__ = ["DevCodex"]
