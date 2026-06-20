#!/usr/bin/env python3
"""roster_v2.py — team 元模型 v2 的编译期核心(ADR 0034)。

纯函数,运行期不可见(Hermes 只见展开后的扁平 profile)。三件事:
  1. selector 求值器        —— key op value + and/or/not + '*';就近覆盖按特异度。
  2. 资源绑定解析           —— defaults ⊕ role.labels → 有效标签 → bindings(组级)∪ bind(个体)→ 压平资源清单。
  3. A2A-native 双渲染器    —— 同一 descriptor → Hermes description 字符串 + A2A Agent Card(同源,不可漂移)。

吸收 capability_scope.py 的"按 project/role 限定"——那只是 selector 的特例(select: project==X / name==role)。

CLI:
  python3 roster_v2.py --selftest [<roster.yaml>]   # 对样例 fixture 跑求值/渲染自测
  python3 roster_v2.py --resolve <role> [<roster.yaml>]  # 打印某角色解析出的资源 + 渲染产物
"""
import json
import os
import re
import sys

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
TEAM = os.path.dirname(HERE)
EXAMPLE = os.path.join(TEAM, "schema", "roster.v2.example.yaml")

RESOURCE_KINDS = ("skill", "mcp", "plugin", "toolset")


# ─────────────────────────────── selector ───────────────────────────────
# 语法(team-meta-model §3):
#   expr := or_expr ;  or := and (("or") and)* ;  and := not (("and") not)*
#   not  := "not" not | atom ;  atom := "(" expr ")" | "*" | key op value
#   op   := "==" | "!=" | "in" ;  value := bareword | "[" list "]"
_TOKEN = re.compile(r"\s*(==|!=|\(|\)|\[|\]|,|\*|[A-Za-z0-9_./-]+)")
_KEYWORDS = {"and", "or", "not", "in"}


def _tokenize(s):
    toks, i = [], 0
    while i < len(s):
        m = _TOKEN.match(s, i)
        if not m:
            raise ValueError(f"selector 语法错(位置 {i}):{s!r}")
        i = m.end()
        toks.append(m.group(1))
    return toks


def parse_selector(expr):
    """expr(str) → AST 元组。AST 节点:
    ('all',) | ('cmp', key, op, value|list) | ('not', n) | ('and', a, b) | ('or', a, b)"""
    toks = _tokenize(expr)
    pos = [0]

    def peek():
        return toks[pos[0]] if pos[0] < len(toks) else None

    def eat(t=None):
        cur = peek()
        if cur is None or (t is not None and cur != t):
            raise ValueError(f"selector 解析错:期望 {t!r} 得到 {cur!r} in {expr!r}")
        pos[0] += 1
        return cur

    def p_or():
        node = p_and()
        while peek() == "or":
            eat("or")
            node = ("or", node, p_and())
        return node

    def p_and():
        node = p_not()
        while peek() == "and":
            eat("and")
            node = ("and", node, p_not())
        return node

    def p_not():
        if peek() == "not":
            eat("not")
            return ("not", p_not())
        return p_atom()

    def p_atom():
        cur = peek()
        if cur == "(":
            eat("(")
            node = p_or()
            eat(")")
            return node
        if cur == "*":
            eat("*")
            return ("all",)
        # comparison: key op value
        key = eat()
        if key in _KEYWORDS or key in ("(", ")", "[", "]", ","):
            raise ValueError(f"selector:期望 key,得到 {key!r} in {expr!r}")
        op = eat()
        if op == "in":
            eat("[")
            vals = []
            if peek() != "]":
                vals.append(eat())
                while peek() == ",":
                    eat(",")
                    vals.append(eat())
            eat("]")
            return ("cmp", key, "in", vals)
        if op not in ("==", "!="):
            raise ValueError(f"selector:未知运算符 {op!r} in {expr!r}")
        return ("cmp", key, op, eat())

    node = p_or()
    if pos[0] != len(toks):
        raise ValueError(f"selector 多余 token:{toks[pos[0]:]} in {expr!r}")
    return node


def selector_match(ast, ctx):
    """ctx = 该 profile 的 {name} ∪ 有效 labels(含硬轴值)。"""
    tag = ast[0]
    if tag == "all":
        return True
    if tag == "cmp":
        _, key, op, val = ast
        got = ctx.get(key)
        if op == "==":
            return got == val
        if op == "!=":
            return got != val
        if op == "in":
            return got in val
    if tag == "not":
        return not selector_match(ast[1], ctx)
    if tag == "and":
        return selector_match(ast[1], ctx) and selector_match(ast[2], ctx)
    if tag == "or":
        return selector_match(ast[1], ctx) or selector_match(ast[2], ctx)
    raise ValueError(f"未知 AST 节点 {ast!r}")


def selector_keys(ast):
    """该 selector 约束了哪些键(供特异度判定)。"""
    tag = ast[0]
    if tag == "all":
        return set()
    if tag == "cmp":
        return {ast[1]}
    if tag == "not":
        return selector_keys(ast[1])
    if tag in ("and", "or"):
        return selector_keys(ast[1]) | selector_keys(ast[2])
    return set()


def _specificity(keys):
    """就近覆盖排序:name 级最高,其次约束键数。返回可比较元组。"""
    return (1 if "name" in keys else 0, len(keys))


# ─────────────────────────── 标签与资源解析 ───────────────────────────
def effective_labels(role, defaults):
    """defaults.labels ⊕ role.labels(角色同名键胜)。"""
    out = dict((defaults.get("labels") or {}))
    out.update(role.get("labels") or {})
    out.setdefault("project", "*")
    return out


def _as_refs(give):
    """give 可为单个 resourceRef 或列表 → [(kind, name), ...]。"""
    items = give if isinstance(give, list) else [give]
    refs = []
    for it in items:
        for kind in RESOURCE_KINDS:
            if kind in it:
                refs.append((kind, it[kind]))
    return refs


def resolve_resources(role, roster):
    """解析一个角色压平后的资源清单。
    顺序 = 按特异度升序应用(组级 bindings + 个体 bind),remove 就近覆盖。
    返回 {kind: sorted([name, ...])}。"""
    defaults = roster.get("defaults", {}) or {}
    ctx = dict(effective_labels(role, defaults))
    ctx["name"] = role.get("name")

    # 收集 (specificity, remove, refs)
    applies = []
    for b in roster.get("bindings", []) or []:
        ast = parse_selector(b["select"])
        if selector_match(ast, ctx):
            applies.append((_specificity(selector_keys(ast)), bool(b.get("remove")), _as_refs(b["give"])))
    # 个体 bind = name 级语法糖(最高特异度)
    for it in role.get("bind", []) or []:
        applies.append(((1, 99), False, _as_refs(it)))

    applies.sort(key=lambda x: x[0])  # 特异度升序:具体的后应用
    have = set()  # (kind, name)
    for _, remove, refs in applies:
        if remove:
            have -= set(refs)
        else:
            have |= set(refs)

    out = {k: [] for k in RESOURCE_KINDS}
    for kind, name in have:
        out[kind].append(name)
    return {k: sorted(v) for k, v in out.items()}


# ─────────────────────────── A2A 双渲染器 ───────────────────────────
def render_hermes_description(descriptor):
    """descriptor → Hermes kanban_decompose 的路由字符串(单一真相的投影之一)。
    summary 为主(已含 【交付物】/【不做】 边界);附 skill 名增信号。"""
    summary = (descriptor.get("summary") or "").strip()
    skills = descriptor.get("skills") or []
    if skills:
        tags = " · ".join(s.get("name", s.get("id", "")) for s in skills)
        return f"{summary}\n能力:{tags}" if tags else summary
    return summary


def render_agent_card(role_name, descriptor, labels=None, url=None):
    """descriptor → A2A Agent Card(对外能力真相;导出=恒等)。"""
    card = {
        "name": role_name,
        "description": (descriptor.get("summary") or "").strip(),
        "version": "0.1.0",
        "skills": descriptor.get("skills") or [],
    }
    if url:
        card["url"] = url
    if descriptor.get("capabilities"):
        card["capabilities"] = descriptor["capabilities"]
    if descriptor.get("securitySchemes"):
        card["securitySchemes"] = descriptor["securitySchemes"]
    return card


# ─────────────────────────────── IO ───────────────────────────────
def role_view(role, roster):
    """v1 兼容视图:给只读消费者(checkup/workflow/advisor/gen-team)一个 v1-shaped dict,
    从 v2 派生——labels→hand/project/tier/division/autonomy;resolve→skills/mcp/plugins/toolsets;
    descriptor.summary→description。让 v1 消费者改动最小、不再各自解析 roster 结构。"""
    defaults = roster.get("defaults", {}) or {}
    labels = effective_labels(role, defaults)
    res = resolve_resources(role, roster)
    return {
        "name": role.get("name"),
        "hand": labels.get("hand"),
        "project": labels.get("project"),
        "tier": labels.get("tier"),
        "division": labels.get("division"),
        "autonomy": labels.get("autonomy"),
        "model": role.get("model") or defaults.get("model"),
        "description": (role.get("descriptor", {}) or {}).get("summary", "").strip(),
        "skills": res["skill"],
        "mcp": res["mcp"],
        "plugins": res["plugin"],
        "toolsets": res["toolset"],
        "is_orchestrator": "kanban-orchestrator" in res["skill"],   # 能拆卡=有此能力(取代 spawn)
    }


def load_roster(path=None):
    return yaml.safe_load(open(path or EXAMPLE, encoding="utf-8")) or {}


def role_by_name(roster, name):
    for r in roster.get("roles", []):
        if r.get("name") == name:
            return r
    raise KeyError(name)


def project_resources(roster, project=None, role=None):
    """v2 项目作用域:本 project 下可装的 {skills, tools(=mcp)} 联合集 —— = 所有归属本项目的
    角色经 resolve_resources 拿到的资源并集。归属判定:角色 effective_labels.project ∈
    {None(未声明),'*'(通配/全局共享),==project}。role 限定 → 只算这一角色。

    取代旧 `capability_scope.resolve`(SLIM 后恒返全局,无项目过滤)。/team equip 推荐候选、
    capability_projector 投影 manifest 都走这里——roster v2 selector 已是单一真相源。
    """
    defaults = roster.get("defaults", {}) or {}
    skills, mcps = set(), set()
    for r in roster.get("roles", []):
        if not isinstance(r, dict) or not r.get("name"):
            continue
        if role and r["name"] != role:
            continue
        if project is not None:
            rp = effective_labels(r, defaults).get("project")
            if rp not in (None, "*", project):
                continue
        res = resolve_resources(r, roster)
        skills.update(res.get("skill") or [])
        mcps.update(res.get("mcp") or [])
    return {"skills": sorted(skills), "tools": sorted(mcps)}


# ─────────────────────────────── selftest ───────────────────────────────
def selftest(path=None):
    roster = load_roster(path)
    errs = []

    # 1) selector 求值单元
    sel_cases = [
        ("*", {}, True),
        ("hand != none", {"hand": "claude-code"}, True),
        ("hand != none", {"hand": "none"}, False),
        ("division == engineering and hand != none", {"division": "engineering", "hand": "none"}, False),
        ("division == engineering and hand != none", {"division": "engineering", "hand": "codex"}, True),
        ("tier in [core, optional]", {"tier": "optional"}, True),
        ("not division == engineering", {"division": "leadership"}, True),
        ("name == cto or name == dev", {"name": "dev"}, True),
    ]
    for expr, ctx, want in sel_cases:
        got = selector_match(parse_selector(expr), ctx)
        if got != want:
            errs.append(f"selector 求值错: {expr!r} on {ctx} = {got} 期望 {want}")

    # 2) 资源解析(对样例 fixture 断言压平结果 = 契约 #3 等价)
    res = {r["name"]: resolve_resources(r, roster) for r in roster.get("roles", [])}
    expect = {
        "cto": {  # hand:none → 不继承任何 hand!=none 的组级 plugin
            "toolset": ["hermes-cli", "kanban", "memory"],
            "skill": ["kanban-orchestrator"],
            "plugin": [],
        },
        "dev": {  # 工程 + cc → 继承组级 software-development/superpowers/document-skills
            "skill": ["autonomous-ai-agents", "software-development", "writing-plans"],
            "plugin": ["anthropics-skills/document-skills", "official/commit-commands", "superpowers/superpowers"],
        },
        "ruthless-vc": {  # leadership + cc → 只继承全手共享 document-skills,无工程组级
            "toolset": ["file", "hermes-cli"],
            "plugin": ["anthropics-skills/document-skills"],
            "skill": [],
        },
    }
    for role, want in expect.items():
        if role not in res:
            errs.append(f"样例缺角色 {role}")
            continue
        for kind, names in want.items():
            if res[role][kind] != names:
                errs.append(f"{role}.{kind} 解析={res[role][kind]} 期望={names}")

    # 3) 双渲染器(同源 + 形状)
    cto = role_by_name(roster, "cto")
    desc = cto["descriptor"]
    hstr = render_hermes_description(desc)
    card = render_agent_card("cto", desc)
    if desc["summary"][:10] not in hstr:
        errs.append("render_hermes_description 未含 summary")
    if card["description"] != desc["summary"].strip():
        errs.append("Agent Card.description 与 summary 不同源")
    if card["skills"] != desc["skills"]:
        errs.append("Agent Card.skills 非恒等映射")
    # 同源不变式:二者都从同一 summary 派生
    if desc["summary"].strip() not in hstr or card["description"] != desc["summary"].strip():
        errs.append("string↔card 同源不变式破")

    print("=== roster_v2 selftest ===")
    print(f"selector 用例={len(sel_cases)} · 解析角色={list(res)} · 渲染=cto")
    if errs:
        for e in errs:
            print("  ✗", e)
        print(f"FAIL: {len(errs)} 错")
        return 1
    print(f"✓ PASS(selector {len(sel_cases)} + 资源解析 {len(expect)} 角色 + 双渲染同源 全过)")
    return 0


if __name__ == "__main__":
    args = sys.argv[1:]
    if "--selftest" in args:
        rest = [a for a in args if a != "--selftest"]
        sys.exit(selftest(rest[0] if rest else None))
    if "--resolve" in args:
        i = args.index("--resolve")
        role_name = args[i + 1]
        path = args[i + 2] if len(args) > i + 2 else None
        roster = load_roster(path)
        role = role_by_name(roster, role_name)
        out = {
            "labels": effective_labels(role, roster.get("defaults", {}) or {}),
            "resources": resolve_resources(role, roster),
            "hermes_description": render_hermes_description(role["descriptor"]),
            "agent_card": render_agent_card(role_name, role["descriptor"]),
        }
        print(json.dumps(out, ensure_ascii=False, indent=2))
        sys.exit(0)
    print(__doc__)
