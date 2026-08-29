"""The OC MCP command surface: one Skill per command, one Prompt that opens it.

A command is a **user-controlled** entrance — a person who already knows what
they want asks for it by name. That is exactly Contexture's Prompt primitive, so
each command is a Skill (the procedure) reached by a Prompt (the named door).
The commands moved here from the retired ``distribution/entrypoints`` so the
declaration lives with the application, not with the installer.
"""
from __future__ import annotations

from collections import OrderedDict

from contexture import Prompt, Skill

from .bodies import command as _body


#: name -> (human description, argument hint).  Order is the menu order.
COMMANDS: "OrderedDict[str, tuple[str, str]]" = OrderedDict([
    ("do", ("把一句意图放大成结构:系统判断要不要上板/建活/拆图/配队,一次摊开、一次点头落地,当前 session 立即推进",
            "<一句话>")),
    ("next", ("把当前需要人的事压缩成可决项:先对账,再给出人工卡/HITL/team draft/验收",
              "(通常直接回车即可)")),
    ("ask", ("落地之前先推敲:这个要求合不合理、时机对不对、视角对不对、天花板在哪;产物是一份丰富到位的 agent prompt。议事面 /ask discuss 召集多角色辩一轮",
             "<一个想法 / 一个问题 / 一句要求>")),
    ("result", ("用你自己的话讲清一张卡到底发生了什么:按你当初写下的关注点逐条给判定,其余是黑盒",
                "<card ref / workitem ref / 卡号>")),
    ("learn", ("把这次 session 值得复利的东西分流到项目记忆、项目资料、共享 resource 或 team 资源 draft",
               "(可选:一句话提示这次想沉淀什么;或 workflow [提示])")),
    ("adopt", ("把当前目录的历史 Agent Session 与 OC 全局事实对账，先展示对象级预演，经确认后接管并从 checkpoint 增量继续",
               "[可选:回填范围或对象取舍]")),
    ("oc", ("在 Agent 内检查、升级、修复或离开本机 OC Client",
            "[status | upgrade | repair | leave]")),
    ("runner", ("在 Agent 内安装、启停、检查或移除可选 Runner 组件",
                "[status | install | start | stop | once | logs | remove]")),
    ("work", ("OC 工作模式(活的事):/work 领卡执行 · new 起草并建 WorkItem · items 看业务项 · plan 拆卡落板 · <卡号> 干指定卡",
              "[new <目标> | items | plan <目标> | <卡号>]")),
    ("project", ("OC 项目域入口:看项目身份/归属/成员/路由面，起草、更新或绑定 Project",
                 "[list | <project> | new <描述> | upsert | check | bind | sync]")),
    ("ocgoal", ("OC 目标域入口:查看 area/goal/focus,审查 Project 与目标链,起草或更新 Goal/Area 声明",
                "[areas | goals | focus | goal <slug> | new <目标> | review | check]")),
    ("team", ("团队统一前门(队伍的事):看团队 · 咨询(默认)· 议事 · enable/disable 配本地队 —— 一条对话共享上下文",
              "[<问题> | discuss <议题> | enable/disable <资源…>]")),
])


def skills() -> list[Skill]:
    """One Skill per command, holding its procedure as instructions."""
    return [Skill(name=name, description=desc, instructions=_body(name))
            for name, (desc, _hint) in COMMANDS.items()]


def _prompt_type(name: str, description: str) -> type[Prompt]:
    class _CommandPrompt(Prompt):
        def __init__(self) -> None:
            super().__init__(opens=f"oc/{name}", description=description, name=name)
    _CommandPrompt.__name__ = f"{name.capitalize()}Prompt"
    return _CommandPrompt


class BrainPrompt(Prompt):
    def __init__(self) -> None:
        super().__init__(
            opens="architecture/brain",
            description="Orient a peer Agent in OC's live responsibility graph.",
            name="brain",
        )


#: The user-facing prompt door for every command, in menu order.
PROMPTS: tuple[type[Prompt], ...] = tuple(
    _prompt_type(name, desc) for name, (desc, _hint) in COMMANDS.items()
) + (BrainPrompt,)


__all__ = ["COMMANDS", "PROMPTS", "skills"]
