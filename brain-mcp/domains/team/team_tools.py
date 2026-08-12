"""brain-mcp · team tools — OC's org layer (team/), exposed to CC (slice 4).

team/ is OC-brain knowledge about HOW you organize work (跨项目、跟你走;ADR 0005):
who can do what (roster). CC is a hand that CONSUMES this — before acting it asks
"派给谁" — it doesn't own it.

Zone 0: reads team/roster.yaml. NO model call.

治理旧清单已**整体移除**(2026-06-15,1.0 未跑通前过早,见 docs/design/system-model.md):
不再有 governance_check / HARD_GATES / plan_tools 的 sticky-block overlay。真闸=执行时人在 CC + CC 原生
permission(uniform 覆盖所有卡源头);引入自治①执行器时再加确定性闸。安全现状靠结构性(手无 push/钱/prod 凭证)。
本模块只剩 roster 发现面 + ADR 0020 的 consult(只读:派给谁 / 有无缺口)。
"""
import os
import re

import _repo

HERE = os.path.dirname(os.path.abspath(__file__))


def _repo_root():
    # restructure: 本文件已深入 brain-mcp/domains/team/,向上找含 team/ 与 brain-mcp/ 的 repo 根(深度无关)
    d = HERE
    while d != os.path.dirname(d):
        if os.path.isdir(os.path.join(d, "team")) and os.path.isdir(os.path.join(d, "brain-mcp")):
            return d
        d = os.path.dirname(d)
    return os.path.abspath(os.path.join(HERE, "..", "..", ".."))  # 兜底


def _team_dir():
    return os.path.abspath(os.path.expanduser(
        os.environ.get("OC_TEAM_DIR", os.path.join(_repo_root(), "team"))))


def _api():
    """materialize 公共门(ADR 0055)。懒加载 + 缓存;失败由各调用方 try/except 兜底(never crash)。
    团队目录入 sys.path 即可 `from materialize import api`,不再深捅 .../materialize/model。"""
    import sys
    td = _team_dir()
    if td not in sys.path:
        sys.path.insert(0, td)
    from materialize import api
    return api


def _load_roster():
    import yaml
    path = os.path.join(_team_dir(), "core", "roster.yaml")
    try:
        with open(path, encoding="utf-8") as f:
            d = yaml.safe_load(f)
    except Exception:  # noqa: BLE001 — missing/invalid roster → empty, never crash
        return []
    if not isinstance(d, dict):
        return d or []
    roles = d.get("roles", []) or []
    # ADR 0034:roster 是 v2(labels/descriptor/bind),经 roster_resolver.role_view 派生成 v1 形状 dict
    # (name/hand/project/tier/division/autonomy/description/skills/mcp/plugins/toolsets resolved),
    # 下游(roster_query/project_roster/routing_surface/role_hand/team_manifest/consult)零改动。
    try:
        rres = _api().resolver
        return [rres.role_view(r, d) for r in roles if isinstance(r, dict) and r.get("name")]
    except Exception:  # noqa: BLE001 — roster_resolver 不可用 → 回退旧 defaults 合并(向后兼容 v1 roster)
        defaults = d.get("defaults", {}) or {}
        if defaults:
            roles = [({**defaults, **r} if isinstance(r, dict) else r) for r in roles]
        return roles


def roster_query(role=None, capability=None, division=None, tier=None):
    """Query the roster (23 roles × 11 div). role=exact name → full record; else filter
    by capability (keyword over description/skills/toolsets) / division / tier; None = list all."""
    roles = _load_roster()
    if not roles:
        return {"error": "roster 读不到(team/roster.yaml 未挂载?设 OC_TEAM_DIR)"}
    if role:
        r = next((x for x in roles if x.get("name") == role), None)
        return r or {"error": f"unknown role {role}"}
    cap = (capability or "").lower()
    out = []
    for x in roles:
        if division and x.get("division") != division:
            continue
        if tier and x.get("tier") != tier:
            continue
        if cap:
            hay = " ".join([str(x.get("description", "")),
                            " ".join(x.get("skills", []) or []),
                            " ".join(x.get("toolsets", []) or [])]).lower()
            if cap not in hay:
                continue
        out.append({"name": x.get("name"), "division": x.get("division"),
                    "hand": x.get("hand"),
                    "description": x.get("description")})  # 全原生:边界写进 description(含 【交付物】/【不做】)
    return {"count": len(out), "roles": out}


def roster_role_names():
    """Just the role names from the roster (a plain accessor; routing/orchestration is Brain's)."""
    return [x.get("name") for x in _load_roster() if x.get("name")]


def project_roster(slug=None):
    """项目作用域 roster(#8,ADR 0024 项目级 profile 机制):**全局角色(`project` 为空或 `*`)+ 属于本项目
    (`project == slug`)的角色**。slug=None → 全集(无项目上下文时退回全部,不漏)。
    供 `routing_surface`(#3)给 `/team` / `/work plan` **只暴露本项目的角色**(省 token + 路由更准,且与
    Hermes 在该项目 workspace 只看得到本项目 installed profiles **同源**)。
    注:roster v2 缺省 `project: "*"`(roster.yaml defaults)= 全局,故"*"也算全局(早期只判空 → 误剪掉全部全局角色)。"""
    roles = _load_roster()
    if not slug:
        return roles
    return [r for r in roles
            if (r.get("project") or "*").strip() in ("", "*")  # 全局/共享角色(缺省 "*")
            or (r.get("project") or "").strip() == slug]        # 本项目专属角色


def scoped_roster(slug=None, scope=None):
    """路由 roster 的作用域过滤:先按 project(project_roster),再按可选 `scope` selector 收窄。
    `scope` = roster v2 selector 串;典型 = 组织树子树 `division ~ engineering` —— 让一只做开发任务的手
    **只在开发部门子树里路由**。扁平存储 + scoped 路由 = 100+ profile 可扩展(全量塞一个路由 prompt 才会崩)。

    纯 OC 侧、不碰原生:OC 的路由决策本就是座舱 Opus 读这份 roster 自拆(ADR 0033/0016),
    Hermes 只按已定 assignee 执行卡、不重新 route。所以收窄只发生在这份只读 roster 上。"""
    roles = project_roster(slug)
    if not scope:
        return roles
    try:
        rres = _api().resolver
        ast = rres.parse_selector(scope)
    except Exception as e:  # noqa: BLE001
        raise ValueError(f"team_surface scope 非法 selector {scope!r}: {e}")
    out = []
    for r in roles:
        ctx = {"name": r.get("name"), "division": r.get("division"), "tier": r.get("tier"),
               "hand": r.get("hand"), "project": r.get("project")}
        if rres.selector_match(ast, ctx):
            out.append(r)
    return out


# 常见词 → 去噪,免得 consult 的相关度被"做/帮/一个/需要"这类词带飞。
_CONSULT_STOP = frozenset(
    "的 了 吗 和 与 或 一个 一下 帮 做 搞 弄 需要 想 要 谁 该 由 给 把 在 用 这 那 它 我 你 "
    "怎么 如何 是否 有没有 a an the to of for and or do does who can".split())


def _bigrams(text):
    """字符级 bigram 集合,**仅保留含 CJK 的 bigram** —— 中文没有空格分词,靠 bigram 重叠近似相关度;
    纯 ascii 的 2 字母重叠('pp'∈'support')是噪声,交给整词 substring 路径处理(乱码整词匹配不上 roster)。"""
    s = re.sub(r"\s+", "", (text or "").lower())
    return {s[i:i + 2] for i in range(len(s) - 1)
            if any("一" <= c <= "鿿" for c in s[i:i + 2])}


def _consult_intent(question):
    """Remove the routing-question wrapper before matching role descriptions.

    MCP callers commonly send ``这个任务该派给谁:实际任务``. Scoring the prefix makes
    generic orchestrator/consult profiles outrank the role that owns the actual work.
    Only strip when the left side clearly asks for routing, so ordinary colons inside a
    task remain meaningful.
    """
    q = (question or "").strip()
    match = re.match(r"^(.*?)([:：])(.*)$", q)
    left, separator, right = match.groups() if match else (q, "", "")
    if separator and right.strip() and re.search(r"派给|哪个角色|谁来|谁做|profile|角色名", left, re.I):
        return right.strip()
    return q


def consult(question, max_roles=6):
    """大脑提供决策信息(ADR 0020 咨询面,Zone 0 只读):给一句意图,返回
    ① 候选角色(roster 相关度排序)② 能力缺口提示(旧治理清单已移除)。
    **只读、不写、不落卡** —— 真要把活落成卡:你+Opus 在 CC 里拆好 → team_commit。
    纯文件/规则,不发 LLM(确定性、可离线自测);LLM 排序是上层 server 的可选增强。
    匹配:① 分词后逐词 substring 命中(英文/带空格友好)+ ② 字符 bigram 重叠(中文连写友好)。"""
    q = (question or "").strip()
    if not q:
        return {"error": "empty question"}
    roster = _load_roster()
    if not roster:
        return {"error": "roster 读不到(team/roster.yaml 未挂载?设 OC_TEAM_DIR)"}
    intent = _consult_intent(q)
    qbi = _bigrams(intent)
    words = [w for w in re.split(r"[\s,，。、:：;；/()()]+", intent.lower())
             if len(w) >= 2 and w not in _CONSULT_STOP]
    scored = []
    for x in roster:
        name = x.get("name")
        if not name:
            continue
        # ADR 0016:边界/职责已折进单一 description 字段(含 【交付物】/【不做】)
        hay = " ".join([str(x.get("name", "")), str(x.get("description", "")),
                        " ".join(x.get("skills", []) or []),
                        " ".join(x.get("toolsets", []) or [])]).lower()
        word_hits = sum(1 for w in words if w in hay)
        bi_overlap = len(qbi & _bigrams(hay))
        score = word_hits * 3 + bi_overlap          # 整词命中权重更高,bigram 兜底
        if score > 0:
            scored.append({"role": {"name": name, "division": x.get("division"),
                                    "hand": x.get("hand"),
                                    "description": x.get("description")},
                           "score": score})
    ranked = sorted(scored, key=lambda s: -s["score"])[:max_roles]
    recommended = [{**s["role"], "match_score": s["score"]} for s in ranked]
    return {
        "question": q,
        "recommended_roles": recommended,
        "gap": (None if recommended else
                "roster 里没有明显匹配的角色 —— 可能是能力缺口(super-team 蓝图待补)或换个说法再问"),
        "note": "只读决策信息(派给谁/有无缺口)。落卡=你+Opus 在 CC 拆好→team_commit。",
    }


# ── ADR 0007:统一 capability 投影 + 执行器(=座位;ADR 0014 卸"多脑 peer"框架)──────────

def _load_yaml(name):
    import yaml
    path = os.path.join(_team_dir(), name)
    try:
        with open(path, encoding="utf-8") as f:
            return yaml.safe_load(f) or {}
    except Exception:  # noqa: BLE001 — missing/invalid → empty, never crash
        return {}


def project_resource_candidates(project=None, hand="cc"):
    """本项目可装的资源候选(skill/mcp/plugin,带描述)—— 供 /team 咨询面挑装备,经 brain 返回
    (任何手都能查,不依赖本地 team/)。候选 = team/core/catalog.yaml(单一真相源,P4)里
    labels.project ∈ {未声明,'*',project} 且 labels.hand ∈ {未声明,'*',hand} 的资源,按 kind 分组。
    cli/toolset 不是手侧 toggle(ADR 0038),不列。手侧 Opus 据描述挑最小子集(只读,不 enable)。"""
    try:
        res = (_api().resources() or {}).get("resources") or []
    except Exception:  # noqa: BLE001
        try:
            res = _repo.capability_api().resources(_repo_root())
        except Exception:  # noqa: BLE001
            res = []
    if not res:
        return {"error": "capability catalog 读不到(team/ 未挂载?设 OC_TEAM_DIR)"}
    out = {"skill": [], "mcp": [], "cc-plugin": []}
    for r in res:
        if not isinstance(r, dict):
            continue
        labels = r.get("labels") or {}
        kind = labels.get("kind")            # ADR 0047:kind 真相源 = labels.kind
        if kind not in out:
            continue
        if labels.get("project") not in (None, "*", project):
            continue
        if labels.get("hand") not in (None, "*", hand):
            continue
        out[kind].append({"name": r.get("name"), "does": (r.get("description") or "").strip()})
    return {"project": project or "*", "hand": hand,
            "counts": {k: len(v) for k, v in out.items()}, "candidates": out}


def _load_tools():
    # ADR 0036 底座对称:tools registry 派生自 capability catalog(单一真相源),形状不变。
    try:
        return {"tools": _api().resolver.tools_view()}
    except Exception:  # noqa: BLE001 — 派生失败兜底空,never crash(同 _load_yaml 语义)
        return {}


def _load_engines():
    try:
        d = _api().hands()                                  # ADR 0055:hands.yaml 迁 core/,经门读(位置透明)
    except Exception:  # noqa: BLE001 — never crash(同 _load_yaml 语义)
        d = _load_yaml("core/hands.yaml") or _load_yaml("materialize/compile/hands.yaml")
    return d.get("hands", {}) if isinstance(d, dict) else {}


def _default_executor():
    """角色未显式设 hand 时落到的默认执行手 = roster `defaults.labels.hand`(currently claude-code)。
    ADR 0034:不再"取第一个 active 引擎"——Hermes 是一只显式声明的平级 Hand，
    不是缺省或无 Hand 时的隐式回落;默认手的真相源是 roster defaults。"""
    import yaml
    try:
        d = yaml.safe_load(open(os.path.join(_team_dir(), "core", "roster.yaml"), encoding="utf-8")) or {}
        h = ((d.get("defaults", {}) or {}).get("labels", {}) or {}).get("hand")
        if h:
            return h
    except Exception:  # noqa: BLE001
        pass
    return "claude-code"


def role_hand(role):
    """role → 真实归属手。

    `hermes` 与 `claude-code` / `codex` 一样是一只手，因此必须返回
    `hermes`，不能再用 `None` 偷渡成“Brain 原生角色”。历史声明 `hand:none`
    已无运行语义；若陈旧夹具仍出现它，就 fail closed 为无法路由。
    """
    r = next((x for x in _load_roster() if x.get("name") == role), None)
    if not r:
        return None
    h = r.get("hand")
    if not h or h == "none":
        return None
    return h


def role_placements(role):
    """Role 的有序执行放置：原生 ``labels.hand`` + 显式 fallback。

    原生层只从硬轴派生，避免在 ``execution`` 里复制第二份 truth。未知 Role、
    陈旧 Hand 或非法重复由 Team validator 拦；运行期仍做去重并 fail closed。
    """
    r = next((x for x in _load_roster() if x.get("name") == role), None)
    if not r:
        return []
    native = role_hand(role)
    if not native:
        return []
    execution = r.get("execution") if isinstance(r.get("execution"), dict) else {}
    ordered = [native]
    for hand in execution.get("fallback_hands") or []:
        value = str(hand or "").strip()
        if value and value not in ordered:
            ordered.append(value)
    return [
        {"hand": hand, "kind": "native" if index == 0 else "fallback",
         "priority": index}
        for index, hand in enumerate(ordered)
    ]


def external_executor(role):
    """Compatibility name for the Role's native Runner executor.

    Hermes now consumes the same Brain pull/lease plane as CC/Codex.  Resident
    lifecycle only produces work; it no longer excludes Hermes Roles here.
    """
    return role_hand(role)


def roles_for_hand(hand):
    """role names whose effective `role_hand` equals hand.

    这是纯归属查询；是否需要外部拉卡由 `external_executor` 单独回答。
    """
    return [x.get("name") for x in _load_roster()
            if x.get("name") and role_hand(x.get("name")) == hand]


def team_manifest():
    """ADR 0007 ②发现面:把 super-team 投影成机器可读清单(派生,非手写)。
    下游工具一插即发现:有哪些 role / 执行器(=座位,角色 hand 落于此)/ tool(invoke:tool,MCP)/ 治理。
    真相源 = roster+engines+tools。
    注(ADR 0014):"执行器=同级 peer 经 MCP-pull 自治拉卡 / 外部 A2A agent"框架已随 ADR 0009 转向作废;
    执行层真相 = 人驱动手经 bridge(ADR 0009/0010)。这里 executor 只是"座位",不是自治 peer。"""
    roles = _load_roster()
    th = _load_tools()
    engines = _load_engines()
    executors = [{"name": k, "kind": "hand",  # 兼容字段名 executors；值是真实 Hand，不暗示 dispatcher/bridge
                  "status": (e or {}).get("status"), "binary": (e or {}).get("binary"),
                  "routing": (e or {}).get("routing")}
                 for k, e in (engines or {}).items()]
    tools = [{"name": k, "kind": v.get("kind"),
                  "transport": v.get("transport"), "description": v.get("description")}
                 for k, v in (th.get("tools") or {}).items()]
    return {
        "super_team": {
            "roles": len(roles),
            "divisions": sorted({r.get("division") for r in roles if r.get("division")}),
            "default_executor": _default_executor(),
        },
        "roles": [{"name": r.get("name"), "division": r.get("division"),
                   "autonomy": r.get("autonomy"), "hand": r.get("hand"),
                   "description": r.get("description")} for r in roles],
        "executors": executors,                              # 兼容发现面：实际是 Hand 清单
        "tools": tools,                              # invoke:tool · MCP/CLI
        # 治理旧清单已退役,不再是 manifest 字段
        "acquire_via": "MCP:roster_query / team_manifest / memory_* / "
                       "kanban_* / my_work / report",
        "note": "派生投影(ADR 0007 ②);真相源 = team/core/{roster,hands,catalog}.yaml",
    }
