#!/usr/bin/env python3
"""projector.py — 统一投影器(ADR 0036:Manifest → 各平台原生位)。

team 编译器的【后端/codegen 层】。唯一入口:project(manifest, engine)——只认 Manifest IR,
不认它来自哪条线(profile / scope)。按 hands.yaml 的 projection.projector 分流:
  · self  → OC 自投(Hermes=gen-profiles;CC 现行=project.sh/cc-adapter)。本器对 self 不重复投。
  · ruler → 外部工具扇出(subagent+rules+skill+mcp)。在场则 ruler apply;缺则诚实 guard 降级(.ruler 草案)。
            ruler 投不了的(plugin 装 / 权限收窄 / hook)→ self_supplement(bridge/<adapter>/apply.sh)。

平台原生位 = hands.yaml 的 projection.content(单一真相源;加平台只填这一块)。

CLI:
  python3 projector.py --plan <project> [role]        # 多引擎 dry-run 视图(每平台该有什么)
  python3 projector.py --emit-ruler <project> [role]  # 生成 .ruler/ 草案到 .gen/ruler/<scope>/
  python3 projector.py --apply <project> [role]       # 各 ruler 后端引擎:在场 apply,缺则 guard 降级
  python3 projector.py --selftest

⚠️ ruler 的 .ruler/ 精确 schema 属【前置核实清单】项,本适配标 DRAFT,真 apply 需先装 ruler 并对齐其文档。
   Manifest 是权威可测产物;ruler 适配是 best-effort 草案(Phase 3 对齐后转真 apply)。
"""
import os
import subprocess
import sys

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
TEAM = HERE                                            # 向上找 team/(深度无关)
while os.path.basename(TEAM) != "team" and TEAM != os.path.dirname(TEAM):
    TEAM = os.path.dirname(TEAM)
for _s in ("model", "compile", "state"):           # materialize 各阶段供兄弟 import
    sys.path.insert(0, os.path.join(TEAM, "materialize", _s))
import roster_resolver as rres     # substrate(资源真相源)
import manifest as mf       # 统一 Manifest IR

ENGINES_F = os.path.join(TEAM, "core", "hands.yaml")     # ADR 0055:hands.yaml 迁 core/(声明层)
GEN_RULER = os.path.join(TEAM, ".gen", "ruler")
BRIDGE = HERE                                            # per-hand adapter = render/<adapter>/apply.sh

_MISSING_TARGETS = {"skills_dir": "?", "rules_file": "?", "mcp": "?"}


def _load(p, d=None):
    if not os.path.isfile(p):
        return d if d is not None else {}
    return yaml.safe_load(open(p, encoding="utf-8")) or (d if d is not None else {})


# ─────────────────────── 引擎描述符(hands.yaml 单一真相源)───────────────────────
def _engines_cfg():
    return _load(ENGINES_F, {}).get("hands", {}) or {}


def _projection(eng):
    return (_engines_cfg().get(eng) or {}).get("projection") or {}


def platform_targets(eng):
    """该平台内容各格原生位 = hands.yaml projection.content;缺则 '?' 哨兵。"""
    content = _projection(eng).get("content")
    return dict(content) if isinstance(content, dict) and content else dict(_MISSING_TARGETS)


def platform_backend(eng):
    """投影后端(§4.5 可插拔):ruler(外部扇出)| self(OC 自投);缺省 self。"""
    return _projection(eng).get("projector") or "self"


def platform_adapter(eng):
    """该引擎的派发器平台简名(= bridge/<adapter>/apply.sh)。缺则用引擎键。"""
    return _projection(eng).get("adapter") or eng


def platform_ruler_agent(eng):
    """该引擎对应的 ruler agent id(claude/codex/cline/...);无 = 不能经 ruler 投。"""
    return _projection(eng).get("ruler_agent")


SKILLS_SRC = os.path.join(TEAM, "core", "skills")   # 本地自建 SKILL.md 源(ruler 可投;plugin skill 走 self_supplement)


def active_engines(include_planned=False):
    eng = _engines_cfg()
    return [k for k, v in eng.items() if include_planned or (v or {}).get("status") == "active"]


def ruler_available():
    import shutil
    if shutil.which("ruler"):
        return True
    try:
        r = subprocess.run(["npx", "--no-install", "ruler", "--version"],
                           capture_output=True, timeout=8)
        return r.returncode == 0   # npx 非零退出(未装)不抛异常,必须查 returncode
    except Exception:  # noqa: BLE001
        return False


# ─────────────────────── 多引擎 dry-run 视图(--plan)───────────────────────
def plan(project, role=None, include_planned=True):
    """生成多引擎 dry-run 视图:该 scope 下每个平台该有哪些 skill/tool + 原生目标 + 后端。
    资源解析经 Manifest IR(scope 线);平台落点 = hands.yaml projection.content。"""
    roster = rres.load_roster(os.path.join(TEAM, "core", "roster.yaml"))
    m = mf.manifest_for_scope(project=project, role=role, roster=roster)
    skills = mf.manifest_skills(m)
    mcp = m["resources"]["mcp"]
    engines = active_engines(include_planned)
    out = {"project": project, "role": role, "engines": engines, "platforms": {}}
    for eng in engines:
        tools = [{"name": e["name"], "expose": "direct",
                  "transport": e.get("transport"), "endpoint": e.get("endpoint"),
                  "kind": rres.tools_view().get(e["name"], {}).get("kind")} for e in mcp]
        out["platforms"][eng] = {
            "targets": platform_targets(eng),
            "backend": platform_backend(eng),
            "skills": skills,
            "tools": tools,
        }
    return out


# ─────────────────────── ruler 后端:Manifest → .ruler/ ───────────────────────
def _toml_str(s):
    return '"' + str(s).replace("\\", "\\\\").replace('"', '\\"') + '"'


def emit_ruler(manifest, label=None):
    """★Manifest → 真 .ruler/ 目录★(.gen/ruler/<label>/.ruler/,对齐 ruler 0.3 schema)。
      · AGENTS.md            ← rules(profile 线带 SOUL 指针 + 路由串;scope 线带 scope 头)→ ruler 拼成 CLAUDE.md/AGENTS.md
      · ruler.toml           ← [mcp_servers.<name>](http→url / stdio→command+args)→ ruler 投 .mcp.json
      · skills/<n>/SKILL.md  ← 本地自建 skill(team/core/skills/<n>.md;plugin skill 不在此,走 self_supplement 装)
    返回 (staging_dir, n_skills_projected, n_mcp)。staging_dir 含 .ruler/,供 `ruler apply --project-root`。"""
    import shutil
    label = label or (manifest.get("target", {}).get("project") or "_global")
    stage = os.path.join(GEN_RULER, label)
    rdir = os.path.join(stage, ".ruler")
    shutil.rmtree(stage, ignore_errors=True)
    os.makedirs(os.path.join(rdir, "skills"), exist_ok=True)
    skills = manifest["resources"]["skills"]
    mcp = manifest["resources"]["mcp"]
    ident = manifest.get("identity")

    # AGENTS.md = rules(ruler 拼接 → 各平台 CLAUDE.md/AGENTS.md)
    body = ["# OC capability projection", "",
            "<!-- generated by projector.py — OC team substrate. Do not edit by hand. -->", ""]
    if ident:
        body += [f"## Role: {ident['name']}", "", ident.get("routing_description") or "", ""]
    else:
        t = manifest.get("target", {})
        body += [f"## Scope: project={t.get('project')} hand={t.get('hand')}", ""]
    open(os.path.join(rdir, "AGENTS.md"), "w", encoding="utf-8").write("\n".join(body) + "\n")

    # ruler.toml — [mcp_servers.<name>]
    lines = ["# OC-generated ruler config (mcp_servers from capability catalog endpoints).", ""]
    for e in sorted(mcp, key=lambda x: x["name"]):
        ep, tr = e.get("endpoint") or "", e.get("transport")
        lines.append(f"[mcp_servers.{e['name']}]")
        if tr == "http":
            lines.append(f"url = {_toml_str(ep)}")
        else:  # stdio / cli:命令式
            parts = ep.split()
            cmd = parts[0] if parts else ep
            args = parts[1:]
            lines.append(f"command = {_toml_str(cmd)}")
            if args:
                lines.append("args = [" + ", ".join(_toml_str(a) for a in args) + "]")
        lines.append("")
    open(os.path.join(rdir, "ruler.toml"), "w", encoding="utf-8").write("\n".join(lines) + "\n")

    # skills/<n>/SKILL.md — 本地自建 skill(已带 SKILL.md frontmatter);plugin skill 跳过(self_supplement 装)
    projected = 0
    for s in skills:
        src = os.path.join(SKILLS_SRC, f"{s}.md")
        if os.path.isfile(src):
            sd = os.path.join(rdir, "skills", s)
            os.makedirs(sd, exist_ok=True)
            shutil.copyfile(src, os.path.join(sd, "SKILL.md"))
            projected += 1
    return stage, projected, len(mcp)


def self_supplement(manifest, engine):
    """ruler 投不了的【个性化 kind】真物化计划(ADR 0045 P4):经 materialize.py 按 (kind×hand) 派发。
    今天 cc-plugin × claude-code 一格(claude plugin marketplace add + install,纯 CLI 零计费);
    cc-workflow / codex-* 待真资源各加一格。返回 {kind: plan} 或 {}(无个性化资源 / 该手无物化器)。
    执行 = `materialize.py --apply`(per-enable)或 bridge/<adapter>/apply.sh(批量)。"""
    try:
        import plugins as mz   # (kind×hand) 物化器(原名 materialize.py;wave7 改名 plugins.py 后此处漏改)
    except Exception:  # noqa: BLE001 — 物化器不可用 → 退化成空(不报错,纯 MCP 平台靠 ruler 即可当手)
        return {}
    res = manifest.get("resources", {}) or {}
    resources = {"cc-plugin": res.get("plugins", []) or []}   # manifest 复数键 plugins(P3 保留)→ cc-plugin 名单
    return mz.materialize_plan(resources, engine, mz.load_marketplaces())


# ─────────────────────── ★统一入口:project(manifest, engine)★ ───────────────────────
def project(manifest, engine, dest=None):
    """物化一个 Manifest 到一个引擎的原生位。后端 = hands.yaml projection.projector。
    self → 本器不重复投(profile/worker 经 gen-profiles / cc-apply)。
    ruler → emit 真 .ruler/;ruler apply --agents <id> --skills(dest 给=真投到 dest;无 dest=dry-run 预览);
            缺 ruler / 无 ruler_agent → guard 降级 exit 2。plugin/权限/hook → self_supplement。"""
    import shutil
    backend = platform_backend(engine)
    label = manifest.get("target", {}).get("project") or "_global"
    if backend == "self":
        print(f"# {engine}: self 后端 → profile/worker 随 gen-profiles / cc-apply 物化(projector 不重复投)。")
        return 0
    # ruler 后端
    stage, ns, nt = emit_ruler(manifest, f"{label}.{engine}")
    agent = platform_ruler_agent(engine)
    supp = self_supplement(manifest, engine)
    if not ruler_available() or not agent:
        why = "ruler 不可用" if not ruler_available() else "hands.yaml 缺 ruler_agent"
        print(f"⚠ {engine} 为 ruler 后端但 {why} → guard 降级:.ruler/ 草案 {stage}(skills={ns} mcp={nt})")
        print("  真投影需:`npm i -g @intellectronica/ruler` + hands.yaml ruler_agent。")
        for kind, plan in (supp or {}).items():
            print(f"  self_supplement[{kind}]: marketplace+{len(plan.get('marketplace_add', []))} "
                  f"install+{len(plan.get('install', []))}(materialize.py --apply 真装)")
        return 2  # guard exit(非失败:未装外部工具的诚实降级)
    root = dest or stage
    if dest:                                   # 真投影:把 .ruler 放到目标根再 apply
        dst_ruler = os.path.join(dest, ".ruler")
        shutil.rmtree(dst_ruler, ignore_errors=True)
        shutil.copytree(os.path.join(stage, ".ruler"), dst_ruler)
    cmd = ["ruler", "apply", "--project-root", root, "--agents", agent, "--skills"]
    if dest is None:
        cmd.append("--dry-run")
    r = subprocess.run(cmd, capture_output=True, text=True)
    mode = "dry-run 预览" if dest is None else f"真投影 → {dest}"
    print(f"ruler apply [{agent}] {mode}(skills={ns} mcp={nt};rc={r.returncode})")
    if r.returncode != 0:
        print((r.stderr or r.stdout or "")[-400:])
    for kind, plan in (supp or {}).items():
        print(f"  self_supplement[{kind}]: marketplace+{len(plan.get('marketplace_add', []))} "
              f"install+{len(plan.get('install', []))}(materialize.py --apply 真装)")
    return r.returncode


def apply(project_name, role=None, dest=None):
    """装备线便捷入口:对每个 ruler 后端引擎,build manifest_for_scope → project()。
    dest 给=真投到该目标根(项目工作目录);无 dest=dry-run 预览。self 后端引擎只标注。"""
    engs = active_engines(include_planned=True)
    self_engs = [e for e in engs if platform_backend(e) == "self"]
    ruler_engs = [e for e in engs if platform_backend(e) == "ruler"]
    if self_engs:
        print(f"# self 后端({', '.join(self_engs)}):skill/rules 随 profile 经 gen-profiles/cc-apply 物化,本器不动。")
    if not ruler_engs:
        print("# 无 ruler 后端平台 → 本器无需投影(全 self)。")
        return 0
    rc_any = 0
    for eng in ruler_engs:
        hand = eng  # eng 即 hand(hermes/claude-code/codex)     # ruler 后端引擎键即 hand(claude-code/codex)
        m = mf.manifest_for_scope(project=project_name, role=role, hand=hand)
        rc = project(m, eng, dest=dest)
        rc_any = rc or rc_any
    return rc_any


def conformance(dest=None):
    """★Phase 3 conformance★:真把一个 scope manifest 经 ruler 投到临时 dest,断言到达
    (CLAUDE.md 规则 + .mcp.json + .claude/skills 出现)。证"ruler 真能当投影后端"。"""
    import shutil
    import tempfile
    if not ruler_available():
        return None, "ruler 不可用(跳过 conformance)"
    tmp = dest or tempfile.mkdtemp(prefix="oc-ruler-conf-")
    m = mf.manifest_for_scope(project="notebook-manager", hand="claude-code")
    rc = project(m, "claude-code", dest=tmp)
    claude_md = os.path.join(tmp, "CLAUDE.md")
    mcp_json = os.path.join(tmp, ".mcp.json")
    skills_dir = os.path.join(tmp, ".claude", "skills")
    got = {
        "rc": rc,
        "CLAUDE.md": os.path.isfile(claude_md),
        ".mcp.json": os.path.isfile(mcp_json),
        ".claude/skills": os.path.isdir(skills_dir) and bool(os.listdir(skills_dir)) if os.path.isdir(skills_dir) else False,
    }
    if not dest:
        shutil.rmtree(tmp, ignore_errors=True)
    return got, None


# ─────────────────────────────── selftest ───────────────────────────────
def selftest():
    errs = []
    eng = active_engines(include_planned=True)
    if "claude-code" not in eng:
        errs.append("hands.yaml 未含 claude-code")
    m1 = plan("notebook-manager")
    m2 = plan("idea-factory")
    cc1 = m1["platforms"].get("claude-code", {})
    cc2 = m2["platforms"].get("claude-code", {})
    if "notebook-gardening" not in cc1.get("skills", []):
        errs.append("plan(notebook-manager) 应含 notebook-gardening skill")
    if "notebook-gardening" in cc2.get("skills", []):
        errs.append("plan(idea-factory) 不应含 notebook-gardening skill")
    if not cc1.get("tools"):
        errs.append("plan 应解析出 tools(全局 tool)")
    if cc1.get("backend") != "ruler":   # ADR 0036:CC equip 线已 flip 到 ruler 后端
        errs.append(f"claude-code 后端应为 ruler,实为 {cc1.get('backend')!r}")
    if m1["platforms"].get("codex", {}).get("backend") != "ruler":
        errs.append("codex 后端应为 ruler")
    for e in ("claude-code", "codex"):
        if e in m1["platforms"] and m1["platforms"][e]["targets"]["skills_dir"] == "?":
            errs.append(f"{e} 缺原生目标映射(应在 hands.yaml {e}.projection.content)")
    for e in active_engines(include_planned=True):
        if not (((_engines_cfg().get(e) or {}).get("projection") or {}).get("content")):
            errs.append(f"hands.yaml {e} 缺 projection.content(加平台必填)")

    # ★统一入口:project(manifest, engine)★ + 真 .ruler/ 产出
    roster = rres.load_roster(os.path.join(TEAM, "core", "roster.yaml"))
    mprof = mf.manifest_for_profile(rres.role_by_name(roster, "dev"), roster)
    stage, ns, nt = emit_ruler(mprof, "selftest-dev")
    rdir = os.path.join(stage, ".ruler")
    if not os.path.isfile(os.path.join(rdir, "ruler.toml")):
        errs.append("emit_ruler 未产出 .ruler/ruler.toml")
    if not os.path.isfile(os.path.join(rdir, "AGENTS.md")):
        errs.append("emit_ruler 未产出 .ruler/AGENTS.md")
    if ns and not os.path.isdir(os.path.join(rdir, "skills")):
        errs.append("emit_ruler 未产出 .ruler/skills/")
    # ruler/codex 后端:ruler 在场→dry-run rc=0;缺→guard rc=2(都不崩)
    mc_cx = mf.manifest_for_scope(project="notebook-manager", hand="codex")
    rc = project(mc_cx, "codex")
    if rc not in (0, 2):
        errs.append(f"project(codex ruler 后端) 应 0(在场)/2(降级),实 {rc}")

    # ★失明结构不变式★:equip/ruler 线只能投 capability catalog 里的资源;注册表绝不含 brain-mcp
    # 板/特权工具(team_*/plan_commit/recall_board/board)→ ruler 投不出板权限。worker 失明面归 cc-apply(self)。
    _priv = [r["name"] for r in rres.load_resources().get("resources", [])
             if any(k in r["name"].lower() for k in ("team_", "plan_commit", "recall_board", "brain-mcp"))]
    if _priv:
        errs.append(f"失明不变式破:capability catalog 含特权/板工具 {_priv}(equip/ruler 不该能投板权限)")

    # ★conformance:ruler 在场则真投到临时 dest,断言到达★
    avail = ruler_available()
    conf, skip = conformance()
    if avail and conf:
        if conf["rc"] != 0:
            errs.append(f"conformance: ruler apply rc={conf['rc']}(应 0)")
        if not conf["CLAUDE.md"]:
            errs.append("conformance: 未投出 CLAUDE.md(rules 未到达)")
        if not conf[".mcp.json"]:
            errs.append("conformance: 未投出 .mcp.json(mcp 未到达)")
        if not conf[".claude/skills"]:
            errs.append("conformance: 未投出 .claude/skills(本地 skill 未到达)")

    print("=== projector selftest ===")
    print(f"engines(含 planned)={eng} · plan(notebook-manager).cc skills={len(cc1.get('skills', []))} "
          f"tools={len(cc1.get('tools', []))} · ruler_available={avail}")
    if conf:
        print(f"conformance(ruler→临时dest): {conf}")
    if errs:
        for e in errs:
            print("  ✗", e)
        print(f"FAIL: {len(errs)} 错")
        return 1
    print("✓ PASS")
    return 0


if __name__ == "__main__":
    a = sys.argv
    if "--selftest" in a:
        sys.exit(selftest())
    if "--conformance" in a:
        i = a.index("--conformance")
        dest = a[i + 1] if len(a) > i + 1 and not a[i + 1].startswith("--") else None
        conf, skip = conformance(dest)
        print(skip or f"conformance: {conf}")
        sys.exit(0 if (conf and conf.get("rc") == 0 and conf.get("CLAUDE.md")) else (0 if skip else 1))
    _dest = a[a.index("--dest") + 1] if "--dest" in a else None
    for flag in ("--plan", "--emit-ruler", "--apply"):
        if flag in a:
            i = a.index(flag)
            proj = a[i + 1] if len(a) > i + 1 and not a[i + 1].startswith("--") else None
            role = a[i + 2] if len(a) > i + 2 and not a[i + 2].startswith("--") else None
            if flag == "--plan":
                import json
                print(json.dumps(plan(proj, role), ensure_ascii=False, indent=2))
            elif flag == "--emit-ruler":
                m = mf.manifest_for_scope(project=proj, role=role)
                d, ns, nt = emit_ruler(m, proj)
                print(f"生成 → {d}/.ruler(skills={ns} mcp={nt})")
            else:
                sys.exit(apply(proj, role, dest=_dest))
            sys.exit(0)
    print(__doc__)
