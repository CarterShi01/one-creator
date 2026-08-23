from __future__ import annotations

from .. import bodies
from ..hands import HERMES
from ..profile import Profile
from ..skills.knowledge import SynthesiseANotebook


class NotebookSynthesizer(Profile):
    hand = HERMES
    division = "knowledge"
    model = "tc-code"

    def __init__(self) -> None:
        super().__init__(
            name="notebook-synthesizer",
            description="Notebook Authority 知识综合者(全局能力):读近期+跨 Vault 笔记,提炼主题/连接/正在成形的想法+下一步/线头,写周复盘",
            instructions=bodies.profile("notebook-synthesizer"),
            skills=[
                SynthesiseANotebook(),
            ],
        )


__all__ = ["NotebookSynthesizer"]
