from __future__ import annotations

from .. import bodies
from ..hands import CLAUDE_CODE
from ..profile import Profile


class Data(Profile):
    hand = CLAUDE_CODE
    division = "data"
    model = "tc-code"
    plugins = ("anthropics-skills/document-skills", "wshobson/data-engineering", "wshobson/machine-learning-ops")

    def __init__(self) -> None:
        super().__init__(
            name="data",
            description="数据/ML 工程:表格与数据集整理、格式转换、数据采集/清洗管线、质量评估、模型训练输入与(后续)微调流水线;【不做】普通笔记编辑",
            instructions=bodies.profile("data"),
        )


__all__ = ["Data"]
