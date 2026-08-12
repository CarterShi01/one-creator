#!/usr/bin/env python3
"""The recommendation engine behind `/team equip`: which skills/tools a task should
have equipped.

The equipment surface changes only this local hand's capability configuration — it
never touches the board, a profile, or card decomposition. Candidates are the
resource union a roster selector resolves, from which an LLM router picks the
minimal subset.

Two scopes for the candidate pool:
  - project scope: the union of the project's exclusive roles' and globally shared
    roles' skills/tools
  - org-tree subtree scope: select a node (`division ~ <path>`) and take that
    node's and its descendants' resource union

Usage:
  python3 team/team-ops/recommend/equip.py <project> <role|-> "<task>"
  python3 team/team-ops/recommend/equip.py --scope "division ~ engineering" "<task>"
  python3 team/team-ops/recommend/equip.py --any "kind == skill and ..." "<task>"

Real installation after selection (always a suggestion, never silent):
projector.py --apply <project> [role] [--dest <workdir>].
"""
import json
import os
import sys
import urllib.request

try:
    import yaml  # noqa: F401  used by roster_resolver / _load
except ImportError:
    sys.exit("需要 pyyaml:pip install pyyaml")

TEAM = os.path.dirname(os.path.abspath(__file__))      # walk up to team/, depth-independent
while os.path.basename(TEAM) != "team" and TEAM != os.path.dirname(TEAM):
    TEAM = os.path.dirname(TEAM)
sys.path.insert(0, TEAM)   # through materialize's public gate
from materialize import api  # noqa: E402
rres = api.resolver   # the project-scope truth source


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
    """The candidate pool, from one of several sources:
    ① --any <resource selector>: an escape hatch that selects from the full
       resource registry, unbounded by the roster; needs a written reason
    ② org-tree subtree: select a node → the node's and its descendants' resources
    ③ project scope: the role-derived union plus this project's exclusive
       resources — those the founder pinned to this project even without a role
       binding them
    Returns (resolved{skills,tools}, scope_label)."""
    if any_select:
        rs = rres.select_resources(any_select)
        sk = sorted(r["name"] for r in rs if r["kind"] == "skill")
        tl = sorted(r["name"] for r in rs if r["kind"] in ("mcp", "cli"))
        return {"skills": sk, "tools": tl}, f"--any '{any_select}'(全注册表逃生舱)"
    if scope_select:
        r = rres.scope_resources(roster, scope_select, role)
        return r, f"scope='{scope_select}'" + (f" role={role}" if role else "")
    r = rres.project_resources(roster, project, role)
    # add the project's exclusive resources, surfaced even without a role binding
    pinned = [x for x in rres.load_resources().get("resources", [])
              if (x.get("labels") or {}).get("project") == project]
    skills = sorted(set(r["skills"]) | {x["name"] for x in pinned if x["kind"] == "skill"})
    tools = sorted(set(r["tools"]) | {x["name"] for x in pinned if x["kind"] in ("mcp", "cli")})
    return {"skills": skills, "tools": tools}, f"project={project} role={role or '-'}"


def cmd_equip(task, project=None, role=None, scope_select=None, any_select=None):
    # the roster selector is the single source of truth
    roster = rres.load_roster(os.path.join(TEAM, "core", "roster.yaml"))
    resolved, label = _resolve_scope(roster, project, role, scope_select, any_select)
    if any_select:
        print("# ⚠ --any 逃生舱:绕过 roster 作用域、从全注册表选。装前请写一行理由(防能力面无序膨胀)。")
    skdesc = rres.skill_descriptions()   # from the unified resource registry
    tools = rres.tools_view()            # derived from the capability catalog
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
    # Usage:
    #   equip.py <project> <role|-> <task...>            project scope
    #   equip.py --scope "<selector>" <task...>          org-tree subtree scope
    av = sys.argv[1:]
    if av and av[0] == "--any":          # the escape hatch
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
