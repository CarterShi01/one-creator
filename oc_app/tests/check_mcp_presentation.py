"""Verify OC's product language pack without opening business dependencies."""

from __future__ import annotations

import asyncio

from contexture import Contexture, Role
from contexture.server import compile_application

from oc_app.bootstrap.presentation import RUNTIME_PRESENTATION

ROOT_REFS = (
    "project",
    "project-intent",
    "project-adoption",
    "work",
    "hands",
    "infrastructure",
    "team",
    "information",
    "message",
    "notebook",
    "account",
    "resident",
    "schedule",
    "audit",
    "oc",
)
ROOT_TITLES_ZH = (
    "项目",
    "项目意图",
    "项目接入",
    "工作",
    "执行端",
    "基础设施",
    "团队",
    "信息",
    "消息",
    "笔记",
    "账户",
    "常驻能力",
    "计划任务",
    "审计",
    "OC 命令",
)
ROOT_TITLES_EN = (
    "Projects",
    "Project intent",
    "Project adoption",
    "Work",
    "Hands",
    "Infrastructure",
    "Team",
    "Information",
    "Messages",
    "Notebook",
    "Accounts",
    "Resident capabilities",
    "Schedules",
    "Audit",
    "OC commands",
)


def _root(ref: str) -> type[Role]:
    class PresentationProbe(Role):
        def __init__(self) -> None:
            super().__init__(
                name=ref,
                description=f"Unlocalized routing copy for {ref}.",
                instructions="This semantic instruction must not be localized.",
            )

    return PresentationProbe


async def check() -> None:
    assert RUNTIME_PRESENTATION.default_locale == "zh-CN"
    assert tuple(RUNTIME_PRESENTATION.locales) == ("zh-CN", "en")
    for presentation in RUNTIME_PRESENTATION.locales.values():
        assert tuple(presentation.nodes) == ROOT_REFS

    compiled = compile_application(
        Contexture(
            name="oc-presentation-probe",
            roots=tuple(_root(ref) for ref in ROOT_REFS),
            presentation=RUNTIME_PRESENTATION,
        )
    )
    chinese = compiled.server()
    english = compiled.server(locale="en-US")
    fallback = compiled.server(locale="fr-FR")
    chinese_cards = (await chinese.surface.api.discover())["roles"]
    english_cards = (await english.surface.api.discover())["roles"]

    assert (chinese.locale, english.locale, fallback.locale) == (
        "zh-CN",
        "en",
        "zh-CN",
    )
    assert tuple(card["ref"] for card in chinese_cards) == ROOT_REFS
    assert tuple(card["ref"] for card in english_cards) == ROOT_REFS
    assert tuple(card["name"] for card in chinese_cards) == ROOT_REFS
    assert tuple(card["name"] for card in english_cards) == ROOT_REFS
    assert tuple(card["title"] for card in chinese_cards) == ROOT_TITLES_ZH
    assert tuple(card["title"] for card in english_cards) == ROOT_TITLES_EN
    assert all(
        zh["description"] != en["description"]
        for zh, en in zip(chinese_cards, english_cards, strict=True)
    )

    chinese_wire = chinese.build()
    english_wire = english.build()
    assert chinese_wire._lowlevel_server.title == "One Creator"
    assert english_wire._lowlevel_server.title == "One Creator"
    assert tuple(tool.title for tool in await chinese_wire.list_tools()) == (
        "浏览 One Creator 能力",
        "比较 One Creator 能力",
        "打开 One Creator 能力",
        "读取 One Creator 数据",
        "执行 One Creator 变更",
    )
    assert tuple(tool.title for tool in await english_wire.list_tools()) == (
        "Browse One Creator capabilities",
        "Compare One Creator capabilities",
        "Open a One Creator capability",
        "Read One Creator data",
        "Make a One Creator change",
    )
    assert all("instructions" not in card for card in english_cards)


def main() -> int:
    asyncio.run(check())
    print("OC MCP presentation: zh-CN/en module copy and locale fallback pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
