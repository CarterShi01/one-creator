#!/usr/bin/env python3
"""Orchestration-block validator: the tasks[] structure inside SKILL.md vs roster/catalog refs.

ADR 0116 retired ``workflows/``; process knowledge now lives in an orchestration block inside
SKILL.md.  The "reference drift turns CI red" governance that ``workflow.py validate`` used to
provide has to move with it -- otherwise the governance chain degrades into prose.

Machine-readable convention (team-ops/methodology/orchestration-schema.md):
    a ```yaml fence whose top level carries a ``tasks:`` key is the orchestration block;
    at most one per SKILL.md.  Other yaml fences (examples, config snippets) carry no
    top-level ``tasks:`` and are never mistaken for one.

Usage:
    python3 team/team-ops/validate_orchestration.py             # validate every skill
    python3 team/team-ops/validate_orchestration.py --selftest   # self-test the rules
"""
from __future__ import annotations

import os
import re
import sys

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))          # team/team-ops -> team -> repo root
SKILLS_DIR = os.path.join(ROOT, "team", "core", "skills")
ROSTER_YAML = os.path.join(ROOT, "team", "core", "roster.yaml")

FENCE = re.compile(r"^[ \t]*```[ \t]*ya?ml[ \t]*$(.*?)^[ \t]*```[ \t]*$", re.M | re.S)
PLACEHOLDER = re.compile(r"\{\{\s*([A-Za-z0-9_.-]+)\s*\}\}")

# Fields deliberately dropped when the schema moved into skills.  They belong to the trigger
# context, the WorkItem, or the team-forming result -- never to process knowledge.  `gate` is
# listed because human-in-the-loop has exactly one format (pending.py, ACP shaped) and an
# orchestration block carrying its own gate would open a second one.
RETIRED_TASK_FIELDS = {
    "gate": "人闸已废除:在 prompt 里写明用 work_ask 提问(待人项唯一格式在 pending.py)",
    "priority": "Card 不再保存优先级,由手在当前上下文决定执行顺序",
    "timeout": "执行适配器的 trace 元数据,Backlog 不强制",
    "workspace": "执行适配器的 trace 元数据,不属于流程知识",
}
RETIRED_TOP_FIELDS = {
    "project_ref": "属于触发上下文(这次给哪个项目干)",
    "goal_refs": "属于 WorkItem",
    "success_criteria": "属于 WorkItem",
    "constraints": "属于 WorkItem",
    "coordinator_role": "是组队的结果,不是流程的输入",
    "trigger": "属于 cron/event 注册",
    "automation": "属于 cron/event 注册",
    "defaults": "随 workspace 一并退役",
    "version": "SKILL.md frontmatter 已经有",
    "description": "SKILL.md frontmatter 已经有",
}
ALLOWED_TOP = {"tasks", "inputs"}
REQUIRED_TASK = ("id", "role", "prompt")


def load_roster():
    """Return (roles, skills) -- every capability declared across the roster.

    Goes through materialize's public gate so selectors are flattened and group-level
    inheritance is included (same derivation the retired workflow.py used).
    """
    team = os.path.join(ROOT, "team")
    if team not in sys.path:
        sys.path.insert(0, team)
    from materialize import api  # noqa: E402

    with open(ROSTER_YAML, encoding="utf-8") as f:
        d = yaml.safe_load(f) or {}
    roles, skills = set(), set()
    for r in d.get("roles", []) or []:
        v = api.resolver.role_view(r, d)
        roles.add(v["name"])
        skills.update(v["skills"])
    return roles, skills


def extract_blocks(text):
    """Return every yaml fence whose top level carries a `tasks:` key."""
    out = []
    for m in FENCE.finditer(text or ""):
        body = m.group(1)
        try:
            doc = yaml.safe_load(body)
        except yaml.YAMLError:
            continue                      # a malformed fence is not necessarily ours; skip
        if isinstance(doc, dict) and "tasks" in doc:
            out.append(doc)
    return out


def topo_sort(tasks):
    """Kahn topological sort. Raises ValueError naming the nodes in the cycle."""
    by_id = {t["id"]: t for t in tasks}
    indeg = {t["id"]: 0 for t in tasks}
    children = {t["id"]: [] for t in tasks}
    for t in tasks:
        for p in t.get("parents", []) or []:
            if p in by_id:
                indeg[t["id"]] += 1
                children[p].append(t["id"])
    queue = [tid for tid, d in indeg.items() if d == 0]
    order = []
    while queue:
        tid = queue.pop(0)
        order.append(by_id[tid])
        for c in children[tid]:
            indeg[c] -= 1
            if indeg[c] == 0:
                queue.append(c)
    if len(order) != len(tasks):
        stuck = sorted(tid for tid, d in indeg.items() if d > 0)
        raise ValueError(f"依赖图有环,涉及节点:{stuck}")
    return order


def validate_block(block, roles, skills, *, tag="", rolemap=None):
    """Return (errors, warnings) for one orchestration block."""
    errs, warns = [], []
    tag = f"[{tag}] " if tag else ""

    for k in block:
        if k in RETIRED_TOP_FIELDS:
            errs.append(f"{tag}顶层字段『{k}』已退役 —— {RETIRED_TOP_FIELDS[k]}")
        elif k not in ALLOWED_TOP:
            errs.append(f"{tag}顶层字段『{k}』不在编排块 schema(只允许:{sorted(ALLOWED_TOP)})")

    tasks = block.get("tasks")
    if not isinstance(tasks, list) or not tasks:
        errs.append(f"{tag}tasks 必须是非空列表")
        return errs, warns

    ids = []
    for i, t in enumerate(tasks):
        where = f"{tag}tasks[{i}]"
        if not isinstance(t, dict):
            errs.append(f"{where} 必须是对象")
            continue
        tid = t.get("id")
        if not tid:
            errs.append(f"{where} 缺 id")
            continue
        ids.append(tid)
        for req in REQUIRED_TASK:
            if not t.get(req):
                errs.append(f"{where}({tid}) 缺 {req}")
        for k, why in RETIRED_TASK_FIELDS.items():
            if k in t:
                errs.append(f"{where}({tid}) 字段『{k}』已退役 —— {why}")
        role = t.get("role")
        if role and role not in roles:
            errs.append(f"{where}({tid}) role『{role}』不在 roster(漂移)")
        for s in t.get("skills", []) or []:
            if s not in skills:
                errs.append(f"{where}({tid}) skill『{s}』不在已声明能力(漂移)")

    dups = sorted({x for x in ids if ids.count(x) > 1})
    if dups:
        errs.append(f"{tag}重复的 task id:{dups}")
    idset = set(ids)

    for t in tasks:
        if not isinstance(t, dict):
            continue
        for p in t.get("parents", []) or []:
            if p not in idset:
                errs.append(f"{tag}{t.get('id')} 的 parent『{p}』不存在")
    if not errs:      # topology only once ids/parents are sound, else it false-positives
        try:
            topo_sort([t for t in tasks if isinstance(t, dict) and t.get("id")])
        except ValueError as e:
            errs.append(f"{tag}{e}")

    inputs = block.get("inputs") or {}
    for t in tasks:
        if not isinstance(t, dict):
            continue
        for k in PLACEHOLDER.findall(str(t.get("prompt") or "")):
            if k not in inputs:
                errs.append(f"{tag}{t.get('id')}.prompt 引用了未声明的 input『{{{{{k}}}}}』")

    # Soft hint: this Role does not normally carry that skill.  Intentional most of the time,
    # but worth a look -- it is how a silently mis-scoped step gets noticed.
    if rolemap:
        for t in tasks:
            if not isinstance(t, dict):
                continue
            role = t.get("role")
            have = rolemap.get(role, set())
            for s in t.get("skills", []) or []:
                if role in rolemap and s not in have:
                    warns.append(f"{tag}{t.get('id')}:角色『{role}』平时不带 skill『{s}』(确认有意)")
    return errs, warns


def _rolemap():
    with open(ROSTER_YAML, encoding="utf-8") as f:
        d = yaml.safe_load(f) or {}
    return {r["name"]: set(r.get("skills", []) or []) for r in (d.get("roles", []) or [])}


def validate_all():
    """Validate every orchestration block under team/core/skills/. Returns (errors, warnings)."""
    roles, skills = load_roster()
    rolemap = _rolemap()
    errs, warns = [], []
    if not os.path.isdir(SKILLS_DIR):
        return [f"skills 目录不存在:{SKILLS_DIR}"], []
    for fn in sorted(os.listdir(SKILLS_DIR)):
        if not fn.endswith(".md"):
            continue
        path = os.path.join(SKILLS_DIR, fn)
        with open(path, encoding="utf-8") as f:
            text = f.read()
        blocks = extract_blocks(text)
        if not blocks:
            continue
        if len(blocks) > 1:
            errs.append(f"[{fn}] 含 {len(blocks)} 个编排块 —— 一个 skill 至多一个"
                        "(一个 skill 描述一类活儿)")
            continue
        e, w = validate_block(blocks[0], roles, skills, tag=fn, rolemap=rolemap)
        errs += e
        warns += w
    return errs, warns


# ── selftest ────────────────────────────────────────────────────────────────
ROLES = {"researcher", "dev", "qa"}
SKILLS = {"deep-research"}


def _case(name, block, *, want_error):
    errs, _ = validate_block(block, ROLES, SKILLS, tag=name)
    ok = bool(errs) == want_error
    print(("  ✓ " if ok else "  ✗ ") + name + ("" if ok else f"  → {errs}"))
    return ok


def selftest():
    ok = True
    print("orchestration-block validator selftest")

    ok &= _case("green/linear", {"tasks": [
        {"id": "a", "role": "researcher", "prompt": "x"},
        {"id": "b", "role": "dev", "prompt": "y", "parents": ["a"]}]}, want_error=False)
    ok &= _case("green/fan-in", {"tasks": [
        {"id": "a", "role": "researcher", "prompt": "x"},
        {"id": "b", "role": "researcher", "prompt": "y"},
        {"id": "c", "role": "qa", "prompt": "z", "parents": ["a", "b"]}]}, want_error=False)
    ok &= _case("green/inputs", {"inputs": {"topic": "t"}, "tasks": [
        {"id": "a", "role": "researcher", "prompt": "查 {{topic}}"}]}, want_error=False)
    ok &= _case("green/skills", {"tasks": [
        {"id": "a", "role": "researcher", "prompt": "x", "skills": ["deep-research"]}]},
        want_error=False)

    ok &= _case("red/empty-tasks", {"tasks": []}, want_error=True)
    ok &= _case("red/role-drift", {"tasks": [
        {"id": "a", "role": "nope", "prompt": "x"}]}, want_error=True)
    ok &= _case("red/skill-drift", {"tasks": [
        {"id": "a", "role": "researcher", "prompt": "x", "skills": ["nope"]}]}, want_error=True)
    ok &= _case("red/missing-prompt", {"tasks": [
        {"id": "a", "role": "researcher"}]}, want_error=True)
    ok &= _case("red/dup-id", {"tasks": [
        {"id": "a", "role": "researcher", "prompt": "x"},
        {"id": "a", "role": "dev", "prompt": "y"}]}, want_error=True)
    ok &= _case("red/dangling-parent", {"tasks": [
        {"id": "a", "role": "researcher", "prompt": "x", "parents": ["ghost"]}]}, want_error=True)
    ok &= _case("red/cycle", {"tasks": [
        {"id": "a", "role": "researcher", "prompt": "x", "parents": ["b"]},
        {"id": "b", "role": "dev", "prompt": "y", "parents": ["a"]}]}, want_error=True)
    ok &= _case("red/undeclared-placeholder", {"tasks": [
        {"id": "a", "role": "researcher", "prompt": "查 {{topic}}"}]}, want_error=True)
    ok &= _case("red/retired-gate", {"tasks": [
        {"id": "a", "role": "researcher", "prompt": "x", "gate": "human"}]}, want_error=True)
    ok &= _case("red/retired-workspace", {"tasks": [
        {"id": "a", "role": "researcher", "prompt": "x", "workspace": "scratch"}]}, want_error=True)
    ok &= _case("red/retired-top-field", {"project_ref": "project://x", "tasks": [
        {"id": "a", "role": "researcher", "prompt": "x"}]}, want_error=True)
    ok &= _case("red/unknown-top-field", {"nodes": [], "tasks": [
        {"id": "a", "role": "researcher", "prompt": "x"}]}, want_error=True)

    # fence extraction: only a top-level `tasks:` counts
    got = extract_blocks("```yaml\ntasks:\n  - id: a\n```\n\n```yaml\nfoo: 1\n```\n")
    fence_ok = len(got) == 1
    print(("  ✓ " if fence_ok else "  ✗ ") + "extract/only-tasks-fence")
    ok &= fence_ok
    got2 = extract_blocks("```yml\ntasks: [{id: a}]\n```")
    yml_ok = len(got2) == 1
    print(("  ✓ " if yml_ok else "  ✗ ") + "extract/yml-alias")
    ok &= yml_ok

    print("✓ selftest 全过" if ok else "✗ selftest 有失败")
    return 0 if ok else 1


def main(argv):
    if "--selftest" in argv:
        return selftest()
    errs, warns = validate_all()
    for w in warns:
        print("⚠️  " + w)
    if errs:
        for e in errs:
            print("❌ " + e)
        print(f"\n✗ {len(errs)} 处编排块漂移")
        return 1
    print("✓ 编排块校验通过" + (f"({len(warns)} 条提示)" if warns else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
