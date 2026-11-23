"""Contexture-native Team declaration root."""

from contexture import Role

from .actions import action_skills
from .declarations import ROSTER
from .management import management_skills, management_tools


class Team(Role):
    def __init__(self) -> None:
        super().__init__(name="team",
            description="谁来做：业务身份、它们会什么、够得到什么。",
            instructions=("每个 Profile 子节点本身就是 Contexture Role 声明，不复制为业务实体。"
                          "读团队用 `inspect-team` 与 list-roster、get-role 等 Tool；"
                          "改团队只经人批准的草案，按 `govern-team-change` 办；"
                          "Task 自动领取仍由 Automation Policy 管理。"),
            children=[factory() for factory in ROSTER],
            skills=[*action_skills(), *management_skills()],
            tools=management_tools())


__all__ = ["Team"]
