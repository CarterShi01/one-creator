from __future__ import annotations

from .. import bodies
from ..hands import CLAUDE_CODE
from ..profile import Profile


class NotebookEditor(Profile):
    hand = CLAUDE_CODE
    division = "knowledge"
    model = "tc-code"
    plugins = ("anthropics-skills/document-skills", "claude-obsidian/claude-obsidian")

    def __init__(self) -> None:
        super().__init__(
            name="notebook-editor",
            description="Notebook Authority 编辑助手(全局能力):在 CC 里交互帮你捕获/编辑/搜索/建链/整理配置的 Vault(Obsidian 主力);你驱动,它用 claud…",
            instructions=bodies.profile("notebook-editor"),
        )


__all__ = ["NotebookEditor"]
