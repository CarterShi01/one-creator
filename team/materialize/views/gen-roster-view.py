#!/usr/bin/env python3
"""生成 webui Team tab 用的 v1 扁平 roster 视图(ADR 0034)。

webui 的 static/team.js 在客户端解析 roster 并直读 v1 扁平字段
(r.division / r.hand / r.does / r.skills / r.mcp / r.plugins / r.toolsets / r.is_orchestrator)。
# 注:tier/autonomy 已随 core 简化移除(Step3a 删 tier/autonomy/tenant),v1 视图与 team.js 都不再带。
v2 roster 把这些挪进了 labels / descriptor / bind,team.js 直读全是 undefined → 组织树塌成
一个 `undefined` division。role_view()(roster_resolver.py)是 v2→v1 形状的唯一真相源(它持有
selector 绑定引擎:组级继承 + 就近覆盖)。这里在 gen 时跑它(Python 才有 v2 绑定引擎),
产出 team/.gen/roster.v1.json,由 webui 后端 team_routes.py 直接发给前端 → webui 永远
不在 JS 里复刻 v2 绑定逻辑(避免声明↔现实漂移)。

跟 brain-mcp/team_tools.py 的 _load_roster 同源:两边都经 role_view,座舱(MCP)与
webui(HTTP)看到的是同一份解析结果。
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TEAM = HERE                                            # 向上找 team/(深度无关)
while os.path.basename(TEAM) != "team" and TEAM != os.path.dirname(TEAM):
    TEAM = os.path.dirname(TEAM)
for _s in ("resolve", "assemble", "render"):
    sys.path.insert(0, os.path.join(TEAM, "materialize", _s))
import roster_resolver as rres  # noqa: E402
import yaml  # noqa: E402


def build(roster):
    roles = roster.get("roles", []) or []
    views = []
    for r in roles:
        if not (isinstance(r, dict) and r.get("name")):
            continue
        v = rres.role_view(r, roster)
        v["does"] = v.get("description", "")  # team.js 表格列读 r.does
        views.append(v)
    # defaults 留空:每个角色的 plugins/skills 已 role_view 完全解析(含继承),
    # team.js 的 _teamPluginsFor 读 defaults.plugins/division_plugins → 空 → 只用已解析的 r.plugins。
    return {"team": roster.get("team", "team"), "defaults": {}, "roles": views}


def main():
    roster = yaml.safe_load(open(os.path.join(TEAM, "core", "roster.yaml"), encoding="utf-8")) or {}
    out = build(roster)
    gen_dir = os.path.join(TEAM, ".gen")
    os.makedirs(gen_dir, exist_ok=True)
    path = os.path.join(gen_dir, "roster.v1.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print(f"✓ wrote {os.path.relpath(path, TEAM)} — {len(out['roles'])} roles (v1-flat via role_view)")


if __name__ == "__main__":
    main()
