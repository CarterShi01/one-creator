"""brain-mcp · routing — 路由契约的单一暴露面(#3)。

一致性不变量(docs/design/interaction-alignment.md):路由面 = **原生 `kanban_decompose` 的
`_SYSTEM_PROMPT` + roster description**,三家(Hermes 拆卡 / CC `/team` consult / eval)共用同一份。
本模块**只暴露契约,不自己跑 LLM** —— CC 侧用自己的 Opus 读这份契约做 dry-run 路由(白嫖 flat 订阅、
更聪明),异步侧才用 ① 模型。**绝不重实现 router**(原 `team_tools.consult` 关键词版降级为离线兜底)。

不变量焊点:`_native()` 直接 `import` 原生 `_SYSTEM_PROMPT`(NOT 抄)。CI(#5)校验它就是原生那份。
"""
import os
import sys

# vendor(容器内才有)优先上 path,便于 import hermes_cli.kanban_decompose。
_VENDOR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "vendor", "hermes-agent"))


def _native():
    """import 真·原生 decompose prompt(ADR0016 #3:_SYSTEM_PROMPT/_USER_TEMPLATE/_format_roster/
    _normalize_assignee_choice)。hermes 不在 path(裸 host)返回 None。"""
    try:
        if os.path.isdir(_VENDOR) and _VENDOR not in sys.path:
            sys.path.insert(0, _VENDOR)
        from hermes_cli.kanban_decompose import (  # noqa: E501
            _SYSTEM_PROMPT, _USER_TEMPLATE, _format_roster, _normalize_assignee_choice)
        return {"sys": _SYSTEM_PROMPT, "tmpl": _USER_TEMPLATE,
                "fmt": _format_roster, "norm": _normalize_assignee_choice}
    except Exception:  # noqa: BLE001 — 裸 host 无 hermes → 调用方走兜底
        return None


def native_system_prompt():
    """单出原生 system prompt 字符串(CI/#5 用来比对'我引的 == 原生那份')。None=不可 import。"""
    fns = _native()
    return fns["sys"] if fns else None


def routing_surface(project_roster):
    """返回路由契约(原样,不跑 LLM):
      {available, system_prompt, user_template, roster_text, roster, note}
    project_roster = [{name, description}, …](项目作用域,调用方传入;#8 负责过滤)。
    CC `/team` 拿这份 → 用 Opus 套 system_prompt 对任务做 dry-run 路由(和 Hermes 落卡**同源**)。"""
    roster = [{"name": r.get("name"),
               "description": (r.get("description") or "").strip()
               or f"(no description; profile named {r.get('name')!r})",
               "has_description": bool((r.get("description") or "").strip())}
              for r in (project_roster or []) if r.get("name")]
    fns = _native()
    if not fns:
        return {"available": False, "system_prompt": None, "user_template": None,
                "roster_text": None, "roster": roster,
                "note": "原生 prompt 不可 import(hermes 不在 path);CC 可直接读 roster 描述判,降级但仍同一份 roster"}
    return {"available": True,
            "system_prompt": fns["sys"], "user_template": fns["tmpl"],
            "roster_text": fns["fmt"](roster), "roster": roster,
            "note": "= 原生 kanban_decompose 喂 ① 模型的同一份 prompt+roster;"
                    "CC 用 Opus 套它 dry-run 路由 → 三处同源,只 LLM 不同(ADR0016)"}
