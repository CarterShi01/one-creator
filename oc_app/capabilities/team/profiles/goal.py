from __future__ import annotations

from .. import bodies
from ..hands import EXTERNAL_AGENT
from ..profile import Profile
from ..skills.project_types import ManageGoalProject


class Goal(Profile):
    hand = EXTERNAL_AGENT
    division = "project"
    model = "brain-model"

    def __init__(self) -> None:
        super().__init__(
            name="goal",
            description="Goal Project 的强制 Type Role：定义有限结果的创建、修改、Resource 和审查方法。",
            instructions=bodies.profile("goal"),
            skills=[ManageGoalProject()],
        )


__all__ = ["Goal"]
