#!/usr/bin/env python3
"""validate_roster.py — team roster v2 的 as-code 一致性闸(ADR 0034 Phase 4)。

把"声明↔现实一致即编译失败"写成可跑的不变式(创始人反复踩的漂移类 bug → CI 拦死)。
漂移即非零退出。CI(.github/workflows/team-roster-validate.yml)在改 roster/scripts 时跑。

不变式:
  1. schema      —— roster.yaml 过 roster.schema.json
  2. selector 键 —— 每条 binding/inline 的 selector 只引用 axes ∪ 已用标签键 ∪ name
  3. 资源存在    —— give 的 skill ∈ skills/+capdesc · mcp ∈ tools.yaml(无悬空引用)
  4. card↔string 同源 —— 二者都从同一 descriptor.summary 派生(不可能两份真相)
  5. selector↔profile —— resolve_resources(role) == .gen 的 resources.json(若已生成)
  6. handoff↔hand —— handoff 集 == {role | labels.hand != none}
  7. Agent Card  —— 每张 card 具 A2A 必填(name/description/skills:list)

用法:python3 team/scripts/validate_roster.py [--regen]   # --regen 先跑 gen-profiles 再比 .gen
"""
import json
import os
import subprocess
import sys

import yaml

import roster_v2 as rv2

TEAM = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GEN = os.path.join(TEAM, ".gen")


def _known_skills():
    names = set()
    cap = (yaml.safe_load(open(os.path.join(TEAM, "capability-descriptions.yaml"), encoding="utf-8")) or {}).get("skills", {}) or {}
    names |= set(cap)
    sd = os.path.join(TEAM, "skills")
    if os.path.isdir(sd):
        for f in os.listdir(sd):
            if f.endswith(".md") and f != "README.md":
                names.add(f[:-3])
            elif os.path.isdir(os.path.join(sd, f)):
                names.add(f)
    return names


def _known_mcp():
    return set((yaml.safe_load(open(os.path.join(TEAM, "tools.yaml"), encoding="utf-8")) or {}).get("tools", {}) or {})


def main():
    roster = rv2.load_roster(os.path.join(TEAM, "roster.yaml"))
    roles = roster.get("roles", [])
    axes = set(roster.get("axes", []))
    errs, warns = [], []

    # 1. schema
    try:
        import jsonschema
        schema = json.load(open(os.path.join(TEAM, "schema", "roster.schema.json"), encoding="utf-8"))
        jsonschema.validate(roster, schema)
    except ImportError:
        warns.append("jsonschema 未装,跳过 schema 校验")
    except Exception as e:
        errs.append(f"[schema] roster 不过 schema:{str(e).splitlines()[0]}")

    # 标签键全集(出现在任一角色 labels 里的键)+ name + axes
    label_keys = set()
    for r in roles:
        label_keys |= set((r.get("labels") or {}).keys())
    label_keys |= set((roster.get("defaults", {}).get("labels") or {}).keys())
    allowed_keys = label_keys | axes | {"name"}

    # 2. selector 键合法
    for b in roster.get("bindings", []) or []:
        try:
            ast = rv2.parse_selector(b["select"])
            bad = rv2.selector_keys(ast) - allowed_keys
            if bad:
                errs.append(f"[selector] binding select {b['select']!r} 引用未知键 {sorted(bad)}")
        except Exception as e:
            errs.append(f"[selector] 解析失败 {b.get('select')!r}:{e}")

    # 3. 资源存在(no dangling)+ 4. card↔string 同源 + 7. Agent Card
    known_sk, known_mcp = _known_skills(), _known_mcp()
    def _refs(role):
        out = []
        for it in (role.get("bind") or []):
            out += rv2._as_refs(it)
        return out
    for b in roster.get("bindings", []) or []:
        for kind, name in rv2._as_refs(b["give"]):
            if kind == "skill" and name not in known_sk:
                errs.append(f"[资源] binding 给了不存在的 skill: {name}")
            if kind == "mcp" and name not in known_mcp:
                errs.append(f"[资源] binding 给了不存在的 mcp: {name}")
    for r in roles:
        n = r.get("name")
        for kind, name in _refs(r):
            if kind == "skill" and name not in known_sk:
                errs.append(f"[资源] {n}.bind 给了不存在的 skill: {name}")
            if kind == "mcp" and name not in known_mcp:
                errs.append(f"[资源] {n}.bind 给了不存在的 mcp: {name}")
        desc = r.get("descriptor", {}) or {}
        summary = (desc.get("summary") or "").strip()
        hstr = rv2.render_hermes_description(desc)
        card = rv2.render_agent_card(n, desc)
        if summary and summary not in hstr:
            errs.append(f"[同源] {n}:Hermes string 未含 summary(card↔string 漂移)")
        if card.get("description") != summary:
            errs.append(f"[同源] {n}:Agent Card.description != summary")
        if not (card.get("name") and isinstance(card.get("skills"), list)):
            errs.append(f"[A2A] {n}:Agent Card 缺 name/skills(A2A 必填)")

    # 5. selector↔profile(.gen resources.json 与 resolve 一致)
    if "--regen" in sys.argv:
        subprocess.run([sys.executable, os.path.join(TEAM, "scripts", "gen-profiles.py")],
                       capture_output=True, text=True)
    for r in roles:
        n = r.get("name")
        rj = os.path.join(GEN, "profiles", n, "resources.json")
        if os.path.isfile(rj):
            got = json.load(open(rj, encoding="utf-8"))
            want = rv2.resolve_resources(r, roster)
            for kind in ("skills", "mcp", "plugins", "toolsets"):
                gk = {"skills": "skill", "mcp": "mcp", "plugins": "plugin", "toolsets": "toolset"}[kind]
                if sorted(got.get(kind, [])) != want[gk]:
                    errs.append(f"[漂移] {n}.{kind}:resources.json={got.get(kind)} != resolve={want[gk]}(跑 gen-profiles)")

    # 6. handoff↔hand
    defaults = roster.get("defaults", {}) or {}
    handoff = {r["name"] for r in roles if rv2.effective_labels(r, defaults).get("hand") != "none"}
    expect = {r["name"] for r in roles if rv2.role_view(r, roster)["hand"] != "none"}
    if handoff != expect:
        errs.append(f"[handoff] 集合不一致:{handoff ^ expect}")

    # 别铺平软门(原 capability-scope.flat_expose_max,ADR 0034 移到这里按 role 算):
    # 单角色暴露的 tool(mcp+toolset)过多 = 拖累推理,warn 非 fail。
    FLAT_CAP = 12
    for r in roles:
        res = rv2.resolve_resources(r, roster)
        ntool = len(res["mcp"]) + len(res["toolset"])
        if ntool > FLAT_CAP:
            warns.append(f"[别铺平] {r.get('name')} 暴露 {ntool} 个 tool(mcp+toolset)> 软上限 {FLAT_CAP}")

    print("=== validate_roster(as-code 一致性闸)===")
    print(f"角色={len(roles)} · axes={sorted(axes)} · 已知 skill={len(known_sk)}/mcp={len(known_mcp)}")
    for w in warns:
        print("  ⚠", w)
    if errs:
        for e in errs:
            print("  ✗", e)
        print(f"FAIL: {len(errs)} 处漂移/错误")
        return 1
    print(f"✓ PASS:schema · selector 键 · 资源存在 · card↔string 同源 · selector↔profile · handoff↔hand · A2A 全过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
