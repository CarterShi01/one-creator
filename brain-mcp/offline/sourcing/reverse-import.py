#!/usr/bin/env python3
"""reverse-import.py -- reverse projection (source B): registers an object that already
lives in an L2 hand's local store into the central roster, which automatically reflects
into that role's A2A card via downstream projection. This is the sibling of
promote-learned (source A = session-derived learning): both sources share the same
learn-skill write path and the same approval-gated tail, differing only in where the
object comes from (A = the Hermes candidate area; B = a hand's own built-in store).

Three destination classes (decided by whether it becomes part of a role's identity as
equipment, versus something with its own independent loop that gets called as a peer):
  - Projectable atoms (a skill, in the standard cross-L2 SKILL.md format) -> registered
    into roster resources and bound to a role (which then flows into the A2A card via
    downstream projection). This tool implements this class fully.
  - Hand-specific bundles (cc-plugin and similar, platform-proprietary) -> these should
    become their own hand-fused kind; this tool only detects and points the user in the
    right direction, it does not fold them in automatically.
  - Peer products/agents (with their own independent loop) -> registered as a standalone
    A2A card / MCP peer delegation, never folded into a role. This tool detects and
    points the user in the right direction.

Approval-gated (mirroring memory's promote write_approval): by default, --dry-run prints
the plan (a diff); only --apply actually writes as-code. --role is required: reverse
projection is never automatic bulk-import, it's one object at a time, human-reviewed, and
explicitly assigned to a specific profile.

Usage:
  reverse-import.py --hand codex --config-dir <CODEX_HOME> --name <obj> --role <role> [--division X] [--apply]
  reverse-import.py --hand claude-code --config-dir <CLAUDE_CONFIG_DIR> --name <obj> --role <role> [--apply]
  reverse-import.py --selftest
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))


def _repo_root(start):
    # restructure: sourcing moved into brain-mcp/offline/sourcing/; walk up to find the repo root containing both team/ and brain-mcp/ (depth-independent)
    d = start
    while d != os.path.dirname(d):
        if os.path.isdir(os.path.join(d, "team")) and os.path.isdir(os.path.join(d, "brain-mcp")):
            return d
        d = os.path.dirname(d)
    return os.path.dirname(os.path.dirname(os.path.dirname(start)))  # fallback: sourcing -> bridge -> brain-mcp -> repo


REPO = _repo_root(HERE)


def locate(hand, config_dir, name):
    """Locate an object in a hand's local store -> (cls, path). cls is one of {skill,
    hand-fused, peer, None}. skill: a SKILL.md in the store (the same standard format
    across cc/codex); hand-fused: a bundle under plugins/."""
    cands = [
        os.path.join(config_dir, "skills", name, "SKILL.md"),         # codex CODEX_HOME/skills/<n>/SKILL.md
        os.path.join(config_dir, ".claude", "skills", name, "SKILL.md"),  # cc .claude/skills/<n>/SKILL.md
        os.path.join(config_dir, "skills", f"{name}.md"),             # flat SKILL.md
    ]
    for p in cands:
        if os.path.isfile(p):
            return "skill", p
    # plugin bundle (cc-specific) -> hand-specific
    for pd in (os.path.join(config_dir, "plugins"), os.path.join(config_dir, ".claude", "plugins")):
        if os.path.isdir(os.path.join(pd, name)) or os.path.isdir(os.path.join(pd, "marketplaces", name)):
            return "hand-fused", os.path.join(pd, name)
    return None, None


def _classify_guidance(cls, hand, name):
    if cls == "hand-fused":
        return (f"'{name}' 是 {hand} 专有 bundle(plugin)= 手特化件:应立 hand-fused kind(如 cc-plugin)"
                f"入 team/core/catalog.yaml + hand=={hand},不能当跨手 skill 折进 role。本器不自动做(避免误折)。")
    return (f"'{name}' 像独立产品/agent(有自己的 loop/入口)= peer:应注册成独立 A2A 名片/MCP peer 去"
            f"委派(ADR 0044 名片结构),不折进某 role 的 skills(判据:有独立 loop=peer)。本器不自动做。")


def add_role_binding(roster_path, role, name, kind="skill", dry_run=False):
    """Append one individual binding to roster.yaml's top-level bindings:
    `{give:{kind:name}, select:"name==role"}` (individual-binding syntax sugar, with
    the highest specificity, so it binds precisely to that one role). Idempotent.
    Returns {added|skipped, line}."""
    txt = open(roster_path, encoding="utf-8").read()
    lines = txt.split("\n")
    new_line = f'  - {{ give: {{{kind}: {name}}}, select: "name == {role}" }}   # 反向投射 ADR 0046'
    if any((f"{kind}: {name}" in l and f"name == {role}" in l) for l in lines):
        return {"skipped": "binding 已存在(幂等)", "line": new_line.strip()}
    starts = [i for i, l in enumerate(lines) if l.startswith("bindings:")]
    if not starts:
        return {"error": "roster.yaml 无 bindings: 块"}
    s = starts[0]
    end = next((k for k in range(s + 1, len(lines)) if lines[k] and not lines[k][0].isspace()), len(lines))
    items = [k for k in range(s + 1, end) if lines[k].startswith("  - ")]
    if not items:
        return {"error": "bindings 块无列表项"}
    if not dry_run:
        lines.insert(items[-1] + 1, new_line)
        open(roster_path, "w", encoding="utf-8").write("\n".join(lines))
    return {"added": True, "line": new_line.strip(), "dry_run": dry_run}


def import_skill(path, name, role, division, hand, project, team_dir, roster_path, apply):
    """class 1, skill: reuses learn-skill to register into roster resources and bind to a role (which flows into the A2A card via downstream projection)."""
    content = open(path, encoding="utf-8").read()
    desc = name
    if content.startswith("---"):
        try:
            desc = (yaml.safe_load(content.split("---", 2)[1]) or {}).get("description") or name
        except Exception:  # noqa: BLE001
            pass
    div = division or "engineering"
    with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8") as tf:
        tf.write(content); draft = tf.name
    cmd = [sys.executable, os.path.join(HERE, "learn-skill.py"), "--name", name, "--content-file", draft,
           "--desc", str(desc), "--hand", hand, "--project", project, "--division", div,
           "--from", "reverse-import", "--team-dir", team_dir]
    if not apply:
        cmd.append("--dry-run")
    r = subprocess.run(cmd, capture_output=True, text=True)
    os.unlink(draft)
    try:
        reg = json.loads(r.stdout)
    except Exception:  # noqa: BLE001
        reg = {"error": (r.stderr or r.stdout)[-300:]}
    bind = add_role_binding(roster_path, role, name, "skill", dry_run=not apply)
    return {"class": "skill(可投影原子)", "register": reg, "bind": bind,
            "next": ("已写 as-code;跑 install-team + gen-profiles → 该 skill 进 "
                     f"{role} 的 A2A 卡(P5)。" if apply else "dry-run:加 --apply 落地。")}


def main(argv):
    ap = argparse.ArgumentParser(description="反向投射:L2 手 store 对象 → 中心 roster(ADR 0046,有门)")
    ap.add_argument("--hand", required=False, default="claude-code")
    ap.add_argument("--config-dir", required=False, help="手的 store 根(CLAUDE_CONFIG_DIR / CODEX_HOME)")
    ap.add_argument("--name", required=False)
    ap.add_argument("--role", required=False, help="归属角色(必填于真导入;反向投射不自动灌)")
    ap.add_argument("--division", default=None)
    ap.add_argument("--project", default="*")
    ap.add_argument("--team-dir", default=os.path.join(REPO, "team"))
    ap.add_argument("--roster", default=None)
    ap.add_argument("--apply", action="store_true", help="真写 as-code(默认 dry-run = 有门)")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)
    if a.selftest:
        sys.exit(_selftest())
    if not (a.config_dir and a.name and a.role):
        print(json.dumps({"error": "--config-dir / --name / --role 必填(--role=归属,反向投射不自动灌)"},
                         ensure_ascii=False)); sys.exit(2)
    roster_path = a.roster or os.path.join(a.team_dir, "core", "roster.yaml")
    cls, path = locate(a.hand, a.config_dir, a.name)
    if cls is None:
        print(json.dumps({"error": f"{a.hand} store({a.config_dir}) 里没找到 '{a.name}'(skills/<n>/SKILL.md 或 plugins/<n>)"},
                         ensure_ascii=False)); sys.exit(1)
    if cls != "skill":
        print(json.dumps({"class": cls, "guidance": _classify_guidance(cls, a.hand, a.name),
                          "auto": False}, ensure_ascii=False, indent=2)); sys.exit(0)
    # hand-specific formats like cc-plugin/codex-skill were already routed off in
    # locate(); reaching here with cls==skill means it's the standard cross-L2
    # SKILL.md format
    out = import_skill(path, a.name, a.role, a.division, "*", a.project, a.team_dir, roster_path, a.apply)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    sys.exit(0 if "error" not in (out.get("register") or {}) else 1)


def _selftest():
    import shutil
    d = tempfile.mkdtemp()
    ok = True

    def chk(n, c):
        nonlocal ok
        print(("✓" if c else "✗"), n); ok = ok and c
    # class detection: skill (SKILL.md)
    os.makedirs(os.path.join(d, "skills", "demo"), exist_ok=True)
    open(os.path.join(d, "skills", "demo", "SKILL.md"), "w").write("---\nname: demo\ndescription: 一个演示\n---\nbody")
    cls, p = locate("codex", d, "demo")
    chk("codex SKILL.md → class skill", cls == "skill" and p.endswith("SKILL.md"))
    # class detection: plugin bundle -> hand-fused
    os.makedirs(os.path.join(d, "plugins", "some-plugin"), exist_ok=True)
    cls2, _ = locate("claude-code", d, "some-plugin")
    chk("plugins/<n> → class hand-fused", cls2 == "hand-fused")
    # not found -> None
    cls3, _ = locate("codex", d, "nope")
    chk("不存在 → None", cls3 is None)
    # append the binding (idempotently) to the temp roster
    rp = os.path.join(d, "roster.yaml")
    open(rp, "w").write("team: t\naxes: [hand, project]\nbindings:\n  - { give: {skill: a}, select: \"hand != none\" }\nroles:\n  - name: dev\n")
    b1 = add_role_binding(rp, "dev", "demo", "skill", dry_run=False)
    chk("绑定追加成功", b1.get("added"))
    chk("绑定落进 bindings 块(roles 前)", 'name == dev' in open(rp).read() and open(rp).read().index("name == dev") < open(rp).read().index("roles:"))
    b2 = add_role_binding(rp, "dev", "demo", "skill", dry_run=False)
    chk("绑定幂等(再加=skip)", b2.get("skipped"))
    shutil.rmtree(d, ignore_errors=True)
    print("\n" + ("== reverse-import selftest PASS ==" if ok else "== FAIL =="))
    return 0 if ok else 1


if __name__ == "__main__":
    main(sys.argv[1:])
