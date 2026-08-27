"""The `oc` command root: the routing surface for user-controlled commands.

`open("oc")` answers "what can I ask for by name"; each child Skill is one
command's procedure, and the Prompt of the same name is the door a person uses.
"""
from __future__ import annotations

from contexture import Role

from .declarations import skills


class CommandsRole(Role):
    def __init__(self) -> None:
        super().__init__(
            name="oc",
            description="OC 的命令入口:用户主动发起的工作流(do/next/ask/result/learn/adopt/oc/runner/work/project/ocgoal/team/brain)。",
            instructions=(
                "每个子节点是一条命令的程序。命令是人主动发起的入口(Prompt),"
                "不是模型自行进入的能力;打开一条命令拿到它的完整程序,再按程序调用相应领域的工具。"
            ),
            skills=skills(),
        )


__all__ = ["CommandsRole"]
