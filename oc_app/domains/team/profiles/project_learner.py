from __future__ import annotations

from .. import bodies
from ..hands import HERMES
from ..profile import Profile


class ProjectLearner(Profile):
    hand = HERMES
    division = "meta"
    model = "brain-model"

    def __init__(self) -> None:
        super().__init__(
            name="project-learner",
            description="组合层主理(项目频道的治理者,对称 team-builder):定期+按需梳理全部项目,算『目标↔项目↔消息』三层失配 —— 注意力错配(实际份额 vs budget)/ 异常淤…",
            instructions=bodies.profile("project-learner"),
        )


__all__ = ["ProjectLearner"]
