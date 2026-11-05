from __future__ import annotations

from .. import bodies
from ..hands import EXTERNAL_AGENT
from ..profile import Profile


class NotebookEditor(Profile):
    hand = EXTERNAL_AGENT
    division = "knowledge"
    model = "auto"
    plugins = ()

    def __init__(self) -> None:
        super().__init__(
            name="notebook-editor",
            description="外部 Notebook 编辑身份；经普通 OC MCP 管理 Markdown 笔记，不指定运行宿主。",
            instructions=bodies.profile("notebook-editor"),
        )


__all__ = ["NotebookEditor"]
