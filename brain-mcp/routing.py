"""brain-mcp · routing — 路由契约的单一暴露面(#3)。

ADR 0033 步①:**删除对 `hermes_cli.kanban_decompose` 私有符号(`_SYSTEM_PROMPT`/`_USER_TEMPLATE`/
`_format_roster`/`_normalize_assignee_choice`)的复刻耦合** —— 那是系统里最脆的一处(下划线私有、
无契约、Hermes 升级即可能无预警断)。路由面 = **roster 描述本身**(ADR 0016:owns 退役,描述即路由面)。

CC `/team` 拿 roster 描述、用自己的 Opus 读描述对任务自路由(源②);源① 落卡归原生公开
`decompose_task` 拥有。**三处同源 = 同一份 roster 描述**(不再是逐字相同的私有 prompt)。
本模块只暴露契约,不跑 LLM。
"""


def routing_surface(project_roster):
    """返回路由契约(原样,不跑 LLM):``{available, roster, note}``。
    project_roster = [{name, description}, …](项目作用域,调用方传入;#8 负责过滤)。
    CC `/team` 拿这份 roster → 用 Opus 读描述对任务做 dry-run 路由 —— 和原生落卡**同源**
    (同一份角色描述;改描述 → 路由随之变)。**裸客户端可直接调,不需 roots。**"""
    roster = [{"name": r.get("name"),
               "description": (r.get("description") or "").strip()
               or f"(no description; profile named {r.get('name')!r})",
               "has_description": bool((r.get("description") or "").strip())}
              for r in (project_roster or []) if r.get("name")]
    return {"available": True,
            "roster": roster,
            "note": "路由面 = roster 描述(ADR 0016 owns 退役 / 0033 去私有 prompt 耦合):"
                    "CC 读描述用 Opus 自路由(源②);源① 落卡归原生公开 decompose_task。三处同源 = 同一份描述。"}
