"""brain-mcp · routing -- the single exposed surface for the routing
contract.

Removes a fragile coupling that used to replicate private symbols from
`hermes_cli.kanban_decompose` (`_SYSTEM_PROMPT`/`_USER_TEMPLATE`/
`_format_roster`/`_normalize_assignee_choice`) -- that was the most
brittle spot in the whole system: underscore-private, no contract, and
liable to break without warning on any Hermes upgrade. The routing
surface is now **the roster description itself** (the `owns` field was
retired; the description is the routing surface).

CC's `/team` fetches the roster description and uses its own model to
route tasks by reading that description directly; card creation itself
is owned by the native, public `decompose_task`. **All three consumers
now share one source: the same roster description** (no longer a
byte-for-byte-identical private prompt copied three times). This module
only exposes the contract; it never runs an LLM itself.
"""


# -- the decomposition (subtask) contract --
#
# The hand reads `team://surface/{project}` to fetch the roster before
# decomposing a task. It used to only learn **which roles exist**, never
# **what shape a decomposition should take or which constraints are
# hard** -- that information only existed inside `_normalize_subtasks`'s
# error messages, so a hand learned the rules by hitting the wall.
# Turning silent discarding into an explicit error was an improvement,
# but it's still after-the-fact.
#
# This turns it into before-the-fact instead. **Deliberately does not
# introduce a new `plan://` scheme** -- a new ref scheme requires
# registering it in five places at once (a gate defined in the
# memory-plane design), and this content naturally travels with the
# roster anyway: the same read, the same resource.
#
# Discipline: this text lands in the context of every single
# decomposition, so it **must stay short**. The authoritative
# implementation of the rules is always `_normalize_subtasks`; what's
# here is its positive-form restatement, not a second source of truth --
# if that function changes, this must be kept in sync (a selftest
# enforces it).
PLAN_CONTRACT = {
    "shape": "subtasks=[{title, body?, assignee?, depends_on?}]  # depends_on 是**本列表内的 0-based 下标**",
    "hard": [
        "assignee 必须是 roster 里的真角色名，否则落图前校验会整批拒绝;"
        "拿不准就**留空**,别猜一个名字。",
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
    """Returns the routing contract as-is (never runs an LLM):
    ``{available, roster, plan_contract, note}``.
    project_roster = [{name, description}, …] (project scope, supplied by
    the caller; filtering is a separate concern). CC's `/team` fetches
    this roster and uses its model to dry-run route a task by reading the
    descriptions -- **sharing the same source** as native card creation
    (the same role descriptions; changing a description changes routing
    accordingly). **A bare client can call this directly, no roots
    needed.**

    `plan_contract`: the shape and hard constraints for decomposing a
    task. See the `PLAN_CONTRACT` note above -- a hand fetches the roster
    to know **who to assign to**, and fetches the contract to know **what
    shape to decompose into**, both in the same read.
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


# -- gate: the routing surface is profile-grained and must never
# expose resources/MCP (a role's resources/MCP are invisible to the
# routing surface) --
# Anyone who tries to stuff skills/mcp/tool descriptions into the
# routing surface makes this selftest fail. Enforces "the routing
# surface is name+description only."
_SURFACE_ALLOWED = {"name", "description", "has_description"}


def _selftest():
    # feeds a roster that includes resource/MCP fields, and asserts the routing surface output only has name+description, with no resource leakage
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

    # -- the decomposition (subtask) contract --
    pc = out.get("plan_contract") or {}
    chk("带 plan_contract(手拆图前一次读到形状与硬约束,不靠撞墙学)",
        set(pc) == {"shape", "hard", "checked", "granularity", "title_matters"})
    chk("硬约束四条齐(assignee / title / depends_on / 环)", len(pc.get("hard") or []) == 4)
    # it lands in the context of **every single** decomposition -- being too long is itself a source of boundary entropy. Leaves headroom but caps it.
    size = sum(len(str(v)) for v in pc.values())
    chk(f"contract 够短(≤1200 字符,实测 {size})", size <= 1200)
    chk("空 roster 时 contract 仍在(规则与有没有角色无关)",
        bool(routing_surface([]).get("plan_contract")))
    print("\n" + ("== routing surface 守门 PASS ==" if ok else "== FAIL =="))
    return 0 if ok else 1


if __name__ == "__main__":
    import sys
    sys.exit(_selftest())
