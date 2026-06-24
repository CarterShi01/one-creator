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


# ── E1 守门(ADR 0047/0048):路由面是 profile 粒度,永不暴露资源/MCP(1.5 公民对路由面不可见)──
# 谁想往路由面塞 skills/mcp/工具描述 → 这个 selftest 红。守住"路由面只 name+description"。
_SURFACE_ALLOWED = {"name", "description", "has_description"}


def _selftest():
    # 喂一份带资源/MCP 字段的 roster,断言路由面输出只剩 name+description,不漏资源
    src = [{"name": "dev", "description": "后端", "skills": ["x"], "mcp": ["a-browser"],
            "plugins": ["p"], "toolsets": ["t"], "is_orchestrator": False}]
    out = routing_surface(src)
    ok = True

    def chk(n, c):
        nonlocal ok
        print(("✓" if c else "✗"), n); ok = ok and c
    keys = set().union(*(set(r) for r in out["roster"])) if out["roster"] else set()
    chk("路由面每条只 {name,description,has_description}", keys <= _SURFACE_ALLOWED)
    chk("路由面不漏 skills/mcp/plugins/toolsets(profile 粒度·资源不可见)",
        not (keys & {"skills", "mcp", "plugins", "toolsets", "tools"}))
    chk("描述透传", out["roster"][0]["description"] == "后端")
    chk("空 roster 不崩", routing_surface([])["roster"] == [])
    print("\n" + ("== routing surface 守门 PASS ==" if ok else "== FAIL =="))
    return 0 if ok else 1


if __name__ == "__main__":
    import sys
    sys.exit(_selftest())
