"""The `oc` command root: the routing surface for OC commands.

`open("oc")` answers "what can I ask for by name"; each child Skill is one
command's procedure, and the Prompt of the same name is the door a person uses.
An Agent may also open a command when the person's request matches it, but it
must say so first; that notice is part of every procedure (see
``declarations.AGENT_ENTRY_NOTICE``).
"""
from __future__ import annotations

from contexture import Role

from .declarations import skills


class CommandsRole(Role):
    def __init__(self) -> None:
        super().__init__(
            name="oc",
            description="OC 的命令入口：新建/绑定项目、规划任务、接入本机等完整流程。",
            instructions=(
                "每个子节点是一条命令的完整程序。人可以直接输入同名命令进入;"
                "当用户的请求正好对应某条命令时,你也可以自己打开它,但必须先告诉用户"
                "你要按哪条命令的流程办,并保留程序里每一个确认点。"
            ),
            skills=skills(),
        )


__all__ = ["CommandsRole"]
