#!/usr/bin/env python3
"""Offline selftest for `project.sh cc --apply` (materializes the CC
work-mode setup). Runs the projector into a TEMP OC_CC_HOME (not the
real ~/.claude) and asserts what it generated. No network. Run:
python3 brain-mcp/selftest_projector.py
"""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))  # restructure: tests/→brain-mcp→repo
sys.path.insert(0, os.path.dirname(HERE)); import _paths  # noqa: F401,E402  (restructure: puts subdirectories on sys.path)
SCRIPT = os.path.join(REPO, "team", "materialize", "compile", "dispatch.sh")
results = []


def check(name, cond, detail=""):
    results.append(bool(cond))
    print(("✅" if cond else "❌") + f" {name}" + (f"  — {detail}" if detail else ""))


def read(p):
    return open(p, encoding="utf-8").read() if os.path.exists(p) else ""


def repo_head():
    try:
        r = subprocess.run(["git", "-C", REPO, "rev-parse", "HEAD"],
                           capture_output=True, text=True)
    except Exception:
        return ""
    return r.stdout.strip() if r.returncode == 0 else ""


def fm_tools(agent_md):
    for line in agent_md.splitlines():
        if line.startswith("tools:"):
            return [t.strip() for t in line[len("tools:"):].split(",")]
    return []


def expected_hooks_by_event():
    """Derive expected installed hooks per CC event from the unified capability catalog
    (flat-artifact-kinds: hook is a first-class kind, resolved hand-global via emit.py).
    Anti-drift: don't hardcode counts — track whatever the registry declares enabled+global for
    claude-code; map platform-neutral intent→CC event like the CC adapter does."""
    sys.path.insert(0, os.path.join(REPO, "team"))   # the shared materialize gate
    from materialize import api
    _emit = api.emit
    INTENT_TO_CC_EVENT = {"session-start": "SessionStart", "periodic-nudge": "UserPromptSubmit",
                          "post-turn": "PostToolUse", "pre-tool": "PreToolUse"}
    out = {}
    for h in _emit.hooks_for_hand("claude-code"):   # already filters enabled + hand
        if h.get("scope", "global") != "global":
            continue
        ev, nm = INTENT_TO_CC_EVENT.get(h.get("intent")), h.get("name")
        if ev and nm:
            out.setdefault(ev, []).append(nm)
    return out


def main():
    if not os.path.exists(SCRIPT):
        print(f"⚠ {SCRIPT} 不存在,跳过"); sys.exit(0)
    home = tempfile.mkdtemp()
    # CLAUDE_CONFIG_DIR=home: keeps `claude mcp add`'s writes inside the tempdir too, so the real ~/.claude.json is never touched.
    head = repo_head()
    env = dict(os.environ, OC_CC_HOME=home, CLAUDE_CONFIG_DIR=home,
               OC_HOME=os.path.join(home, "oc-home"), OC_TS_IP="100.80.85.62",
               PYTHON=os.environ.get("PYTHON") or sys.executable)
    # This is an offline materialization test.  Registration is an external
    # side effect and must not make the hard gate depend on a host-installed CLI.
    env["OC_SKIP_MCP_REGISTER"] = "1"
    if not head:
        # the core container mounts a source-code view and usually has no .git; still gives the version stamp a stable, non-empty value.
        env["OC_HARNESS_VERSION"] = "test-harness-version"
    r = subprocess.run(["bash", SCRIPT, "cc", "--apply"], env=env,
                       capture_output=True, text=True)
    check("project.sh cc --apply 退出 0", r.returncode == 0, r.stderr[-200:])
    # if claude is present -> the project script runs registration
    # directly and echoes the URL; if absent (a bare CI host) -> it
    # prints the `claude mcp add` command for manual execution instead.
    # Both branches include brain-mcp plus the cockpit's default URL
    # (:8932; a remote hand sets OC_BRAIN_PORT=8930), verified by URL so
    # the check is robust to either environment.
    check("brain-mcp 座舱默认注册(:8932)出现在输出",
          "brain-mcp" in r.stdout and "100.80.85.62:8932/mcp" in r.stdout, r.stdout[-200:])

    A = os.path.join(home, "agents")
    # write role: dev = the write category (includes Edit/Write/Bash)
    dev = read(os.path.join(A, "dev.md"))
    check("dev.md 生成", bool(dev))
    check("dev = write 工具(Edit/Write/Bash)", set(["Read", "Edit", "Write", "Bash"]) <= set(fm_tools(dev)), str(fm_tools(dev)))
    check("dev 不写 model: tc-code(继承会话,非 Hermes①)", "tc-code" not in dev)
    # profile files are pure specs, **with no card-narrowing shell** (the old gate text has been removed; there's no board-tool description here -- card scope is injected by /work spawn instead).
    check("dev 是纯 spec(无'这一张卡'/'没有看板'卡语言)", "这一张卡" not in dev and "没有看板" not in dev)
    check("dev 含角色身份 + 职责边界", "「dev」" in dev and "职责与边界" in dev)
    # read-only plus testing: qa = read_test (has Bash, no Edit/Write)
    qa = read(os.path.join(A, "qa.md"))
    check("qa = read_test(有 Bash 无 Edit/Write)",
          "Bash" in fm_tools(qa) and "Edit" not in fm_tools(qa) and "Write" not in fm_tools(qa), str(fm_tools(qa)))
    # pure read-only: architect = read_only (no Bash/Edit)
    arch = read(os.path.join(A, "architect.md"))
    check("architect = read_only(无 Bash/Edit/Write)",
          set(fm_tools(arch)) == {"Read", "Grep", "Glob"}, str(fm_tools(arch)))
    # cto, with hand=none, is not generated
    check("cto(hand=none)不生成 subagent", not os.path.exists(os.path.join(A, "cto.md")))

    # commands: six primary entries + four explicit domain entries
    check("/do 命令已装", "一次摊开" in read(os.path.join(home, "commands", "do.md"))
          and "没有 `new` / `plan` / `items` 子命令" in read(os.path.join(home, "commands", "do.md")))
    check("/next 命令已装(含 team draft 收件/审批)",
          "现在轮到你什么" in read(os.path.join(home, "commands", "next.md"))
          and "没有 `enable` / `disable` / `discuss`" in read(os.path.join(home, "commands", "next.md"))
          and "team_draft_list(status=pending" in read(os.path.join(home, "commands", "next.md"))
          and "approval_prepare(source=\"command:/next\"" in read(os.path.join(home, "commands", "next.md")))
    check("/team 命令已装(显式团队域入口)", "显式域命令" in read(os.path.join(home, "commands", "team.md"))
          and "team://surface/{project}" in read(os.path.join(home, "commands", "team.md")))
    check("/work 命令已装(显式工作域入口)", "显式域命令" in read(os.path.join(home, "commands", "work.md"))
          and "team://surface/{project}" in read(os.path.join(home, "commands", "work.md")))
    check("/project 命令已装(显式项目域入口)", "Project 域入口" in read(os.path.join(home, "commands", "project.md"))
          and "project://index" in read(os.path.join(home, "commands", "project.md")))
    check("/ocgoal 命令已装(显式目标域入口)", "OC 目标一等对象" in read(os.path.join(home, "commands", "ocgoal.md"))
          and "goal://focus" in read(os.path.join(home, "commands", "ocgoal.md")))
    # runner: unconditionally laid down at ~/.oc/runner/ on every apply, but defaults to enabled:false
    runner_home = os.path.join(env["OC_HOME"], "runner")
    check("runner 目录已铺", os.path.isdir(runner_home))
    check("runner 主体已铺", os.path.isfile(os.path.join(runner_home, "oc_runner.py")))
    check("runner package 已铺", os.path.isfile(os.path.join(runner_home, "oc_runner", "cli.py")))
    runner_cfg = read(os.path.join(env["OC_HOME"], "runner.yaml"))
    check("runner 默认配置已写且 enabled:false", "enabled: false" in runner_cfg)
    check("runner 默认配置 ACP-first", "engine: hermes" in runner_cfg and "driver: hermes-acp" in runner_cfg)
    # hooks
    ss = os.path.join(home, "hooks", "oc-session-start.sh")
    check("session-start hook 已装 + 可执行", os.path.exists(ss) and os.access(ss, os.X_OK))
    check("board-feedback hook 已装", os.path.exists(os.path.join(home, "hooks", "oc-board-feedback.sh")))
    check("report-back hook 已退役:不再安装", not os.path.exists(os.path.join(home, "hooks", "oc-report-back.sh")))
    # settings.json hooks are registry-driven (anti-drift: expected
    # counts are derived from hooks.yaml's intent->event mapping, never
    # hardcoded; adding/removing a hook in hooks.yaml is automatically
    # tracked by this test). Stop doesn't support additionalContext, so
    # everything lives under SessionStart/UserPromptSubmit instead.
    import json
    EXP = expected_hooks_by_event()
    exp_ss, exp_ups = EXP.get("SessionStart", []), EXP.get("UserPromptSubmit", [])
    s = json.load(open(os.path.join(home, "settings.json"), encoding="utf-8"))
    ss_cmds = json.dumps(s["hooks"].get("SessionStart", []), ensure_ascii=False)
    ups_cmds = json.dumps(s["hooks"].get("UserPromptSubmit", []), ensure_ascii=False)
    check(f"settings.json SessionStart 含全部 {len(exp_ss)} 个 oc hook(hooks.yaml registry 驱动)",
          all(f"oc-{n}.sh" in ss_cmds for n in exp_ss)
          and len(s["hooks"].get("SessionStart", [])) == len(exp_ss), f"expect {exp_ss}")
    check("settings.json UserPromptSubmit 含全部 registry 声明的 hook",
          all(f"oc-{n}.sh" in ups_cmds for n in exp_ups)
          and len(s["hooks"].get("UserPromptSubmit", [])) == len(exp_ups), f"expect {exp_ups}")
    check("settings.json 无 Stop hook(additionalContext 对 Stop 非法,已全移 SessionStart/UserPromptSubmit)",
          not s["hooks"].get("Stop"))
    check("reflux-deposit hook 已退役:settings 不再安装 OC 自定义学习提醒",
          "oc-reflux-deposit.sh" not in ups_cmds)
    check("equip-gap disabled:settings 不安装能力缺口预留 hook",
          "oc-equip-gap.sh" not in json.dumps(s["hooks"], ensure_ascii=False))

    # version stamp (guards against cross-machine drift): oc/harness-version carries sha/repo/agents (hand-global stamps live under ~/.claude/oc/)
    vp = os.path.join(home, "oc", "harness-version")
    check("写版本戳 oc/harness-version", os.path.exists(vp))
    if os.path.exists(vp):
        vs = json.load(open(vp, encoding="utf-8"))
        check("版本戳含 sha + repo + agents 列表",
              bool(vs.get("sha")) and bool(vs.get("repo")) and isinstance(vs.get("agents"), list) and len(vs["agents"]) > 0,
              str({k: vs.get(k) for k in ("sha", "repo")}))

    # additionalContext hooks must be executable shell, not just present in settings.
    ss_path = os.path.join(home, "hooks", "oc-session-start.sh")
    henv = dict(env, HOME=home, OC_SESSION="1")   # only triggers under an OC session (a gate); the drift test needs this set
    r_clean = subprocess.run(["bash", ss_path], env=henv, capture_output=True, text=True)
    if r_clean.returncode == 0 and not r_clean.stdout.strip():
        clean_ok = True
    else:
        try:
            c_clean = json.loads(r_clean.stdout)["hookSpecificOutput"]["additionalContext"]
            clean_ok = "声明已变" not in c_clean
        except Exception:
            clean_ok = False
    check("hook 无漂移时:空输出或合法 JSON 且无告警", clean_ok and r_clean.returncode == 0, r_clean.stderr[-120:])
    check("equip-suggest hook 已下线:不再安装 UserPromptSubmit 装备提醒",
          not os.path.exists(os.path.join(home, "hooks", "oc-equip-suggest.sh"))
          and not os.path.exists(os.path.join(home, "hooks", "oc-equip-init.sh")))
    check("equip-gap disabled:hook 文件不落盘",
          not os.path.exists(os.path.join(home, "hooks", "oc-equip-gap.sh")))
    if os.path.exists(vp) and head:
        vs = json.load(open(vp, encoding="utf-8")); vs["sha"] = "deadbeef" + (vs["sha"] or "")[8:]
        json.dump(vs, open(vp, "w"))
        r_drift = subprocess.run(["bash", ss_path], env=henv, capture_output=True, text=True)
        try:
            c_drift = json.loads(r_drift.stdout)["hookSpecificOutput"]["additionalContext"]
            drift_ok = "声明已变" in c_drift
        except Exception:
            drift_ok = False
        check("hook 漂移时:合法 JSON 且含『声明已变』告警", drift_ok)
    else:
        check("hook 漂移时:容器无 .git → 跳过本地 HEAD 比对", True, f"repo={REPO}")
    # re-materializing restores the stamp (used by the following idempotency check)
    subprocess.run(["bash", SCRIPT, "cc", "--apply"], env=env, capture_output=True, text=True)

    # idempotent: running it again doesn't duplicate hooks (SessionStart stays stable at the count declared in the registry)
    subprocess.run(["bash", SCRIPT, "cc", "--apply"], env=env, capture_output=True, text=True)
    s2 = json.load(open(os.path.join(home, "settings.json"), encoding="utf-8"))
    check(f"幂等:重复 apply SessionStart 稳定为 {len(exp_ss)} 个 hook(不重复)",
          len(s2["hooks"]["SessionStart"]) == len(exp_ss), str(len(s2["hooks"]["SessionStart"])))
    # prune: simulates a leftover old oc Stop hook -> a subsequent apply should clean it up (converges to the registry, fixing this schema migration)
    s2["hooks"].setdefault("Stop", []).append(
        {"hooks": [{"type": "command", "command": os.path.join(home, "hooks", "oc-report-back.sh")}]})
    json.dump(s2, open(os.path.join(home, "settings.json"), "w", encoding="utf-8"), ensure_ascii=False)
    subprocess.run(["bash", SCRIPT, "cc", "--apply"], env=env, capture_output=True, text=True)
    s3 = json.load(open(os.path.join(home, "settings.json"), encoding="utf-8"))
    check(f"prune:旧 oc Stop hook 残留被清(收敛 registry,只剩 SessionStart×{len(exp_ss)})",
          not s3["hooks"].get("Stop") and len(s3["hooks"]["SessionStart"]) == len(exp_ss))

    # -- project-level profile scoping: a roster entry's project:<slug> -> deployed/visible only for that project --
    import shutil as _sh, yaml as _yaml, sys as _sys
    _sys.path.insert(0, os.path.join(REPO, "team"))   # the shared materialize gate
    from materialize import api
    rres = api.resolver
    roster = rres.load_roster(os.path.join(REPO, "team", "core", "roster.yaml")) or {}
    _pv = [rres.role_view(rr, roster) for rr in (roster.get("roles") or [])]
    proj_roles = [(v["name"], v["project"]) for v in _pv
                  if v["project"] != "*" and v["hand"] != "hermes"]
    check("roster 至少有一个项目级 profile(带 project: 标签)", len(proj_roles) > 0, str(proj_roles))
    for nm, slug in proj_roles:
        h_in, h_out = tempfile.mkdtemp(), tempfile.mkdtemp()
        for h, pj in ((h_in, slug), (h_out, "__no_such_project__")):
            # CLAUDE_CONFIG_DIR=h(同上文 home 那份隔离):没有它,`claude mcp add` 会绕过
            # OC_CC_HOME 直接写真实 ~/.claude.json —— 曾用 OC_TS_IP="x" 实测把开发机的真
            # brain-mcp 注册炸成 http://x:8932/mcp 死端点(2026-08-12 实测复现)。
            subprocess.run(["bash", SCRIPT, "cc", "--apply"],
                           env=dict(os.environ, OC_SKIP_MCP_REGISTER="1", OC_CC_HOME=h, CLAUDE_CONFIG_DIR=h,
                                    OC_PROJECT=pj, OC_TS_IP="x"),
                           capture_output=True, text=True)
        in_p = os.path.exists(os.path.join(h_in, "agents", f"{nm}.md"))
        out_p = os.path.exists(os.path.join(h_out, "agents", f"{nm}.md"))
        glob_p = os.path.exists(os.path.join(h_out, "agents", "dev.md"))
        check(f"项目级 '{nm}' 只在 project={slug} 部署(别处 prune)", in_p and not out_p, f"in={in_p} other={out_p}")
        check("全局角色(dev)在别的项目仍部署(prune 不误伤全局)", glob_p)
        _sh.rmtree(h_in, ignore_errors=True); _sh.rmtree(h_out, ignore_errors=True)

    shutil.rmtree(home, ignore_errors=True)
    ok, n = sum(results), len(results)
    print(f"\n== {ok}/{n} checks passed ==")
    sys.exit(0 if ok == n else 1)


if __name__ == "__main__":
    main()
