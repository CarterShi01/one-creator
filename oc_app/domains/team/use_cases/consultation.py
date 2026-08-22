"""Pure Team consultation projections over the roster/catalog authorities."""

from __future__ import annotations

import re

from .queries import resources, roster_views, scoped_roster


PLAN_CONTRACT = {
    "shape": "subtasks=[{title, body?, assignee?, depends_on?}]  # depends_on 是**本列表内的 0-based 下标**",
    "hard": ["assignee 必须是 roster 里的真角色名，否则落图前校验会整批拒绝;拿不准就**留空**,别猜一个名字。", "title 不能为空。", "depends_on 只能是本列表内的合法下标,不能越界、不能指向自己。", "依赖不能成环 —— 环里的卡永远不会 ready(**不报错,只是永远不动**)。"],
    "checked": "以上四条**落卡前会被逐条校验并一次全报**(带 index 与字段),不会静默丢弃 —— 所以一次往返就能全改完,不用来回试。",
    "granularity": "一张卡 = 一个执行者能独立完成并交接的单元。太大 → 领了做不完、交接失真;太小 → DAG 噪声、每张卡的上下文开销吃掉收益。**拿不准就往大拆一档**,卡内可以再分步,但跨卡的每一条边都是一次真实的交接成本。",
    "title_matters": "title 要具体到**能一眼看出这张卡在干什么** —— 下游卡的上下文编译按 title 判相关性,含糊的 title(如「处理一下座舱」)会让编译器判不出该继承什么。",
}


def project_roster(repository, project: str | None = None) -> list[dict]:
    rows = roster_views(repository)
    if not project:
        return rows
    return [row for row in rows if str(row.get("project") or "*").strip() in {"", "*", project}]


def project_scope_roster(repository, project: str | None = None, scope: str | None = None) -> list[dict]:
    rows = project_roster(repository, project)
    if not scope:
        return rows
    wanted = {row["name"] for row in scoped_roster(repository, scope)}
    return [row for row in rows if row["name"] in wanted]


def routing_surface(repository, project: str | None = None, scope: str | None = None) -> dict:
    roster = [{"name": row["name"], "description": row["description"] or f"(no description; profile named {row['name']!r})", "has_description": bool(row["description"])} for row in project_scope_roster(repository, project, scope)]
    return {"available": True, "roster": roster, "plan_contract": PLAN_CONTRACT,
            "note": "路由面 = roster 描述(ADR 0016 owns 退役 / 0033 去私有 prompt 耦合):CC 读描述用 Opus 自路由。拆卡形状与硬约束见 plan_contract(S2:规则事前告知,不靠撞墙学)。"}


def resource_candidates(repository, project: str | None = None, hand: str = "cc") -> dict:
    grouped = {"skill": [], "mcp": [], "cc-plugin": []}
    for row in resources(repository, project, hand):
        kind = row.get("kind")
        if kind in grouped:
            grouped[kind].append({"name": row.get("name"), "does": str(row.get("description") or "").strip()})
    return {"project": project or "*", "hand": hand, "counts": {kind: len(rows) for kind, rows in grouped.items()}, "candidates": grouped}


def roster_query(repository, *, role: str | None = None, capability: str | None = None, division: str | None = None, tier: str | None = None) -> dict:
    """The ordinary (non-manifest, non-consult) `team_roster` projection."""

    rows = roster_views(repository)
    if not rows:
        return {"error": "roster 读不到(team/roster.yaml 未挂载?设 OC_TEAM_DIR)"}
    if role:
        return next((row for row in rows if row["name"] == role), {"error": f"unknown role {role}"})
    needle, out = (capability or "").lower(), []
    for row in rows:
        if division and row.get("division") != division:
            continue
        if tier and row.get("tier") != tier:
            continue
        haystack = " ".join([str(row.get("description") or ""), " ".join(row.get("skills") or []), " ".join(row.get("toolsets") or [])]).lower()
        if needle and needle not in haystack:
            continue
        out.append({"name": row["name"], "division": row.get("division"), "hand": row.get("hand"), "description": row.get("description")})
    return {"count": len(out), "roles": out}


def manifest(repository) -> dict:
    """Machine-readable Team discovery projection, derived from all three YAML authorities."""

    roster, catalog, hands = roster_views(repository), repository.catalog(), repository.hands().get("hands") or {}
    tools = {}
    for raw in resources(repository):
        if raw.get("kind") != "mcp":
            continue
        labels, metadata = raw.get("labels") or {}, raw.get("metadata") or {}
        entry = {"kind": (labels.get("tags") or [raw.get("kind")])[0]}
        for key in ("transport", "endpoint", "identity"):
            if key in raw:
                entry[key] = raw[key]
        entry["does"] = raw.get("description") or ""
        if metadata.get("note"):
            entry["note"] = metadata["note"]
        tools[raw["name"]] = entry
    executors = [{"name": name, "kind": "hand", "status": (value or {}).get("status"), "binary": (value or {}).get("binary"), "routing": (value or {}).get("routing")} for name, value in hands.items()]
    default = ((repository.roster().get("defaults") or {}).get("labels") or {}).get("hand") or "claude-code"
    return {"super_team": {"roles": len(roster), "divisions": sorted({row.get("division") for row in roster if row.get("division")}), "default_executor": default},
            "roles": [{"name": row.get("name"), "division": row.get("division"), "autonomy": row.get("autonomy"), "hand": row.get("hand"), "description": row.get("description")} for row in roster],
            "executors": executors,
            # The historical manifest projects `tools_view()` directly, whose
            # legacy field is `does`; its `description` slot is therefore
            # intentionally null and changing it would alter the wire contract.
            "tools": [{"name": name, "kind": value.get("kind"), "transport": value.get("transport"), "description": value.get("description")} for name, value in tools.items()],
            "acquire_via": "MCP:roster_query / team_manifest / memory_* / kanban_* / my_work / report",
            "note": "派生投影(ADR 0007 ②);真相源 = team/core/{roster,hands,catalog}.yaml"}


_STOP = frozenset("的 了 吗 和 与 或 一个 一下 帮 做 搞 弄 需要 想 要 谁 该 由 给 把 在 用 这 那 它 我 你 怎么 如何 是否 有没有 a an the to of for and or do does who can".split())


def consult(repository, question: str, max_roles: int = 6) -> dict:
    question = str(question or "").strip()
    if not question:
        return {"error": "empty question"}
    rows = roster_views(repository)
    if not rows:
        return {"error": "roster 读不到(team/roster.yaml 未挂载?设 OC_TEAM_DIR)"}
    intent = _consult_intent(question)
    bigrams = _bigrams(intent)
    words = [word for word in re.split(r"[\s,，。、:：;；/()()]+", intent.lower()) if len(word) >= 2 and word not in _STOP]
    scored = []
    for row in rows:
        haystack = " ".join([str(row.get("name") or ""), str(row.get("description") or ""), " ".join(row.get("skills") or []), " ".join(row.get("toolsets") or [])]).lower()
        score = sum(word in haystack for word in words) * 3 + len(bigrams & _bigrams(haystack))
        if score:
            scored.append({"role": {"name": row["name"], "division": row.get("division"), "hand": row.get("hand"), "description": row.get("description")}, "score": score})
    recommended = [{**item["role"], "match_score": item["score"]} for item in sorted(scored, key=lambda item: -item["score"])[:max_roles]]
    return {"question": question, "recommended_roles": recommended,
            "gap": None if recommended else "roster 里没有明显匹配的角色 —— 可能是能力缺口(super-team 蓝图待补)或换个说法再问",
            "note": "只读决策信息(派给谁/有无缺口)。落卡=你+Opus 在 CC 拆好→team_commit。"}


def _bigrams(text: str) -> set[str]:
    value = re.sub(r"\s+", "", text.lower())
    return {value[index:index + 2] for index in range(len(value) - 1) if any("一" <= char <= "鿿" for char in value[index:index + 2])}


def _consult_intent(question: str) -> str:
    match = re.match(r"^(.*?)([:：])(.*)$", question)
    left, separator, right = match.groups() if match else (question, "", "")
    if separator and right.strip() and re.search(r"派给|哪个角色|谁来|谁做|profile|角色名", left, re.I):
        return right.strip()
    return question


__all__ = ["PLAN_CONTRACT", "consult", "manifest", "project_roster", "project_scope_roster", "resource_candidates", "roster_query", "routing_surface"]
