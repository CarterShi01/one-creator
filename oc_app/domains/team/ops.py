"""Maintaining the declaration itself — the rare path, one level deeper.

Every tool here is the one that already existed on the flat `TeamRole`; this
module only regroups them under a branch so that `open("team")` answers the
common question (who is there) rather than mixing it with the uncommon one
(how do I change who is there).

The tools keep reading the YAML declaration until Step 5 retires it. That is
deliberate: the translation is checked against a frozen baseline, so the old
reader has to stay answerable while the new tree is built beside it.
"""
from __future__ import annotations

from contexture import Role

from .controllers.commands import UpsertTeamResource, UpsertTeamRole
from .controllers.role import (
    CreateDraft,
    DecideDraft,
    GetDraft,
    GetRole,
    GetSquad,
    ListDrafts,
    ListResources,
    ListRoster,
    ScopeRoster,
    SetSquad,
)


class Ops(Role):
    def __init__(self) -> None:
        super().__init__(
            name="ops",
            description="维护 Team 声明本身：读花名册与资源、项目启用集合、声明提案的评审。",
            instructions=(
                "改一个 Profile 本身是改代码，走 PR；这里只管运行时可变的部分，"
                "以及需要创始人过目的声明提案。"
            ),
            tools=[
                ListRoster(), GetRole(), ListResources(), ScopeRoster(),
                GetSquad(), SetSquad(),
                UpsertTeamRole(), UpsertTeamResource(),
                CreateDraft(), ListDrafts(), GetDraft(), DecideDraft(),
            ],
        )


__all__ = ["Ops"]
