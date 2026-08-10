"""brain-mcp · routing — 路由契约的单一暴露面(#3)。

ADR 0033 步①:**删除对 `hermes_cli.kanban_decompose` 私有符号(`_SYSTEM_PROMPT`/`_USER_TEMPLATE`/
`_format_roster`/`_normalize_assignee_choice`)的复刻耦合** —— 那是系统里最脆的一处(下划线私有、
无契约、Hermes 升级即可能无预警断)。路由面 = **roster 描述本身**(ADR 0016:owns 退役,描述即路由面)。

CC `/team` 拿 roster 描述、用自己的 Opus 读描述对任务自路由(源②);源① 落卡归原生公开
`decompose_task` 拥有。**三处同源 = 同一份 roster 描述**(不再是逐字相同的私有 prompt)。
本模块只暴露契约,不跑 LLM。
"""


# ── 拆卡契约(S2,2026-08-11)────────────────────────────────────────────────────
#
# 手在拆图前读 `team://surface/{project}` 取 roster(`do.md:42-47`)。此前它只拿到
# **有哪些角色**,拿不到**拆成什么形状、哪些是硬约束** —— 那些只存在于 `_normalize_subtasks`
# 的报错里,手靠**撞墙**学规则。ADR 0089 ④ 把静默丢弃改成显式报错是改进,但仍是事后告知。
#
# 这里把它改成事前告知。**刻意不新开 `plan://` scheme** —— 新 ref scheme 要五处同时登记
# (memory-plane §2 那道闸),而这份内容跟着 roster 走本来就顺路:同一次读、同一个资源。
#
# 纪律:这段会进每一次拆图的上下文,**必须短**。规则的权威实现始终是 `_normalize_subtasks`,
# 这里是它的正面表述,不是第二份真相 —— 改了那边记得同步这边(selftest 守)。
PLAN_CONTRACT = {
    "shape": "subtasks=[{title, body?, assignee?, depends_on?}]  # depends_on 是**本列表内的 0-based 下标**",
    "hard": [
        "assignee 必须是 roster 里的真角色名 —— 不然卡会被 dispatcher 判 nonspawnable **搁死在板上**"
        "(不报错、永不执行);拿不准就**留空**,别猜一个名字。",
        "title 不能为空。",
        "depends_on 只能是本列表内的合法下标,不能越界、不能指向自己。",
        "依赖不能成环 —— 环里的卡永远不会 ready(**不报错,只是永远不动**)。",
    ],
    "checked": "以上四条**落卡前会被逐条校验并一次全报**(带 index 与字段),不会静默丢弃 —— "
               "所以一次往返就能全改完,不用来回试。",
    "granularity": "一张卡 = 一个执行者能独立完成并交接的单元。太大 → 领了做不完、交接失真;"
                   "太小 → DAG 噪声、每张卡的上下文开销吃掉收益。**拿不准就往大拆一档**,"
                   "卡内可以再分步,但跨卡的每一条边都是一次真实的交接成本。",
    "title_matters": "title 要具体到**能一眼看出这张卡在干什么** —— 下游卡的上下文编译按 title 判相关性,"
                     "含糊的 title(如「处理一下座舱」)会让编译器判不出该继承什么。",
}


def routing_surface(project_roster):
    """返回路由契约(原样,不跑 LLM):``{available, roster, plan_contract, note}``。
    project_roster = [{name, description}, …](项目作用域,调用方传入;#8 负责过滤)。
    CC `/team` 拿这份 roster → 用 Opus 读描述对任务做 dry-run 路由 —— 和原生落卡**同源**
    (同一份角色描述;改描述 → 路由随之变)。**裸客户端可直接调,不需 roots。**

    `plan_contract`(S2,2026-08-11):拆卡的形状与硬约束。见上方 `PLAN_CONTRACT` 的说明 ——
    手拿 roster 是为了知道**派给谁**,拿 contract 是为了知道**拆成什么样**,两件事同一次读。
    """
    roster = [{"name": r.get("name"),
               "description": (r.get("description") or "").strip()
               or f"(no description; profile named {r.get('name')!r})",
               "has_description": bool((r.get("description") or "").strip())}
              for r in (project_roster or []) if r.get("name")]
    return {"available": True,
            "roster": roster,
            "plan_contract": PLAN_CONTRACT,
            "note": "路由面 = roster 描述(ADR 0016 owns 退役 / 0033 去私有 prompt 耦合):"
                    "CC 读描述用 Opus 自路由。拆卡形状与硬约束见 plan_contract(S2:规则事前告知,不靠撞墙学)。"}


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

    # ── 拆卡契约(S2)──────────────────────────────────────────────────────────
    pc = out.get("plan_contract") or {}
    chk("带 plan_contract(手拆图前一次读到形状与硬约束,不靠撞墙学)",
        set(pc) == {"shape", "hard", "checked", "granularity", "title_matters"})
    chk("硬约束四条齐(assignee / title / depends_on / 环)", len(pc.get("hard") or []) == 4)
    # 它会进**每一次**拆图的上下文 —— 长了就是在自己制造边界熵。留足余量但设上限。
    size = sum(len(str(v)) for v in pc.values())
    chk(f"contract 够短(≤1200 字符,实测 {size})", size <= 1200)
    chk("空 roster 时 contract 仍在(规则与有没有角色无关)",
        bool(routing_surface([]).get("plan_contract")))
    print("\n" + ("== routing surface 守门 PASS ==" if ok else "== FAIL =="))
    return 0 if ok else 1


if __name__ == "__main__":
    import sys
    sys.exit(_selftest())
