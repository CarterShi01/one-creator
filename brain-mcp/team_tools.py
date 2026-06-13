"""brain-mcp · team tools — OC's org/governance layer (team/), exposed to CC (slice 4).

team/ is OC-brain knowledge about HOW you organize work (跨项目、跟你走;ADR 0005):
who can do what (roster), and the 7 permanent HITL hard gates (governance). CC is a
hand that CONSUMES this — before acting it asks "派给谁 / 该不该停" — it doesn't own it.

Zone 0: reads team/roster.yaml + gate rules. NO model call. `governance_check` is
RULE-BASED (deterministic, coarse) — a safety NET that COMPLEMENTS CC's own judgment,
never replaces it. Hard gates are always "permanent human": CC must block & ask the
founder (ADR 0002 七硬门), regardless of what this heuristic returns.
"""
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))


def _team_dir():
    return os.path.abspath(os.path.expanduser(
        os.environ.get("OC_TEAM_DIR", os.path.join(HERE, "..", "team"))))


def _load_roster():
    import yaml
    path = os.path.join(_team_dir(), "roster.yaml")
    try:
        with open(path, encoding="utf-8") as f:
            d = yaml.safe_load(f)
    except Exception:  # noqa: BLE001 — missing/invalid roster → empty, never crash
        return []
    return d.get("roles", []) if isinstance(d, dict) else (d or [])


def roster_query(role=None, capability=None, division=None, tier=None):
    """Query the roster (23 roles × 11 div). role=exact name → full record; else filter
    by capability (keyword over does/skills/toolsets) / division / tier; None = list all."""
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
            hay = " ".join([str(x.get("does", "")),
                            " ".join(x.get("skills", []) or []),
                            " ".join(x.get("toolsets", []) or [])]).lower()
            if cap not in hay:
                continue
        out.append({"name": x.get("name"), "division": x.get("division"),
                    "autonomy": x.get("autonomy"), "hand": x.get("hand"),
                    "does": x.get("does"),
                    "owns": x.get("owns", []),          # ADR 0012:独占交付物(边界)
                    "does_not": x.get("does_not", [])})  # 交接边界/非目标
    return {"count": len(out), "roles": out}


def roster_role_names():
    """Just the role names from the roster (a plain accessor; routing/orchestration is Hermes's)."""
    return [x.get("name") for x in _load_roster() if x.get("name")]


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


def consult(question, max_roles=6):
    """大脑提供决策信息(ADR 0017 咨询面,Zone 0 只读):给一句意图,返回
    ① 候选角色(roster 相关度排序)② 是否撞 7 硬门 ③ 能力缺口提示。
    **只读、不写、不落卡** —— 真要把活落成卡走 plan_request→plan_commit。
    纯文件/规则,不发 LLM(确定性、可离线自测);LLM 排序是上层 server 的可选增强。
    匹配:① 分词后逐词 substring 命中(英文/带空格友好)+ ② 字符 bigram 重叠(中文连写友好)。"""
    q = (question or "").strip()
    if not q:
        return {"error": "empty question"}
    roster = _load_roster()
    if not roster:
        return {"error": "roster 读不到(team/roster.yaml 未挂载?设 OC_TEAM_DIR)"}
    qbi = _bigrams(q)
    words = [w for w in re.split(r"[\s,，。、:：;；/()()]+", q.lower())
             if len(w) >= 2 and w not in _CONSULT_STOP]
    scored = []
    for x in roster:
        name = x.get("name")
        if not name:
            continue
        hay = " ".join([str(x.get("name", "")), str(x.get("does", "")),
                        " ".join(x.get("skills", []) or []),
                        " ".join(x.get("toolsets", []) or []),
                        " ".join(x.get("owns", []) or [])]).lower()
        word_hits = sum(1 for w in words if w in hay)
        bi_overlap = len(qbi & _bigrams(hay))
        score = word_hits * 3 + bi_overlap          # 整词命中权重更高,bigram 兜底
        if score > 0:
            scored.append({"role": {"name": name, "division": x.get("division"),
                                    "hand": x.get("hand"), "does": x.get("does"),
                                    "owns": x.get("owns", [])},
                           "score": score})
    ranked = sorted(scored, key=lambda s: -s["score"])[:max_roles]
    recommended = [{**s["role"], "match_score": s["score"]} for s in ranked]
    return {
        "question": q,
        "recommended_roles": recommended,
        "gate_risk": governance_check(q),
        "gap": (None if recommended else
                "roster 里没有明显匹配的角色 —— 可能是能力缺口(super-team 蓝图待补)或换个说法再问"),
        "note": "只读决策信息(派给谁/撞不撞门/有无缺口)。落卡=plan_request 出草案→你审→plan_commit。",
    }


# The 7 permanent HITL hard gates (docs/hitl-governance.md). Coarse rule patterns.
HARD_GATES = [
    ("merge/push-主干", r"merge|合并|push|推送|推到\s*(主干|main|master)|上主干"),
    ("删数据/不可逆迁移", r"删除|drop\s+table|truncate|rm\s+-rf|destructive|不可逆|清库|删库"),
    ("花钱", r"付款|下单|支付|购买|spend|charge|invoice|订阅|充值|转账|报销"),
    ("对外发送", r"发邮件|发布|publish|对外发送|群发|私信|发给\s*(客户|用户|外部)|send.*(email|message)"),
    ("改凭证/密钥/权限", r"凭证|密钥|secret|api[_\s-]?key|\btoken\b|密码|password|权限|credential"),
    ("民族语言/法务合规", r"法务|合规|legal|compliance|民族语言|蒙文.*(发布|对外)|隐私政策|条款"),
    ("改运行栈/上线", r"部署|deploy|上线|重启\s*(服务|容器)|docker\s*compose|改\s*(生产|运行栈|stack|prod)"),
]


def governance_check(action):
    """Does ACTION trip any of the 7 permanent HITL hard gates? Rule-based (Zone 0,
    coarse) — complements CC's judgment. Returns {action, gates, blocked, policy}.
    Hard gate → permanent human: CC MUST kanban_block & ask the founder."""
    a = (action or "").strip()
    if not a:
        return {"error": "empty action"}
    low = a.lower()
    hit = [{"gate": g, "matched": m.group(0)}
           for g, pat in HARD_GATES if (m := re.search(pat, low))]
    return {
        "action": a, "gates": hit, "blocked": bool(hit),
        "policy": ("撞硬门=永久人工:CC 必须 kanban_block 这张卡并交回创始人 YES/NO,"
                   "绝不自动执行(ADR 0002 七硬门)。" if hit else
                   "未撞硬门:按角色 autonomy + 你的判断推进;拿不准仍 block。"),
        "note": "规则匹配是粗筛、会漏/会误,不替代你的判断;执行处的真门仍以 HITL 为准。",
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


def _load_toolhands():
    return _load_yaml("catalog/toolhands.yaml")   # ADR 0015:菜单移入 catalog/


def _load_engines():
    d = _load_yaml("catalog/engines.yaml")         # ADR 0015:菜单移入 catalog/
    return d.get("engines", {}) if isinstance(d, dict) else {}


def _default_executor():
    """The active agent-engine — unset roster.hand defaults to it (currently claude-code)."""
    for name, e in _load_engines().items():
        if (e or {}).get("status") == "active":
            return name
    return "claude-code"


def role_executor(role):
    """role → its executor engine(=座位). roster.hand:'none'→orchestrator(无执行器,None);未设→默认
    活跃引擎(claude-code);显式(codex)→该引擎。即'role.hand=这张卡坐哪张椅子',bridge 据此路由(ADR 0014)。"""
    r = next((x for x in _load_roster() if x.get("name") == role), None)
    if not r:
        return None
    h = r.get("hand")
    if h == "none":
        return None
    return h or _default_executor()


def roles_for_executor(executor):
    """role names whose EFFECTIVE executor == executor(未设 hand 算默认引擎)。执行器据此拉自己的活。"""
    out = []
    for x in _load_roster():
        h, name = x.get("hand"), x.get("name")
        if h == "none" or not name:
            continue
        if (h or _default_executor()) == executor:
            out.append(name)
    return out


def team_manifest():
    """ADR 0007 ②发现面:把 super-team 投影成机器可读清单(派生,非手写)。
    下游工具一插即发现:有哪些 role / 执行器(=座位,角色 hand 落于此)/ tool-hand(invoke:tool,MCP)/ 治理。
    真相源 = roster+engines+toolhands。
    注(ADR 0014):"执行器=同级 peer 经 MCP-pull 自治拉卡 / 外部 A2A agent"框架已随 ADR 0009 转向作废;
    执行层真相 = 人驱动手经 bridge(ADR 0009/0010)。这里 executor 只是"座位",不是自治 peer。"""
    roles = _load_roster()
    th = _load_toolhands()
    engines = _load_engines()
    executors = [{"name": k, "kind": "seat",  # 座位:角色 hand 落于此,人驱动经 bridge 执行(ADR 0009/0010)
                  "status": (e or {}).get("status"), "binary": (e or {}).get("binary"),
                  "routing": (e or {}).get("routing")}
                 for k, e in (engines or {}).items()]
    toolhands = [{"name": k, "invoke": v.get("invoke", "tool"), "kind": v.get("kind"),
                  "transport": v.get("transport"), "targets": v.get("targets"),
                  "does": v.get("does")}
                 for k, v in (th.get("toolhands") or {}).items()]
    return {
        "super_team": {
            "roles": len(roles),
            "divisions": sorted({r.get("division") for r in roles if r.get("division")}),
            "default_executor": _default_executor(),
        },
        "roles": [{"name": r.get("name"), "division": r.get("division"),
                   "autonomy": r.get("autonomy"), "hand": r.get("hand"),
                   "does": r.get("does")} for r in roles],
        "executors": executors,                              # 座位:角色 hand 落于此,人驱动经 bridge
        "toolhands": toolhands,                              # invoke:tool · MCP/CLI
        "governance": {"hard_gates": [g for g, _ in HARD_GATES],
                       "policy": "撞硬门=永久人工(ADR 0002 七硬门)"},
        "acquire_via": "MCP:roster_query / team_manifest / governance_check / memory_* / "
                       "kanban_* / my_work / report",
        "note": "派生投影(ADR 0007 ②);真相源 = team/{roster,engines,toolhands}.yaml",
    }
