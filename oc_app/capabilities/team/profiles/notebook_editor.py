from __future__ import annotations

from .. import bodies
from ..hands import HERMES
from ..profile import Profile


class NotebookEditor(Profile):
    hand = HERMES
    division = "knowledge"
    model = "auto"
    plugins = ()

    def __init__(self) -> None:
        super().__init__(
            name="notebook-editor",
            description="Notebook Hermes 的交互式 Vault 管理身份；经 OC MCP 搜索、读取、创建、精确编辑、移动与软删除 Obsidian Markdown 笔记。",
            instructions=bodies.profile("notebook-editor"),
        )


__all__ = ["NotebookEditor"]
