"""The Team domain's root. It composes; it decides nothing.

`open("team")` answers the routing question — who is there and what is each of
them for — and nothing below arrives until one of them is opened. The
declaration surface, which changes on a different schedule and is used by far
fewer callers, sits one level deeper under `ops`.

There is no `Roster` object here: in Contexture the roster *is* this role's
children.
"""
from __future__ import annotations

from contexture import Role

from .ops import Ops
from .profiles import ROSTER


class Team(Role):
    def __init__(self) -> None:
        super().__init__(
            name="team",
            description=(
                "谁来做：业务身份、它们会什么、够得到什么。"
                "打开一个身份看它的完整职责；维护声明本身在 ops 下。"
            ),
            instructions=(
                "每个子节点是一个 Profile：打开它拿到 remit、它会的程序，"
                "以及它能够到的外部能力。\n\n"
                "Profile 本身是代码，改它走 PR 并重启本服务；"
                "运行时可变的只有某个项目启用了谁，那在 `team/ops` 下。"
            ),
            children=[*(factory() for factory in ROSTER), Ops()],
        )


__all__ = ["Team"]
