#!/usr/bin/env python3
"""equip.py — `/team equip` 的推荐引擎:为某个任务推荐【该装哪些 skill/tool】。

装备面(面 B 的子功能,见 team/bridge/commands/team.md):**只动本地这只手的能力配置**,
不进看板 / 不碰 profile / 不做拆卡推理。候选 = roster v2 selector 解析出的资源并集,借 ① router LLM 挑最小子集。

两种作用域(候选池怎么圈):
  - **项目作用域**:本项目独占角色 + 全局共享角色 的 skill/tool 并集。
  - **组织树子树作用域**:选组织树某节点(用 `division ~ <path>`)→ 该节点 + 其所有子孙的资源并集。
    树活在 label 命名空间里(`division: engineering/backend`),`~` 选"节点及子孙",零父指针、任意深度。

用法:
  python3 team/team-ops/recommend/equip.py <project> <role|-> "<任务>"                # 项目作用域(角色派生 + 本项目 pin 资源)
  python3 team/team-ops/recommend/equip.py --scope "division ~ engineering" "<任务>"  # 组织树子树作用域
  python3 team/team-ops/recommend/equip.py --any "kind == skill and ..." "<任务>"     # ★逃生舱★:全注册表 selector(需写理由)
选定后真装(默认建议、绝不静默):projector.py --apply <project> [role] [--dest <项目目录>]。

注:能力图谱/推荐/team-consult SOUL 注入(原 advisor.py 的 build/advise/list/show + _inject_soul)
已退役(ADR 0035)—— 那条线 reinvent 了原生 kanban_decompose 路由、且会写 live SOUL.md(fork-risk);
团队咨询/推荐改由座舱 Opus 读 team_surface 直接做(/team <目标>)。
"""
import json
import os
import sys
import urllib.request

try:
    import yaml  # noqa: F401  (roster_resolver / _load 用)
except ImportError:
    sys.exit("需要 pyyaml:pip install pyyaml")

TEAM = os.path.dirname(os.path.abspath(__file__))      # 向上找 team/(深度无关:team-ops/recommend/ 下)
while os.path.basename(TEAM) != "team" and TEAM != os.path.dirname(TEAM):
    TEAM = os.path.dirname(TEAM)
sys.path.insert(0, TEAM)   # ADR 0055:走 materialize 公共门
from materialize import api  # noqa: E402
rres = api.resolver   # ADR 0034:项目作用域真相源(取代退役的 capability_scope)


def _load(*parts):
    p = os.path.join(TEAM, *parts)
    return (yaml.safe_load(open(p, encoding="utf-8")) or {}) if os.path.isfile(p) else {}


def _ask_brain(prompt, temperature=0.2):
    base = os.environ.get("OC_BRAIN_LLM_BASE_URL", "http://127.0.0.1:8317").rstrip("/")
    model = os.environ.get("OC_BRAIN_LLM_MODEL", "brain-model")
    key = os.environ.get("OC_BRAIN_LLM_API_KEY", "local-router-key")
    body = json.dumps({"model": model, "messages": [{"role": "user", "content": prompt}],
                       "temperature": temperature}).encode()
    req = urllib.request.Request(f"{base}/v1/chat/completions", data=body,
                                 headers={"Content-Type": "application/json",
                                          "Authorization": f"Bearer {key}"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)["choices"][0]["message"]["content"]


def _resolve_scope(roster, project, role, scope_select, any_select=None):
    """候选池。四种来源(ADR 0036 底座对称:角色派生 + 资源 label 派生 + 逃生舱):
    ① --any <资源selector>:★逃生舱★从【全资源注册表】select_resources 选(不限 roster);需写理由。
    ② 组织树子树:scope_select('division ~ engineering')→ scope_resources(节点+子孙)。
    ③ 项目作用域:project_resources(角色派生)∪ 本项目【独占 label】资源(labels.project==project,
       即创始人把某资源 pin 到本项目、即便无角色 bind 也浮出)。
    返回 (resolved{skills,tools}, scope_label)。"""
    if any_select:
        rs = rres.select_resources(any_select)
        sk = sorted(r["name"] for r in rs if r["kind"] == "skill")
        tl = sorted(r["name"] for r in rs if r["kind"] in ("mcp", "cli"))
        return {"skills": sk, "tools": tl}, f"--any '{any_select}'(全注册表逃生舱)"
    if scope_select:
        r = rres.scope_resources(roster, scope_select, role)
        return r, f"scope='{scope_select}'" + (f" role={role}" if role else "")
    r = rres.project_resources(roster, project, role)
    # 资源 label 派生:本项目独占(labels.project==project)资源,补进候选(角色没 bind 也浮出)
    pinned = [x for x in rres.load_resources().get("resources", [])
              if (x.get("labels") or {}).get("project") == project]
    skills = sorted(set(r["skills"]) | {x["name"] for x in pinned if x["kind"] == "skill"})
    tools = sorted(set(r["tools"]) | {x["name"] for x in pinned if x["kind"] in ("mcp", "cli")})
    return {"skills": skills, "tools": tools}, f"project={project} role={role or '-'}"


def cmd_equip(task, project=None, role=None, scope_select=None, any_select=None):
    # roster v2 selector 是单一真相源(旧 capability_scope 已退役,ADR 0034)。
    roster = rres.load_roster(os.path.join(TEAM, "core", "roster.yaml"))
    resolved, label = _resolve_scope(roster, project, role, scope_select, any_select)
    if any_select:
        print("# ⚠ --any 逃生舱:绕过 roster 作用域、从全注册表选。装前请写一行理由(防能力面无序膨胀)。")
    skdesc = rres.skill_descriptions()   # ADR 0036:统一资源注册表(取代 capability-descriptions.yaml）
    tools = rres.tools_view()            # ADR 0036:派生自 capability catalog(取代 tools.yaml）
    cands = ([f"[skill] {s}: {skdesc.get(s, '')}" for s in resolved["skills"]]
             + [f"[tool] {t}: {tools.get(t, {}).get('does', '')}" for t in resolved["tools"]])
    if not cands:
        print(f"本 scope({label})无候选能力。")
        return
    prompt = (
        f"你在给一只 L2 执行手装备能力({label})。\n"
        f"任务:{task}\n\n"
        "从下面【本 scope 内候选】挑做这件事**真正需要的最小子集**(宁少勿多 —— 装多了拖累推理/上下文)。\n"
        "只能从候选选,别发明候选外的。输出:`skills=[…] tools=[…]` + 每个一句理由 + 一句'不必装别的因为…'。\n\n"
        f"=== 本 scope 候选({len(cands)})===\n" + "\n".join(cands))
    print(f"# /team equip 推荐 · {label} · scope 候选 {len(cands)} 个\n")
    try:
        print(_ask_brain(prompt))
    except Exception as e:
        print(f"⚠ 调 ① router 失败({e})→ 降级:本 scope 候选清单(人工挑):\n")
        print("\n".join(cands))
    if not scope_select:
        print(f"\n# 选定后装(默认建议、不静默装):"
              f"python3 team/materialize/compile/projector.py --apply {project}"
              + (f" {role}" if role else ""))


def main():
    # 用法:
    #   equip.py <project> <role|-> <task...>            项目作用域(候选=本项目+全局共享角色资源并集)
    #   equip.py --scope "<selector>" <task...>          组织树子树作用域(候选=选中节点+所有子孙资源并集)
    #       例:equip.py --scope "division ~ engineering" "实现登录后端接口并写测试"
    av = sys.argv[1:]
    if av and av[0] == "--any":          # 逃生舱:equip.py --any "<资源selector>" <task...>
        if len(av) < 3:
            sys.exit(__doc__)
        cmd_equip(" ".join(av[2:]), any_select=av[1])
        return
    if av and av[0] == "--scope":
        if len(av) < 3:
            sys.exit(__doc__)
        cmd_equip(" ".join(av[2:]), scope_select=av[1])
        return
    if len(av) < 3:
        sys.exit(__doc__)
    role = None if av[1] == "-" else av[1]
    cmd_equip(" ".join(av[2:]), project=av[0], role=role)


if __name__ == "__main__":
    main()
