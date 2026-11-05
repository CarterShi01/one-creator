from __future__ import annotations

from .. import bodies
from ..hands import EXTERNAL_AGENT
from ..profile import Profile


class ProjectLearner(Profile):
    hand = EXTERNAL_AGENT
    division = "meta"
    model = "brain-model"

    def __init__(self) -> None:
        super().__init__(
            name="project-learner",
            description="Project 组合审查者：按树、tag 与当前 Work 事实提出继续、暂停、拆分或合并建议",
            instructions=bodies.profile("project-learner"),
        )


__all__ = ["ProjectLearner"]
