#!/usr/bin/env python3
"""capability_scope.py — 1.5 公民能力的作用域解析器(capability-projection 方案 Phase A)。

⚠️ SLIM / 半退役(ADR 0034):skill/tool 的【项目·角色作用域】已整体移交 roster v2 的 selector 绑定
   (labels.project + per-role bind),capability-scope.yaml 的 skills/tools 已空,resolve/in_scope 恒返全局。
   "别铺平"软门已移到 `validate_roster.py`(按 role 算)。本模块现仅剩:① expose 模式(direct/gateway,
   B 网关未落地)② skill/tool 名册访问器,**且仅为 `capability_projector.py`(DRAFT,待定去留)+ checkup
   的孤儿 skill 检查保留**。capability_projector 决策后(删/补 ruler),本模块可整删。

唯一真相源 = team/capability-scope.yaml(只列偏离默认的;未列 = 全局 direct)。
名字引用 tools.yaml(tool)/ skills/ + capability-descriptions.yaml(skill),不复制定义。

提供给 projector / advisor / checkup 复用:
  resolve(project, role=None) -> {"skills":[...], "tools":[...]}  # 该 scope 下应暴露的能力
  in_scope(kind, name, project, role=None) -> bool
  expose_of(name) -> "direct" | "gateway"
CLI:
  python3 capability_scope.py --selftest                 # 一致性 + 解析自测
  python3 capability_scope.py --resolve <project> [role] # 打印该 scope 解析结果(projector/advisor 用)
"""
import os, sys, json
import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
TEAM = os.path.dirname(HERE)
SCOPE_F = os.path.join(TEAM, "capability-scope.yaml")
TOOLS_F = os.path.join(TEAM, "tools.yaml")
SKILLS_DIR = os.path.join(TEAM, "skills")
CAPDESC_F = os.path.join(TEAM, "capability-descriptions.yaml")


def _load(path, default=None):
    if not os.path.isfile(path):
        return default if default is not None else {}
    return yaml.safe_load(open(path, encoding="utf-8")) or (default if default is not None else {})


def load_scope():
    return _load(SCOPE_F, {})


def all_tools():
    return sorted((_load(TOOLS_F, {}).get("tools", {}) or {}).keys())


def all_skills():
    names = set()
    cap = _load(CAPDESC_F, {}).get("skills", {}) or {}
    names |= set(cap.keys())
    if os.path.isdir(SKILLS_DIR):
        for f in os.listdir(SKILLS_DIR):
            if f.endswith(".md") and f != "README.md":
                names.add(f[:-3])
    return sorted(names)


def _norm(raw):
    """entry → {projects, roles};raw 可为 None(未列=全局)/ "*" / dict。"""
    if raw is None or raw == "*":
        return {"projects": "*", "roles": "*"}
    return {"projects": raw.get("projects", "*"), "roles": raw.get("roles", "*")}


def in_scope(kind, name, project, role=None, scope=None):
    """kind ∈ {'skill','tool'}。未列 = 全局。"""
    scope = scope or load_scope()
    table = scope.get(kind + "s", {}) or {}
    sc = _norm(table.get(name))
    proj_ok = sc["projects"] == "*" or (project is not None and project in sc["projects"])
    role_ok = sc["roles"] == "*" or (role is not None and role in sc["roles"])
    return proj_ok and role_ok


def expose_of(name, scope=None):
    scope = scope or load_scope()
    raw = (scope.get("tools", {}) or {}).get(name) or {}
    return raw.get("expose", (scope.get("defaults", {}) or {}).get("expose", "direct"))


def resolve(project, role=None, scope=None):
    scope = scope or load_scope()
    skills = [s for s in all_skills() if in_scope("skill", s, project, role, scope)]
    tools = [t for t in all_tools() if in_scope("tool", t, project, role, scope)]
    return {"skills": skills, "tools": tools}


def selftest():
    errs, warns = [], []
    scope = load_scope()
    sk, tl = set(all_skills()), set(all_tools())
    # 一致性不变量:列出的名字必须真实存在(防漂移)
    for name in (scope.get("skills", {}) or {}):
        if name not in sk:
            errs.append(f"capability-scope.skills 列了不存在的 skill: {name}")
    for name in (scope.get("tools", {}) or {}):
        if name not in tl:
            errs.append(f"capability-scope.tools 列了不存在的 tool: {name}")
    # scope 形状
    for kind in ("skills", "tools"):
        for name, raw in (scope.get(kind, {}) or {}).items():
            if raw in (None, "*"):
                continue
            if not isinstance(raw, dict):
                errs.append(f"{kind}.{name} scope 应为 dict 或 '*',得到 {type(raw).__name__}")
                continue
            for k in ("projects", "roles"):
                if k in raw and not isinstance(raw[k], list):
                    errs.append(f"{kind}.{name}.{k} 应为 list,得到 {type(raw[k]).__name__}")
    # 解析行为自测(用本仓真实数据)
    # ADR 0034:skill 的项目/角色限定已移交 roster v2(labels.project + per-role bind),
    # 故 capability-scope 层不再限定 skill → 全部全局(in_scope=True everywhere)。
    cases = [
        ("notebook-manager", None, "skill", "notebook-gardening", True),
        ("idea-factory", None, "skill", "notebook-gardening", True),    # roster 接管限定,scope 层全局
        ("any-proj", "agent-ops", "skill", "team-ops-lifecycle", True),
        ("any-proj", None, "skill", "team-ops-lifecycle", True),        # roster 接管限定,scope 层全局
        ("any-proj", None, "skill", "writing-plans", True),       # 未列=全局
        ("any-proj", None, "tool", "playwright", True),           # 未列=全局
    ]
    for proj, role, kind, name, want in cases:
        got = in_scope(kind, name, proj, role, scope)
        if got != want:
            errs.append(f"解析错: in_scope({kind},{name},proj={proj},role={role})={got} 期望 {want}")
    # 别铺平软门(警告非失败):每个出现过的 project 的全局+项目级 tool 数
    cap = (scope.get("defaults", {}) or {}).get("flat_expose_max", 12)
    projects = set()
    for kind in ("skills", "tools"):
        for raw in (scope.get(kind, {}) or {}).values():
            if isinstance(raw, dict):
                projects |= set(raw.get("projects", []) or [])
    for p in sorted(projects) or ["<global>"]:
        n = len(resolve(p if p != "<global>" else None, None, scope)["tools"])
        if n > cap:
            warns.append(f"scope '{p}' 暴露 {n} 个 tool > 软上限 {cap}(别铺平)")
    print("=== capability_scope selftest ===")
    print(f"skills={len(sk)} tools={len(tl)} · scope 偏离项: skills={len(scope.get('skills',{}) or {})} tools={len(scope.get('tools',{}) or {})}")
    for w in warns:
        print("  ⚠", w)
    if errs:
        for e in errs:
            print("  ✗", e)
        print(f"FAIL: {len(errs)} 错")
        return 1
    print(f"✓ PASS({len(cases)} 解析用例 + 一致性不变量全过)")
    return 0


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    if "--resolve" in sys.argv:
        i = sys.argv.index("--resolve")
        proj = sys.argv[i + 1] if len(sys.argv) > i + 1 else None
        role = sys.argv[i + 2] if len(sys.argv) > i + 2 else None
        print(json.dumps(resolve(proj, role), ensure_ascii=False, indent=2))
        sys.exit(0)
    print(__doc__)
