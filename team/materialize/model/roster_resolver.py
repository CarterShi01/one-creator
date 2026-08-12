#!/usr/bin/env python3
"""roster_resolver.py — team 元模型 v2 的编译期核心(ADR 0034)。

纯函数,运行期不可见(Hermes 只见展开后的扁平 profile)。三件事:
  1. selector 求值器        —— key op value + and/or/not + '*';就近覆盖按特异度。
  2. 资源绑定解析           —— defaults ⊕ role.labels → 有效标签 → bindings(组级)∪ bind(个体)→ 压平资源清单。
  3. A2A-native 双渲染器    —— 同一 descriptor → Hermes description 字符串 + A2A Agent Card(同源,不可漂移)。

吸收 capability_scope.py 的"按 project/role 限定"——那只是 selector 的特例(select: project==X / name==role)。

CLI:
  python3 roster_resolver.py --selftest [<roster.yaml>]   # 对样例 fixture 跑求值/渲染自测
  python3 roster_resolver.py --resolve <role> [<roster.yaml>]  # 打印某角色解析出的资源 + 渲染产物
"""
import json
import os
import re
import sys

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
TEAM = HERE                                            # 向上找 team/(深度无关:materialize/model/ 下)
while os.path.basename(TEAM) != "team" and TEAM != os.path.dirname(TEAM):
    TEAM = os.path.dirname(TEAM)
REPO = os.path.dirname(TEAM)
if REPO not in sys.path:
    sys.path.insert(0, REPO)
import catalog_api as capability_api  # noqa: E402   ← 同目录,无需 path 插入
EXAMPLE = os.path.join(TEAM, "core", "roster.example.yaml")
LEGACY_RESOURCES = os.path.join(TEAM, "core", "resources.yaml")
CAPABILITY_CATALOG = os.path.join(REPO, "capability", "core", "catalog.yaml")
RESOURCES = CAPABILITY_CATALOG   # 全局能力注册表(单一真相源);legacy team/core/resources.yaml 仅作过渡回落

RESOURCE_KINDS = ("skill", "mcp", "cc-plugin")


# ─────────────────────────────── selector ───────────────────────────────
# 语法(team-meta-model §3):
#   expr := or_expr ;  or := and (("or") and)* ;  and := not (("and") not)*
#   not  := "not" not | atom ;  atom := "(" expr ")" | "*" | key op value
#   op   := "==" | "!=" | "in" | "~" ;  value := bareword | "[" list "]"
#   "~" = 子树/层级前缀:值是组织树某节点的路径(用 / 分层,如 engineering/backend),
#         匹配【该节点本身 + 其所有子孙】。零父指针:树活在 label 命名空间里,选节点=写 selector。
_TOKEN = re.compile(r"\s*(==|!=|~|\(|\)|\[|\]|,|\*|[A-Za-z0-9_./-]+)")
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
        if op not in ("==", "!=", "~"):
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
        if op == "~":
            # 子树:got 是 val 节点本身,或其子孙(路径以 / 分层)。
            # 防误伤:'engineeringX' 不算 'engineering' 的子孙(必须整段边界对齐)。
            if got is None:
                return False
            base = (val[:-2] if val.endswith("/*") else val).rstrip("/")
            return got == base or got.startswith(base + "/")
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


def _cmps(ast):
    """收集 AST 里所有 ('cmp', key, op, val) 比较节点。"""
    tag = ast[0]
    if tag == "cmp":
        return [ast]
    if tag == "not":
        return _cmps(ast[1])
    if tag in ("and", "or"):
        return _cmps(ast[1]) + _cmps(ast[2])
    return []


def _spec(ast):
    """就近覆盖排序键:(name级, 约束数, 精度分)。精度:== / in 精确 > ~ 子树;
    同 op 下路径越深越具体(engineering/backend 覆盖 engineering)。个体 bind 见调用处置顶。"""
    cmps = _cmps(ast)
    name_lvl = 1 if any(c[1] == "name" for c in cmps) else 0
    score = 0
    for _, _key, op, val in cmps:
        depth = str(val).count("/") if isinstance(val, str) else 0
        score += (10 + depth) if op in ("==", "in") else (1 + depth) if op == "~" else 5
    return (name_lvl, len(cmps), score)


# ─────────────────────────── 标签与资源解析 ───────────────────────────
def effective_labels(role, defaults):
    """defaults.labels ⊕ role.labels(角色同名键胜)。"""
    out = dict((defaults.get("labels") or {}))
    out.update(role.get("labels") or {})
    out.setdefault("project", "*")
    return out


_REG_CACHE = None


def resource_catalog_path():
    """能力注册表路径 = `team/core/catalog.yaml`(ADR 0101:并回 team,旧回落已删)。"""
    return str(capability_api.catalog_path(REPO))


def resource_schema_path():
    return str(capability_api.schema_path(REPO))


def _registry():
    """模块级缓存的资源注册表(静态,一轮内不变)。"""
    global _REG_CACHE
    if _REG_CACHE is None:
        _REG_CACHE = load_resources()
    return _REG_CACHE


def _as_refs(give, registry=None):
    """give 可为:单个 resourceRef / 列表 / {select: <资源 selector>}。
    后者 = ★对称绑定★:gen 期对资源注册表展开成字面 refs(profile-selector → resource-selector)。
    展开止于 gen 期,运行期只见压平结果(防误读:投影维度不增)。cli 资源(shared-state binary)不入角色资源面。"""
    items = give if isinstance(give, list) else [give]
    refs = []
    for it in items:
        if isinstance(it, dict) and "select" in it:
            for r in select_resources(it["select"], registry):
                if r.get("kind") in RESOURCE_KINDS:
                    refs.append((r["kind"], r["name"]))
            continue
        for kind in RESOURCE_KINDS:
            if kind in it:
                refs.append((kind, it[kind]))
    return refs


def resolve_resources(role, roster, registry=None):
    """解析一个角色压平后的资源清单。
    顺序 = 按特异度升序应用(组级 bindings + 个体 bind),remove 就近覆盖。
    give 支持字面 ref 或 {select: <资源selector>}(对称绑定,gen 期展开)。
    返回 {kind: sorted([name, ...])}。"""
    defaults = roster.get("defaults", {}) or {}
    reg = registry if registry is not None else _registry()
    ctx = dict(effective_labels(role, defaults))
    ctx["name"] = role.get("name")

    # 收集 (specificity, remove, refs)
    applies = []
    for b in roster.get("bindings", []) or []:
        ast = parse_selector(b["select"])
        if selector_match(ast, ctx):
            applies.append((_spec(ast), bool(b.get("remove")), _as_refs(b["give"], reg)))
    # 个体 bind = name 级语法糖(最高特异度,置顶覆盖组级)
    for it in role.get("bind", []) or []:
        applies.append(((1, 99, 9999), False, _as_refs(it, reg)))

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


# ── ADR 0060:agentgateway 接进手的数据路径(per-profile 路由)──
# 名单内的 http leaf,手侧 URL 一律改写成网关路由(不再直连 upstream);
# 消费者 = gen-profiles(Hermes 手 config.yaml)+ install-team 5d(CC 手 .claude.json)+ gen-gateway-config(路由面)。
# 灰度纪律:加一个名字前必须 curl 基线比对(直连 vs 经网关 tools/list;有 allow-list 的按声明收窄)。
# 已验:lark(24=24)· playwright(直连23/frontend经authz=12=声明收窄首次强制/qa=23)· dify-canary(1,活)
#      · context7(官方远程端点,容器内 HTTP 200)。
# HOST/PORT 与 gen-gateway-config.build_config(port=3000)同源(gen-profiles --selftest 断言守着)。
GATEWAY_ROUTED = {"lark", "playwright", "dify-canary", "context7"}
GATEWAY_HOST = "agentgateway"   # docker service 名(hermes-agent 容器内可解析;CC 手也在该网络跑)
GATEWAY_PORT = 3000


def gateway_route_path(role, leaf=None, n_http=1):
    """ADR 0060 命名纪律:网关路由**永远单 target**。多 target 一条路由 = agentgateway 强制给工具名加
    `<target>_` 前缀(2026-07-03 throwaway 网关实证:playwright+lark 双 target → 47 工具全带前缀;
    单 target 实证零前缀)= 工具键漂移,squad-gate/allow-list/遥测 key 全崩。
    故:单 http leaf 的 profile → `/<profile>`(兼容既有 live 消费者,含外部 /cto);
       ≥2 个 http leaf → `/<profile>/<leaf>` per-leaf 路由(每条仍单 target,零前缀零漂移)。
    n_http = 该 profile bound 的 http leaf 总数(三个生成器各自从同一 resolve 计得,天然同源)。"""
    return f"/{role}" if n_http <= 1 else f"/{role}/{leaf}"


def gateway_url(role, leaf=None, n_http=1):
    """ADR 0060:某 profile 消费某 http leaf 的网关端点(收窄视图)。"""
    return f"http://{GATEWAY_HOST}:{GATEWAY_PORT}{gateway_route_path(role, leaf, n_http)}/mcp"


def resolve_mcp_allow(role, roster):
    """{mcp_name: allow_globs|None} —— 一个角色每个 bound mcp 的工具 allow-list(业界 MCP RBAC 标准)。
    None=全部工具(无 allow 或含 '*');[]=全禁;[globs]=仅匹配。多 binding 给同 mcp:并集;任一全放=全放。
    ★旁路解析★:不进 resolve_resources 主契约(避免 ripple 全 consumer);只供 gateway(mcpAuthorization)+ CC 投影。"""
    defaults = roster.get("defaults", {}) or {}
    ctx = dict(effective_labels(role, defaults))
    ctx["name"] = role.get("name")
    acc = {}  # name -> set(globs) | None(=全放)

    def consume(give):
        for it in (give if isinstance(give, list) else [give]):
            if not isinstance(it, dict) or "mcp" not in it:
                continue
            name = it["mcp"]
            if acc.get(name, False) is None:    # 已判全放 → 锁定
                continue
            allow = it.get("allow")
            if allow is None or "*" in allow:
                acc[name] = None
            else:
                acc[name] = (acc.get(name) or set()) | set(allow)

    for b in roster.get("bindings", []) or []:
        if selector_match(parse_selector(b["select"]), ctx):
            consume(b["give"])
    for it in role.get("bind", []) or []:
        consume(it)
    return {k: (None if v is None else sorted(v)) for k, v in acc.items()}


# ─────────────────────────── A2A 双渲染器 ───────────────────────────
def render_hermes_description(description):
    """role.description → Hermes kanban_decompose 路由串(= description 本体,已含【交付物】/【不做】边界)。
    对齐 A2A:AgentCard.description 与路由串同源(就是 description 字段本身)。"""
    return (description or "").strip()


def render_agent_card(role_name, description, skills=None, labels=None, url=None,
                      capabilities=None, securitySchemes=None):
    """role.description + 派生 skills → A2A AgentCard(name/description/skills;对外能力真相)。
    skills 由调用方从 bind ⋈ resources 派生(不在 roster 硬存);capabilities/securitySchemes 发布时按需补。"""
    card = {
        "name": role_name,
        "description": (description or "").strip(),
        "version": "0.1.0",
        "skills": skills or [],
    }
    if url:
        card["url"] = url
    if capabilities:
        card["capabilities"] = capabilities
    if securitySchemes:
        card["securitySchemes"] = securitySchemes
    return card


# ─────────────────────────────── IO ───────────────────────────────
def role_view(role, roster):
    """v1 兼容视图:给只读消费者(checkup/workflow/gen-team)一个 v1-shaped dict,
    从 v2 派生——labels→hand/project/tier/division/autonomy;resolve→skills/mcp/plugins/toolsets;
    descriptor.summary→description。让 v1 消费者改动最小、不再各自解析 roster 结构。"""
    defaults = roster.get("defaults", {}) or {}
    labels = effective_labels(role, defaults)
    res = resolve_resources(role, roster)
    execution = role.get("execution") if isinstance(role.get("execution"), dict) else {}
    return {
        "name": role.get("name"),
        "hand": labels.get("hand"),
        "project": labels.get("project"),
        "division": labels.get("division"),
        "model": role.get("model") or defaults.get("model"),
        "description": (role.get("description") or "").strip(),
        "execution": {
            "fallback_hands": list(execution.get("fallback_hands") or []),
        },
        "skills": res["skill"],
        "mcp": res["mcp"],
        "plugins": res["cc-plugin"],
        "toolsets": res.get("toolset", []),   # toolset 已非资源 kind(引擎默认全开);保留字段恒空,v1 兼容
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
    projector 投影 manifest 都走这里——roster v2 selector 已是单一真相源。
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


def roles_matching(roster, select):
    """匹配 selector 的角色【名字】列表(供路由 scope:组织树某节点的子树成员)。
    与 scope_resources 同源(都按 selector_match 过滤角色),只是返回名字而非资源并集。"""
    defaults = roster.get("defaults", {}) or {}
    ast = parse_selector(select)
    out = []
    for r in roster.get("roles", []):
        if not isinstance(r, dict) or not r.get("name"):
            continue
        ctx = dict(effective_labels(r, defaults))
        ctx["name"] = r["name"]
        if selector_match(ast, ctx):
            out.append(r["name"])
    return out


def scope_resources(roster, select="*", role=None):
    """组织树作用域:对【匹配 selector `select` 的所有角色】求资源并集 → {skills, tools(=mcp), plugins}。

    这是"选一个组织树节点 → 加载该节点及其所有子孙的资源"的落地:树活在 label 里,
    选节点 = 写 selector。例:
      scope_resources(roster, "division ~ engineering")            # engineering 部门整棵子树
      scope_resources(roster, "division ~ engineering/backend")    # 只 backend 子部门及其下
      scope_resources(roster, "tier == core and hand != none")     # 任意 selector 组合
    `project_resources` 是它在 project 轴上的特例(project 的 None/'*' 通配语义略不同,故另留)。
    role 限定 → 只算该角色。返回值与 project_resources 同形(skills/tools),另带 plugins。
    """
    defaults = roster.get("defaults", {}) or {}
    ast = parse_selector(select)
    acc = {"skills": set(), "tools": set(), "plugins": set()}
    for r in roster.get("roles", []):
        if not isinstance(r, dict) or not r.get("name"):
            continue
        if role and r["name"] != role:
            continue
        ctx = dict(effective_labels(r, defaults))
        ctx["name"] = r["name"]
        if not selector_match(ast, ctx):
            continue
        res = resolve_resources(r, roster)
        acc["skills"].update(res.get("skill") or [])
        acc["tools"].update(res.get("mcp") or [])
        acc["plugins"].update(res.get("cc-plugin") or [])
    return {k: sorted(v) for k, v in acc.items()}


# ─────────── 能力目录(底座对称:resource 也带 label,同一 selector 可选中)───────────
def load_resources(path=None, normalize=True):
    """统一能力目录(canonical: team/core/catalog.yaml).

    Shape: {resources:[{name,labels:{kind,...},description,...}]}.
    ★归一化(normalize=True):两处回升(运行期便利,非持久;文件/schema 真相在嵌套形)——
      ① kind 真相源 = labels.kind(ADR 0047:OC 分类→K8s labels)→ 回升到顶层 r['kind']。
      ② kind-exclusive payload 块(flat-artifact-kinds opt-B:mcp/cc-plugin/command/hook 各一个 <kind> 块)
         → 回升块内字段到顶层 r[field],让既有消费者(tools_view/emit/adapter…)读 r['transport']/r['intent']
         等不变(同 kind 回升的老办法,零散落读点改动)。
    normalize=False = 原始嵌套结构(供 schema 校验)。"""
    p = path or resource_catalog_path()
    reg = (yaml.safe_load(open(p, encoding="utf-8")) or {}) if os.path.isfile(p) else {}
    if not normalize:
        return reg                                 # 原始嵌套结构(供 schema 校验:payload 在 <kind> 块内)
    for r in reg.get("resources", []) or []:
        if isinstance(r, dict):
            lab = r.get("labels") or {}
            kind = lab.get("kind")
            if kind:
                r["kind"] = kind                   # 回升 ①:labels.kind → r['kind']
                blk = r.get(kind)                  # 回升 ②:<kind> 块(块名 = kind)内 payload → 顶层
                if isinstance(blk, dict):
                    for k, v in blk.items():
                        r.setdefault(k, v)         # setdefault:不覆盖既有顶层键(共享标准如 license 仍在顶层)
    return reg


def _resource_ctx(r):
    """资源 → selector 求值上下文 = labels ∪ {name, kind}(与角色 ctx 同形,故同一 selector_match)。"""
    ctx = dict(r.get("labels") or {})
    ctx["name"] = r.get("name")
    ctx["kind"] = r.get("kind")
    ctx.setdefault("project", "*")
    ctx.setdefault("hand", "*")
    return ctx


def select_resources(select, registry=None):
    """★对称原语★:对资源注册表跑 selector(资源 labels 当 ctx)→ 匹配的资源 dict 列表。
    与 roles_matching 完全对称 —— 同一 parse_selector/selector_match,只是求值对象换成资源。
    例:select_resources("kind == skill and division ~ engineering")
        select_resources("name == github")
    `*` 全选;'project == X' 只匹配 project 标签恰为 X 的资源(全局资源标 project: '*')。
    """
    reg = registry or load_resources()
    ast = parse_selector(select)
    return [r for r in reg.get("resources", []) if selector_match(ast, _resource_ctx(r))]


def resources_in_scope(project=None, hand=None, registry=None):
    """equip 作用域可见性(含通配 containment):资源对 (project × hand) 可见 ⟺
    资源 project 标签 ∈ {'*', project} 且 hand 标签 ∈ {'*', hand}。
    = 资源自己声明的 scope 决定它在哪个项目/哪只手出现(profile-independent 装备线的候选源)。
    返回匹配的资源 dict 列表。"""
    reg = registry or load_resources()
    out = []
    for r in reg.get("resources", []):
        ctx = _resource_ctx(r)
        if project is not None and ctx["project"] not in ("*", project):
            continue
        if hand is not None and ctx["hand"] not in ("*", hand):
            continue
        out.append(r)
    return out


# ── legacy 形状派生(零漂移:旧 3 文件的消费者改读这些,capability catalog 是唯一真相)──
def tools_view(registry=None):
    """派生旧 tools.yaml 的 {tools: {name: {invoke,kind,transport,endpoint,identity,targets,does,note?,ref?}}}。
    只含 mcp 服务件(cli 已移出资源注册表:底座二进制按名直接调)。"""
    reg = registry or load_resources()
    out = {}
    for r in reg.get("resources", []):
        if r.get("kind") != "mcp":
            continue
        t = {}
        labels = r.get("labels") or {}
        tags = labels.get("tags") or []
        t["kind"] = (tags[0] if tags else r.get("kind"))   # legacy tools.yaml kind:原 category → 现 labels.tags[0]
        for f in ("transport", "endpoint", "identity"):
            if f in r:
                t[f] = r[f]
        t["does"] = r.get("description", "")   # 输出键 does 保留(tools.yaml legacy/webui 契约);源字段=description
        meta = r.get("metadata") or {}
        if meta.get("note"):
            t["note"] = meta["note"]
        out[r["name"]] = t
    return out


def skill_descriptions(registry=None):
    reg = registry or load_resources()
    return {r["name"]: r.get("description", "") for r in reg.get("resources", []) if r.get("kind") == "skill"}


def plugin_descriptions(registry=None):
    """派生旧 capability-descriptions.yaml 的 plugins 段:{name: {description,url?,license?}}。"""
    reg = registry or load_resources()
    out = {}
    for r in reg.get("resources", []):
        if r.get("kind") != "cc-plugin":
            continue
        e = {"description": r.get("description", "")}
        if r.get("url"):
            e["url"] = r["url"]
        if r.get("license"):
            e["license"] = r["license"]
        out[r["name"]] = e
    return out


def plugin_marketplaces(registry=None):
    """cc-plugin 装源目录。ADR 0047:marketplace 是 CC 专属机制,住 hands.yaml.claude-code(不在通用 resources)。"""
    hp = os.path.join(TEAM, "core", "hands.yaml")   # ADR 0055:hands.yaml 迁 core/(声明层)
    d = yaml.safe_load(open(hp, encoding="utf-8")) or {} if os.path.isfile(hp) else {}
    return dict(((d.get("hands") or {}).get("claude-code") or {}).get("marketplaces", {}) or {})


def resource_names(kind=None, registry=None):
    """注册表里某 kind 的全部资源名(校验/孤儿检测用)。"""
    reg = registry or load_resources()
    return sorted(r["name"] for r in reg.get("resources", []) if kind is None or r.get("kind") == kind)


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
        # ── 子树 ~ (组织树多层:节点本身 + 任意深子孙;防前缀误伤)──
        ("division ~ engineering", {"division": "engineering"}, True),                   # 节点本身
        ("division ~ engineering", {"division": "engineering/backend"}, True),           # 子部门
        ("division ~ engineering", {"division": "engineering/backend/payments"}, True),  # 深子孙(任意层)
        ("division ~ engineering", {"division": "engineeringX"}, False),                 # 前缀但非子树(边界防误伤)
        ("division ~ engineering", {"division": "gtm-marketing"}, False),                # 别的树
        ("division ~ engineering/backend", {"division": "engineering"}, False),          # 父不在子树内(方向正确)
        ("division ~ engineering/backend", {"division": "engineering/backend/payments"}, True),
    ]
    for expr, ctx, want in sel_cases:
        got = selector_match(parse_selector(expr), ctx)
        if got != want:
            errs.append(f"selector 求值错: {expr!r} on {ctx} = {got} 期望 {want}")

    # 2) 资源解析(对样例 fixture 断言压平结果 = 契约 #3 等价)
    res = {r["name"]: resolve_resources(r, roster) for r in roster.get("roles", [])}
    expect = {
        "cto": {  # hand:hermes → 不继承 CC/Codex 的组级 plugin(toolset 已非 kind)
            "skill": ["kanban-orchestrator"],
            "cc-plugin": [],
        },
        "dev": {  # 工程 + cc → 继承组级 software-development/superpowers/document-skills
            "skill": ["autonomous-ai-agents", "software-development", "writing-plans"],
            "cc-plugin": ["anthropics-skills/document-skills", "official/commit-commands", "superpowers/superpowers"],
        },
        "ruthless-vc": {  # leadership + cc → 只继承全手共享 document-skills,无工程组级
            "cc-plugin": ["anthropics-skills/document-skills"],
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

    # 2b) scope_resources:组织树子树资源并集
    eng = scope_resources(roster, "division ~ engineering")
    allres = scope_resources(roster, "*")
    if "software-development" not in eng["skills"]:
        errs.append(f"scope_resources(engineering 子树) 应含 software-development:{eng['skills']}")
    if not set(eng["skills"]).issubset(set(allres["skills"])):
        errs.append("engineering 子树资源 应是 全局(*) 并集的子集")
    # 选别的子树不应混入(leadership 子树不含工程组 skill)
    lead = scope_resources(roster, "division ~ leadership")
    if "software-development" in lead["skills"]:
        errs.append("leadership 子树不应含工程组 software-development(子树隔离破)")

    # 2c) 资源注册表(底座对称:resource 也带 label,同一 selector 可选中)
    try:
        reg = load_resources()
        if reg.get("resources"):
            # 对称原语:同一 selector 跑在资源上
            eng_sk = [r["name"] for r in select_resources("kind == skill and division == engineering", reg)]
            if "software-development" not in eng_sk:
                errs.append(f"select_resources(engineering skill) 应含 software-development:{eng_sk}")
            named = [r["name"] for r in select_resources("name == github", reg)]
            if named != ["github"]:
                errs.append(f"select_resources(name==github) 应=[github]:{named}")
            # 子树 ~ 也能跑在资源上(与角色侧同一语义)
            sub = [r["name"] for r in select_resources("division ~ engineering and kind == cc-plugin", reg)]
            if "superpowers/superpowers" not in sub:
                errs.append(f"select_resources(~engineering plugin) 应含 superpowers/superpowers:{sub}")
            # scope 可见性(通配 containment):全局资源对任意 project 可见
            glob = {r["name"] for r in resources_in_scope(project="any-proj", hand="claude-code", registry=reg)}
            allnames = {r["name"] for r in reg["resources"]}
            if "software-development" not in glob:
                errs.append("resources_in_scope:全局(project:*) 资源应对任意 project 可见")
            if not glob.issubset(allnames):
                errs.append("resources_in_scope 返回了注册表外的资源")
            # 对称绑定:give: {select: <资源selector>} → resolve_resources gen 期展开成字面 refs
            synth = {
                "defaults": {"labels": {"hand": "claude-code", "project": "*"}},
                "bindings": [{"give": {"select": "kind == skill and division == engineering"},
                              "select": "name == tester"}],
                "roles": [{"name": "tester", "labels": {"division": "engineering"}}],
            }
            got = resolve_resources(synth["roles"][0], synth, registry=reg)["skill"]
            if "software-development" not in got:
                errs.append(f"give-select 展开应含 software-development:{got}")
            if "creative" in got:   # creative=gtm,不该进 engineering 展开(子集隔离)
                errs.append(f"give-select 误展开 gtm skill creative:{got}")
            # 派生保真(冒烟:数量)
            if len(tools_view(reg)) < 5 or len(skill_descriptions(reg)) < 10:
                errs.append("legacy 派生视图数量异常(tools/skill 太少)")
    except Exception as e:
        errs.append(f"资源注册表自测异常:{e}")

    # 3) 双渲染器(同源 + 形状):description → 路由串 + A2A card(skills 派生,此处传入)
    cto = role_by_name(roster, "cto")
    desc = (cto.get("description") or "").strip()
    hstr = render_hermes_description(desc)
    card = render_agent_card("cto", desc, skills=[{"id": "x", "name": "x", "description": "d"}])
    if desc[:10] not in hstr:
        errs.append("render_hermes_description 未含 description")
    if card["description"] != desc:
        errs.append("Agent Card.description 与 role.description 不同源")
    if not isinstance(card["skills"], list):
        errs.append("Agent Card.skills 非 list")
    # 同源不变式:路由串与 card.description 都=role.description
    if desc not in hstr or card["description"] != desc:
        errs.append("string↔card 同源不变式破")

    print("=== roster_resolver selftest ===")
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
            "hermes_description": render_hermes_description(role.get("description")),
            "agent_card": render_agent_card(role_name, role.get("description")),
        }
        print(json.dumps(out, ensure_ascii=False, indent=2))
        sys.exit(0)
    print(__doc__)
