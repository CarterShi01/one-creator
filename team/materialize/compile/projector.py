#!/usr/bin/env python3
"""The unified projector: Manifest → each platform's native slots.

The team compiler's backend/codegen layer. One entry point, `project(manifest,
engine)`, which knows only the Manifest IR and not which line produced it. It
dispatches on hands.yaml's projection.projector:
  · self  → OC projects it itself; this projector does not project self again
  · ruler → fan out through the external tool (subagent + rules + skill + mcp).
            Present → apply; absent → an honest guard degradation emitting a draft.
            What ruler cannot project (plugin installs, permission narrowing, hooks)
            goes to self_supplement.

The native slots are hands.yaml's projection.content, the single source of truth:
adding a platform means filling in that block only.

CLI:
  python3 projector.py --plan <project> [role]        # multi-engine dry-run view
  python3 projector.py --emit-ruler <project> [role]  # emit a .ruler/ draft
  python3 projector.py --apply <project> [role]       # apply where present, guard where not
  python3 projector.py --selftest

The Manifest is the authoritative, testable artifact; the ruler adaptation is a
best-effort draft until its schema is confirmed against ruler's own documentation.
"""
import os
import subprocess
import sys

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
TEAM = HERE                                            # walk up to team/, depth-independent
while os.path.basename(TEAM) != "team" and TEAM != os.path.dirname(TEAM):
    TEAM = os.path.dirname(TEAM)
for _s in ("model", "compile", "state"):           # each materialize stage, for sibling imports
    sys.path.insert(0, os.path.join(TEAM, "materialize", _s))
import roster_resolver as rres     # the resource truth source
import manifest as mf       # the unified Manifest IR

ENGINES_F = os.path.join(TEAM, "core", "hands.yaml")     # hands.yaml lives in core/, the declaration layer
GEN_RULER = os.path.join(TEAM, ".gen", "ruler")
BRIDGE = HERE                                            # per-hand adapter = render/<adapter>/apply.sh

_MISSING_TARGETS = {"skills_dir": "?", "rules_file": "?", "mcp": "?"}


def _load(p, d=None):
    if not os.path.isfile(p):
        return d if d is not None else {}
    return yaml.safe_load(open(p, encoding="utf-8")) or (d if d is not None else {})


# ─────────── Engine descriptors; hands.yaml is the single source ────────────
def _engines_cfg():
    return _load(ENGINES_F, {}).get("hands", {}) or {}


def _projection(eng):
    return (_engines_cfg().get(eng) or {}).get("projection") or {}


def platform_targets(eng):
    """This platform's native slot per content kind, from hands.yaml's
    projection.content; a missing one yields a '?' sentinel."""
    content = _projection(eng).get("content")
    return dict(content) if isinstance(content, dict) and content else dict(_MISSING_TARGETS)


def platform_backend(eng):
    """The projection backend, pluggable: ruler (external fan-out) or self. Defaults to self."""
    return _projection(eng).get("projector") or "self"


def platform_adapter(eng):
    """This engine's dispatcher short name; falls back to the engine key."""
    return _projection(eng).get("adapter") or eng


def platform_ruler_agent(eng):
    """This engine's ruler agent id; absent means it cannot be projected through ruler."""
    return _projection(eng).get("ruler_agent")


SKILLS_SRC = os.path.join(TEAM, "core", "skills")   # locally authored SKILL.md sources, projectable by ruler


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
        return r.returncode == 0   # a non-zero exit does not raise, so check returncode
    except Exception:  # noqa: BLE001
        return False


# ─────────────────── Multi-engine dry-run view (--plan) ─────────────────────
def plan(project, role=None, include_planned=True):
    """A multi-engine dry-run view: which skills and tools each platform should have
    under this scope, plus its native target and backend. Resources resolve through
    the Manifest IR; the platform target comes from hands.yaml."""
    roster = rres.load_roster(os.path.join(TEAM, "core", "roster.yaml"))
    engines = active_engines(include_planned)
    out = {"project": project, "role": role, "engines": engines, "platforms": {}}
    for eng in engines:
        m = mf.manifest_for_scope(project=project, role=role, hand=eng, roster=roster)
        skills = mf.manifest_skills(m)
        mcp = m["resources"]["mcp"]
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


# ────────────────── The ruler backend: Manifest → .ruler/ ───────────────────
def _toml_str(s):
    return '"' + str(s).replace("\\", "\\\\").replace('"', '\\"') + '"'


def emit_ruler(manifest, label=None):
    """Manifest → a real .ruler/ directory, aligned with ruler's schema:
      · AGENTS.md            ← rules, which ruler assembles into CLAUDE.md/AGENTS.md
      · ruler.toml           ← [mcp_servers.<name>], which ruler projects into .mcp.json
      · skills/<n>/SKILL.md  ← locally authored skills; plugin skills go through
                               self_supplement instead
    Returns (staging_dir, n_skills_projected, n_mcp); staging_dir contains .ruler/
    for `ruler apply --project-root`."""
    import shutil
    label = label or (manifest.get("target", {}).get("project") or "_global")
    stage = os.path.join(GEN_RULER, label)
    rdir = os.path.join(stage, ".ruler")
    shutil.rmtree(stage, ignore_errors=True)
    os.makedirs(os.path.join(rdir, "skills"), exist_ok=True)
    skills = manifest["resources"]["skills"]
    mcp = manifest["resources"]["mcp"]
    ident = manifest.get("identity")

    # AGENTS.md holds the rules; ruler assembles them per platform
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
        else:  # stdio / cli: command form
            parts = ep.split()
            cmd = parts[0] if parts else ep
            args = parts[1:]
            lines.append(f"command = {_toml_str(cmd)}")
            if args:
                lines.append("args = [" + ", ".join(_toml_str(a) for a in args) + "]")
        lines.append("")
    open(os.path.join(rdir, "ruler.toml"), "w", encoding="utf-8").write("\n".join(lines) + "\n")

    # skills/<n>/SKILL.md: locally authored skills, which already carry frontmatter.
    # Plugin skills are skipped; self_supplement installs them.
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
    """The real materialization plan for hand-specific kinds ruler cannot project,
    dispatched by (kind × hand). Returns {kind: plan}, or {} when there are no
    hand-specific resources or that hand has no materializer."""
    try:
        import plugins as mz   # the (kind × hand) materializer
    except Exception:  # noqa: BLE001  no materializer: degrade to empty rather than
    # erroring — an MCP-only platform can be a hand through ruler alone
        return {}
    res = manifest.get("resources", {}) or {}
    resources = {"cc-plugin": res.get("plugins", []) or []}   # the manifest's plural key maps to the cc-plugin list
    return mz.materialize_plan(resources, engine, mz.load_marketplaces())


# ────────────── The unified entry point: project(manifest, engine) ───────────
def project(manifest, engine, dest=None):
    """Materialize one Manifest into one engine's native slots. The backend comes from
    hands.yaml's projection.projector.
    self  → this projector does not project again.
    ruler → emit a real .ruler/ and apply it (with `dest` it really lands there;
            without, it is a dry-run preview). Missing ruler or no ruler agent
            degrades to a guard exit. Plugins, permissions and hooks go to
            self_supplement."""
    import shutil
    backend = platform_backend(engine)
    label = manifest.get("target", {}).get("project") or "_global"
    if backend == "self":
        print(f"# {engine}: self 后端 → profile/worker 随 gen-profiles / cc-apply 物化(projector 不重复投)。")
        return 0
    # ruler backend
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
        return 2  # guard exit: not a failure, an honest degradation when the tool is absent
    root = dest or stage
    if dest:                                   # real projection: place .ruler at the target root, then apply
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
    """Convenience entry for the equipment line: for each ruler-backed engine, build the
    scope manifest and project it. With `dest` it lands in that target root;
    without, it is a dry-run preview. self-backed engines are only annotated."""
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
        hand = eng  # the ruler backend's engine key is the hand
        m = mf.manifest_for_scope(project=project_name, role=role, hand=hand)
        rc = project(m, eng, dest=dest)
        rc_any = rc or rc_any
    return rc_any


def conformance(dest=None):
    """Conformance: really project a scope manifest through ruler into a temp dest and
    assert it arrived (the rules file, .mcp.json and the skills directory appear) —
    proving ruler can serve as a projection backend."""
    import shutil
    import tempfile
    if not ruler_available():
        return None, "ruler 不可用(跳过 conformance)"
    tmp = dest or tempfile.mkdtemp(prefix="oc-ruler-conf-")
    m = mf.manifest_for_scope(project="one-creator", hand="claude-code")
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
    m1 = plan("one-creator")
    m2 = plan("idea-factory")
    cc1 = m1["platforms"].get("claude-code", {})
    cc2 = m2["platforms"].get("claude-code", {})
    if "notebook-gardening" not in cc1.get("skills", []):
        errs.append("plan(one-creator) 应含全局 notebook-gardening skill")
    if "notebook-gardening" not in cc2.get("skills", []):
        errs.append("plan(idea-factory) 也应含全局 notebook-gardening skill")
    if not cc1.get("tools"):
        errs.append("plan 应解析出 tools(全局 tool)")
    if cc1.get("backend") != "ruler":   # the CC equip line runs on the ruler backend
        errs.append(f"claude-code 后端应为 ruler,实为 {cc1.get('backend')!r}")
    if m1["platforms"].get("codex", {}).get("backend") != "ruler":
        errs.append("codex 后端应为 ruler")
    for e in ("claude-code", "codex"):
        if e in m1["platforms"] and m1["platforms"][e]["targets"]["skills_dir"] == "?":
            errs.append(f"{e} 缺原生目标映射(应在 hands.yaml {e}.projection.content)")
    for e in active_engines(include_planned=True):
        if not (((_engines_cfg().get(e) or {}).get("projection") or {}).get("content")):
            errs.append(f"hands.yaml {e} 缺 projection.content(加平台必填)")

    # the unified entry point plus a real .ruler/ output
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
    # ruler present → dry-run rc=0; absent → guard rc=2. Neither crashes.
    mc_cx = mf.manifest_for_scope(project="one-creator", hand="codex")
    rc = project(mc_cx, "codex")
    if rc not in (0, 2):
        errs.append(f"project(codex ruler 后端) 应 0(在场)/2(降级),实 {rc}")

    # Blindness structural invariant: actual Codex equip output, not the global
    # catalog, must exclude the Hermes control-plane MCP and privileged board
    # resources.  The global catalog legitimately declares brain-mcp for Hermes;
    # hand containment at the Manifest boundary is what keeps it out of ruler.
    _priv = []
    for kind, entries in mc_cx["resources"].items():
        for entry in entries:
            name = entry.get("name") if isinstance(entry, dict) else str(entry)
            if any(k in name.lower() for k in
                   ("team_", "plan_commit", "recall_board", "brain-mcp")):
                _priv.append(f"{kind}:{name}")
    if _priv:
        errs.append(f"失明不变式破:Codex equip 含特权/板资源 {_priv}(ruler 不该能投板权限)")

    # conformance: if ruler is present, really project into a temp dest and assert it arrived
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
    print(f"engines(含 planned)={eng} · plan(one-creator).cc skills={len(cc1.get('skills', []))} "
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
