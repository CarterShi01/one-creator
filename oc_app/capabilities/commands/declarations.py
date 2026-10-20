"""The OC MCP command surface: one Skill per command, one Prompt that opens it.

A person who already knows what they want asks for a command by name — that
is Contexture's Prompt primitive, so each command is a Skill (the procedure)
reached by a Prompt (the named door).  An Agent may open the same Skill when a
request matches it; ``AGENT_ENTRY_NOTICE`` makes it tell the person first, so
the person is never surprised by which procedure is running.
The commands moved here from the retired ``distribution/entrypoints`` so the
declaration lives with the application, not with the installer.
"""
from __future__ import annotations

from collections import OrderedDict

from contexture import Prompt, Skill

from .bodies import command as _body


#: name -> (human description, argument hint).  Order is the menu order.
COMMANDS: "OrderedDict[str, tuple[str, str]]" = OrderedDict([
    ("do", ("判断一句意图应在当前会话直接完成，还是进入 Project Task 看板并形成依赖图",
            "<一句话>")),
    ("next", ("列出当前真正需要人处理的 blocked/manual Task、HITL 和 team draft",
              "(通常直接回车即可)")),
    ("ask", ("落地之前先推敲:这个要求合不合理、时机对不对、视角对不对、天花板在哪;产物是一份丰富到位的 agent prompt。议事面 /ask discuss 召集多角色辩一轮",
             "<一个想法 / 一个问题 / 一句要求>")),
    ("result", ("按 Task、Prefect attempt 和 Omnigent Session 引用解释执行结果",
                "<task-id>")),
    ("learn", ("把这次 session 值得复利的东西分流到项目记忆、项目资料、共享 resource 或 team 资源 draft",
               "(可选:一句话提示这次想沉淀什么;或 workflow [提示])")),
    ("adopt", ("把当前目录的历史 Agent Session 与 OC 全局事实对账，先展示对象级预演，经确认后接管并从 checkpoint 增量继续",
               "[可选:回填范围或对象取舍]")),
    ("oc", ("在 Agent 内检查、升级、修复或离开本机 OC Client",
            "[status | upgrade | repair | leave]")),
    ("work", ("管理 Project 看板上的 Task、依赖 DAG、执行方式和运行引用",
              "[list | new <目标> | graph [task-id] | ready | <task-id>]")),
    ("project", ("OC 项目域入口:看项目身份/归属/成员/路由面，起草、更新或绑定 Project",
                 "[list | <project> | new <描述> | upsert | check | bind | sync]")),
    ("ocgoal", ("OC 目标域入口:查看 area/goal/focus,审查 Project 与目标链,起草或更新 Goal/Area 声明",
                "[areas | goals | focus | goal <slug> | new <目标> | review | check]")),
    ("team", ("团队统一前门(队伍的事):看团队 · 咨询(默认)· 议事 · enable/disable 配本地队 —— 一条对话共享上下文",
              "[<问题> | discuss <议题> | enable/disable <资源…>]")),
])

COMMAND_USES: dict[str, tuple[str, ...]] = {
    "do": (
        "work/planning/plan-work",
        "work/planning/context",
        "work/planning/validate-plan",
        "work/planning/commit-plan",
        "work/task-graph",
    ),
}


#: Prepended to every procedure.  It is the reminder owed to the person when
#: an Agent, not the person, entered the command.
AGENT_ENTRY_NOTICE = (
    "> **进入方式**：如果这条程序是你(Agent)根据用户请求自行打开的,而不是用户输入 `/{name}`"
    " 进来的,开始执行前先用一句话告诉用户:「我将按 OC 的 `/{name}` 命令流程办理这件事」,"
    "并说明下一步要做什么。程序中的每个确认点都必须照常停下来等用户确认,不能因为是自行进入而省略。\n\n"
)


def skills() -> list[Skill]:
    """One Skill per command, holding its procedure as instructions."""
    return [Skill(name=name, description=desc,
                  instructions=AGENT_ENTRY_NOTICE.format(name=name) + _body(name),
                  uses=COMMAND_USES.get(name, ()))
            for name, (desc, _hint) in COMMANDS.items()]


def _prompt_type(name: str, description: str) -> type[Prompt]:
    class _CommandPrompt(Prompt):
        def __init__(self) -> None:
            super().__init__(
                opens=f"oc/{name}",
                description=description,
                name=name,
                model_may_open=True,
            )
    _CommandPrompt.__name__ = f"{name.capitalize()}Prompt"
    return _CommandPrompt


#: The user-facing prompt door for every command, in menu order.
PROMPTS: tuple[type[Prompt], ...] = tuple(
    _prompt_type(name, desc) for name, (desc, _hint) in COMMANDS.items()
)


__all__ = ["AGENT_ENTRY_NOTICE", "COMMANDS", "PROMPTS", "skills"]
