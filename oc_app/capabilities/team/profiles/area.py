from __future__ import annotations

from .. import bodies
from ..hands import EXTERNAL_AGENT
from ..profile import Profile
from ..skills.project_types import ManageAreaProject


class Area(Profile):
    hand = EXTERNAL_AGENT
    division = "project"
    model = "brain-model"

    def __init__(self) -> None:
        super().__init__(
            name="area",
            description="Area Project 的强制 Type Role：定义长期责任域的边界、标准、Resource 和审查方法。",
            instructions=bodies.profile("area"),
            skills=[ManageAreaProject()],
        )


__all__ = ["Area"]
