#!/usr/bin/env python3
"""equip.py — `/team equip` 的推荐引擎:为某个任务推荐【该装哪些 skill/tool】。

装备面(面 B 的子功能,见 team/bridge/commands/team.md):**只动本地这只手的能力配置**,
不进看板 / 不碰 profile / 不做拆卡推理。候选 = 本项目作用域(roster v2 selector 解析出的
全局共享角色 + 本项目独占角色 的 skill/tool 并集),借 ① router LLM 从候选里挑最小子集。

用法:
  python3 team/scripts/equip.py <project> <role|-> "<任务>"
选定后真装(默认建议、绝不静默):capability_projector.py --apply <project> [role]。

注:能力图谱/推荐/chief-consultant SOUL 注入(原 advisor.py 的 build/advise/list/show + _inject_soul)
已退役(ADR 0035)—— 那条线 reinvent 了原生 kanban_decompose 路由、且会写 live SOUL.md(fork-risk);
团队咨询/推荐改由座舱 Opus 读 team_surface 直接做(/team <目标>)。
"""
import json
import os
import sys
import urllib.request

try:
    import yaml  # noqa: F401  (roster_v2 / _load 用)
except ImportError:
    sys.exit("需要 pyyaml:pip install pyyaml")

import roster_v2 as rv2   # ADR 0034:项目作用域真相源(取代退役的 capability_scope)

TEAM = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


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


def cmd_equip(task, project, role=None):
    # 项目作用域候选 = roster v2 selector 已解析的 {skills, tools} 并集(同时含全局共享 + 本项目独占角色)。
    # 旧的 capability_scope.resolve(SLIM 后恒返全局,过滤已搬到 roster selector)已退役,见 ADR 0034。
    roster = rv2.load_roster(os.path.join(TEAM, "roster.yaml"))
    resolved = rv2.project_resources(roster, project, role)
    skdesc = (_load("capability-descriptions.yaml").get("skills", {}) or {})
    tools = (_load("tools.yaml").get("tools", {}) or {})
    cands = ([f"[skill] {s}: {skdesc.get(s, '')}" for s in resolved["skills"]]
             + [f"[tool] {t}: {tools.get(t, {}).get('does', '')}" for t in resolved["tools"]])
    if not cands:
        print(f"本 scope(project={project}, role={role or '-'})无候选能力。")
        return
    prompt = (
        f"你在给一只 L2 执行手装备能力(project={project}, role={role or '-'})。\n"
        f"任务:{task}\n\n"
        "从下面【本 scope 内候选】挑做这件事**真正需要的最小子集**(宁少勿多 —— 装多了拖累推理/上下文)。\n"
        "只能从候选选,别发明候选外的。输出:`skills=[…] tools=[…]` + 每个一句理由 + 一句'不必装别的因为…'。\n\n"
        f"=== 本 scope 候选({len(cands)})===\n" + "\n".join(cands))
    print(f"# /team equip 推荐 · project={project} role={role or '-'} · scope 候选 {len(cands)} 个\n")
    try:
        print(_ask_brain(prompt))
    except Exception as e:
        print(f"⚠ 调 ① router 失败({e})→ 降级:本 scope 候选清单(人工挑):\n")
        print("\n".join(cands))
    print(f"\n# 选定后装(默认建议、不静默装):"
          f"python3 team/scripts/capability_projector.py --apply {project}"
          + (f" {role}" if role else ""))


def main():
    # equip.py <project> <role|-> <task...>
    if len(sys.argv) < 4:
        sys.exit(__doc__)
    proj = sys.argv[1]
    role = None if sys.argv[2] == "-" else sys.argv[2]
    cmd_equip(" ".join(sys.argv[3:]), proj, role)


if __name__ == "__main__":
    main()
