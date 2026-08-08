#!/usr/bin/env python3
"""reverse-import.py — 反向投射(ADR 0046 / 源 B):把【已接入 L2 手本地 store】里的一个对象
注册进【中心 roster】,经 P5 自动反映进该角色 A2A 卡。promote-learned(源 A=session 学习)的姊妹:
两源共用 learn-skill 写盘 + 同一条有门尾巴,只是"源"不同(A=Hermes 候选区;B=手自带商店)。

三类落点(capability-materialization §1 判据:装进 role 身份=装备 / 有独立 loop·入口我去调用=peer):
  · 可投影原子(skill,跨 L2 标准 SKILL.md)→ 入册 resources + 绑到 role(→ P5 进 A2A 卡)。【本器全实现】
  · 手特化(cc-plugin 等,平台专有 bundle)→ 该立 hand-fused kind,本器只检测+给指引(不自动折)。
  · peer 产品/agent(有独立 loop)→ 注册成独立 A2A 名片/MCP peer 委派,不折进 role。本器检测+给指引。

有门(镜像记忆 promote 的 write_approval):默认 --dry-run 出计划(diff);--apply 才真写 as-code。
角色归属(--role)必填:反向投射不是自动灌,一次一条、人审、明确归到哪个 profile。

用法:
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
    # restructure: sourcing 迁入 brain-mcp/bridge/sourcing/;向上找含 team/+brain-mcp/ 的 repo 根(深度无关)
    d = start
    while d != os.path.dirname(d):
        if os.path.isdir(os.path.join(d, "team")) and os.path.isdir(os.path.join(d, "brain-mcp")):
            return d
        d = os.path.dirname(d)
    return os.path.dirname(os.path.dirname(os.path.dirname(start)))  # 兜底:sourcing→bridge→brain-mcp→repo


REPO = _repo_root(HERE)


def locate(hand, config_dir, name):
    """在手本地 store 定位对象 → (cls, path)。cls ∈ {skill, hand-fused, peer, None}。
    skill:store 里的 SKILL.md(cc/codex 同款标准格式);hand-fused:plugins/ 下的 bundle。"""
    cands = [
        os.path.join(config_dir, "skills", name, "SKILL.md"),         # codex CODEX_HOME/skills/<n>/SKILL.md
        os.path.join(config_dir, ".claude", "skills", name, "SKILL.md"),  # cc .claude/skills/<n>/SKILL.md
        os.path.join(config_dir, "skills", f"{name}.md"),             # 扁平 SKILL.md
    ]
    for p in cands:
        if os.path.isfile(p):
            return "skill", p
    # plugin bundle(cc 专有)→ 手特化
    for pd in (os.path.join(config_dir, "plugins"), os.path.join(config_dir, ".claude", "plugins")):
        if os.path.isdir(os.path.join(pd, name)) or os.path.isdir(os.path.join(pd, "marketplaces", name)):
            return "hand-fused", os.path.join(pd, name)
    return None, None


def _classify_guidance(cls, hand, name):
    if cls == "hand-fused":
        return (f"'{name}' 是 {hand} 专有 bundle(plugin)= 手特化件:应立 hand-fused kind(如 cc-plugin)"
                f"入 capability/core/catalog.yaml + hand=={hand},不能当跨手 skill 折进 role。本器不自动做(避免误折)。")
    return (f"'{name}' 像独立产品/agent(有自己的 loop/入口)= peer:应注册成独立 A2A 名片/MCP peer 去"
            f"委派(ADR 0044 名片结构),不折进某 role 的 skills(判据:有独立 loop=peer)。本器不自动做。")


def add_role_binding(roster_path, role, name, kind="skill", dry_run=False):
    """给 roster.yaml 顶层 bindings 追加一条个体绑定 `{give:{kind:name}, select:"name==role"}`
    (个体语法糖,特异度最高 → 精确绑到该 role)。幂等。返回 {added|skipped, line}。"""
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
    """class ① skill:reuse learn-skill 入册 resources + 绑到 role(→ P5 进 A2A 卡)。"""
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
    # cc-plugin/codex-skill 等手特化在 locate 已分流;此处 cls==skill = 跨 L2 标准 SKILL.md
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
    # class 检测:skill(SKILL.md)
    os.makedirs(os.path.join(d, "skills", "demo"), exist_ok=True)
    open(os.path.join(d, "skills", "demo", "SKILL.md"), "w").write("---\nname: demo\ndescription: 一个演示\n---\nbody")
    cls, p = locate("codex", d, "demo")
    chk("codex SKILL.md → class skill", cls == "skill" and p.endswith("SKILL.md"))
    # class 检测:plugin bundle → hand-fused
    os.makedirs(os.path.join(d, "plugins", "some-plugin"), exist_ok=True)
    cls2, _ = locate("claude-code", d, "some-plugin")
    chk("plugins/<n> → class hand-fused", cls2 == "hand-fused")
    # 未找到 → None
    cls3, _ = locate("codex", d, "nope")
    chk("不存在 → None", cls3 is None)
    # 绑定追加(幂等)到临时 roster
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
