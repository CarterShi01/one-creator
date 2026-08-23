"""Maintaining the declaration itself — the rare path, one level deeper.

`open("team")` answers who is there. This branch answers the far less common
question of how to change who is there, and keeping the two apart is what lets
the first one stay short.

The reads project over the declared classes; there is no separate document to
consult, because the classes are the declaration.
"""
from __future__ import annotations

from contexture import Role, Tool

from . import public_api, squad
from .drafts import CreateDraft, DecideDraft, GetDraft, ListDrafts
from .selectors import matches, parse_selector


def _project_scope(tool: Tool, project: str) -> str:
    """A caller may only touch a project it is scoped to; the founder may touch any."""
    slug = str(project or "").removeprefix("project://")
    caller = tool.channels.caller()
    if not caller.founder and slug not in caller.allowed_projects:
        raise PermissionError("caller is not scoped to this project Team selection")
    return slug


class ListRoster(Tool):
    def __init__(self) -> None:
        super().__init__(name="list-roster", read_only=True,
                         description="一次拿到全部 profile 的解析结果。导航式浏览用 open(\"team\")；这个给要机读整份花名册的消费者。")

    async def invoke(self) -> dict:
        rows = public_api.role_views()
        return {"count": len(rows), "roles": rows}


class GetRole(Tool):
    def __init__(self) -> None:
        super().__init__(name="get-role", read_only=True,
                         description="读一个 profile 的完整解析结果。")

    async def invoke(self, name: str) -> dict:
        return public_api.role_view(name)


class ListResources(Tool):
    def __init__(self) -> None:
        super().__init__(name="list-resources", read_only=True,
                         description="列出整份花名册用到的能力：技能、外部连接器、推荐插件。")

    async def invoke(self, kind: str = "") -> dict:
        rows = [row for row in public_api.resources()
                if not kind or row["kind"] == kind]
        return {"count": len(rows), "resources": rows}


class ScopeRoster(Tool):
    def __init__(self) -> None:
        super().__init__(name="scope-roster", read_only=True,
                         description="按 selector 筛 profile，如 \"division ~ engineering and hand == claude-code\"。")

    async def invoke(self, selector: str) -> dict:
        try:
            ast = parse_selector(selector)
        except ValueError as error:
            raise ValueError(f"selector 语法错误：{error}") from error
        rows = [row for row in public_api.role_views()
                if matches(ast, {"name": row["name"], "hand": row["hand"],
                                 "division": row["division"], "project": row["project"]})]
        return {"count": len(rows), "roles": rows}


class ListHands(Tool):
    def __init__(self) -> None:
        super().__init__(name="list-hands", read_only=True,
                         description="有哪些运行时可以承载一个 profile，各自适合什么。")

    async def invoke(self) -> dict:
        from .hands import HANDS
        return {"hands": [{"name": h.name, "display": h.display,
                           "when_to_use": h.when_to_use,
                           "supports": sorted(h.supports)} for h in HANDS]}


class GetSquad(Tool):
    def __init__(self) -> None:
        super().__init__(name="get-squad", read_only=True,
                         description="读一个项目启用了哪些 profile 与装备。")

    async def invoke(self, project: str) -> dict:
        return squad.get(_project_scope(self, project))


class SetSquad(Tool):
    def __init__(self) -> None:
        super().__init__(name="set-squad",
                         description="幂等修改一个项目的启用集合。这是运行时可变的那一半；profile 本身是代码，改它走 PR。")

    async def invoke(self, project: str, kind: str = "profile",
                     enable: list[str] | None = None,
                     disable: list[str] | None = None) -> dict:
        return squad.set(_project_scope(self, project), kind, enable, disable)


class Ops(Role):
    def __init__(self) -> None:
        super().__init__(
            name="ops",
            description="维护 Team 声明本身：机读花名册、项目启用集合、声明提案的评审。",
            instructions=(
                "改一个 profile 本身是改代码：它是 `profiles/` 下的一个类，走 PR 并重启本服务。"
                "这里只管两件事 —— 运行时可变的项目启用集合，以及需要创始人过目的声明提案。"
            ),
            tools=[
                ListRoster(), GetRole(), ListResources(), ScopeRoster(), ListHands(),
                GetSquad(), SetSquad(),
                CreateDraft(), ListDrafts(), GetDraft(), DecideDraft(),
            ],
        )


__all__ = ["Ops"]
