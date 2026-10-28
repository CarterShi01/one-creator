"""Mandatory methods supplied by built-in Project Type Roles."""

from __future__ import annotations

from contexture import Skill

from .. import bodies


_PROJECT_TYPE_USES = (
    "project/list-projects",
    "project/get-project",
    "project/types/resolve",
    "project/create-project",
    "project/update-project",
    "project/pause-project",
    "project/resume-project",
    "project/archive-project",
    "project/resource/list",
    "project/resource/read",
    "project/resource/write",
)


class ManageGoalProject(Skill):
    def __init__(self) -> None:
        super().__init__(
            name="manage-goal-project",
            description=(
                "创建、修改和审查 goal Type Project；把有限结果、期限、成功判据和证据写入普通 Project Resource。"
            ),
            instructions=bodies.skill("manage-goal-project"),
            uses=_PROJECT_TYPE_USES,
        )


class ManageAreaProject(Skill):
    def __init__(self) -> None:
        super().__init__(
            name="manage-area-project",
            description=(
                "创建、修改和审查 area Type Project；用长期标准、边界和子 Project 表达责任域。"
            ),
            instructions=bodies.skill("manage-area-project"),
            uses=_PROJECT_TYPE_USES,
        )


__all__ = ["ManageAreaProject", "ManageGoalProject"]
