from __future__ import annotations

from .. import bodies
from ..hands import CODEX
from ..profile import Profile


class OfficeDocsCodex(Profile):
    hand = CODEX
    division = "ops-support"
    model = "tc-code"
    connectors = ("a-browser", "a-cu", "a-win")

    def __init__(self) -> None:
        super().__init__(
            name="office-docs-codex",
            description="Office 文档产出(Codex 原生 $slides/$doc/$pdf/$spreadsheet system skills,零安装):把素材/大纲/数据变成排版好的 pp…",
            instructions=bodies.profile("office-docs-codex"),
        )


__all__ = ["OfficeDocsCodex"]
