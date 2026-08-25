from __future__ import annotations

from .. import bodies
from ..hands import HERMES
from ..profile import Profile


class NotebookGardener(Profile):
    hand = HERMES
    division = "knowledge"
    model = "tc-code"

    def __init__(self) -> None:
        super().__init__(
            name="notebook-gardener",
            description="Notebook Authority 园丁(全局能力):巡检配置的 Vault，找孤儿/断链/重复/缺标签/该连未连并出园丁报告",
            instructions=bodies.profile("notebook-gardener"),
        )


__all__ = ["NotebookGardener"]
