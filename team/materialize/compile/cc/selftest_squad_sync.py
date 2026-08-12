#!/usr/bin/env python3
"""selftest for squad-sync (cache management) plus squad_gate (the PreToolUse hard
gate). Isolated HOME, no brain.

Under the full-load model, squad-sync manages the cache only (plus the brain, with
a degraded path when it is unreachable), and squad_gate allows/denies Agent/Task
calls against that cache — unconfigured means blocking OC roles. Brain-dependent
happy paths are left to post-deployment e2e.
"""
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SYNC = os.path.join(HERE, "hooks", "lib", "squad-sync.py")
GATE = os.path.join(HERE, "hooks", "lib", "squad_gate.py")
_ok = _fail = 0


def check(name, cond):
    global _ok, _fail
    globals()["_ok" if cond else "_fail"] += 1
    print(f"{'✅' if cond else '❌'} {name}")


def env(home):
    return dict(os.environ, OC_CC_HOME=home, OC_PROJECT="testproj",
               OC_BRAIN_URL="http://127.0.0.1:1/mcp", OC_SQUAD_TIMEOUT="1")


def gate(home, payload):
    """Run squad_gate, returning (decision|None)."""
    r = subprocess.run([sys.executable, GATE], env=env(home), input=json.dumps(payload),
                       capture_output=True, text=True, timeout=15)
    out = (r.stdout or "").strip()
    if not out:
        return None   # silent means allow
    try:
        return json.loads(out)["hookSpecificOutput"]["permissionDecision"]
    except Exception:
        return "?"


def gate_cwd(home, payload, cwd):
    """Run squad_gate without OC_PROJECT, resolving the slug from the cwd anchor."""
    e = env(home)
    e.pop("OC_PROJECT", None)
    r = subprocess.run([sys.executable, GATE], env=e, input=json.dumps(payload),
                       cwd=cwd, capture_output=True, text=True, timeout=15)
    out = (r.stdout or "").strip()
    if not out:
        return None
    try:
        return json.loads(out)["hookSpecificOutput"]["permissionDecision"]
    except Exception:
        return "?"


def main():
    home = tempfile.mkdtemp(prefix="oc-squad-")
    lib = os.path.join(home, "agents-library")
    os.makedirs(lib)
    for r in ("dev", "qa", "security"):
        open(os.path.join(lib, f"{r}.md"), "w").write(f"# {r}\n")

    def sync(*args):
        subprocess.run([sys.executable, SYNC, *args], env=env(home), capture_output=True, text=True, timeout=20)

    def squad():
        try:
            return set(json.load(open(os.path.join(home, ".oc-squad", "testproj.json")))["profiles"])
        except Exception:
            return None

    # 1. enable, degrading to a cache-only write when the brain is unreachable
    sync("enable", "dev", "qa")
    check("enable 降级写缓存 [dev,qa]", squad() == {"dev", "qa"})
    # 2. disable
    sync("disable", "qa")
    check("disable 去掉 qa", squad() == {"dev"})

    # ── Gate decisions ────────────────────────────────────────────────────
    check("门:Agent dev(squad内)→放行", gate(home, {"tool_name": "Agent", "tool_input": {"subagent_type": "dev"}}) is None)
    check("门:Agent qa(OC角色不在squad)→deny", gate(home, {"tool_name": "Agent", "tool_input": {"subagent_type": "qa"}}) == "deny")
    check("门:Agent claude(内置)→放行", gate(home, {"tool_name": "Agent", "tool_input": {"subagent_type": "claude"}}) is None)
    check("门:Bash(非Agent)→放行", gate(home, {"tool_name": "Bash", "tool_input": {"command": "ls"}}) is None)

    # 3. an unconfigured cache blocks every OC role
    os.remove(os.path.join(home, ".oc-squad", "testproj.json"))
    check("选B:未配置 squad → Agent dev 也 deny(就当没 team)",
          gate(home, {"tool_name": "Agent", "tool_input": {"subagent_type": "dev"}}) == "deny")

    # ── Anchor-driven, with the name-collision fix; slug never falls back to
    # git-remote/basename ──────────────────────────────────────────────────
    cdir = os.path.join(home, ".oc-squad")
    os.makedirs(cdir, exist_ok=True)
    json.dump({"profiles": ["dev"]}, open(os.path.join(cdir, "collide.json"), "w"))
    AG = {"tool_name": "Agent", "tool_input": {"subagent_type": "dev"}}
    # a name collision: the directory basename matches an existing cache but has no
    # anchor. The old code would allow it by basename; the new code denies.
    collide = os.path.join(tempfile.mkdtemp(prefix="oc-noanchor-"), "collide")
    os.makedirs(collide)
    # Expects silent (undecided), not deny. The behaviour changed to match the
    #   other gates' "no anchor means hard silence", and the property held here is
    #   unchanged and now more precise: never treat a basename as a slug to look up
    #   someone else's squad. The old deny worked, but it also blocked any directory
    #   that happened to have an agent of the same name, even one never onboarded to
    #   OC. The new behaviour resolves no slug and reads no squad at all, so it
    #   leaks nothing and blocks nothing extra — the gate governs what this OC
    #   project has enabled, not whether this machine happens to have a
    #   same-named agent installed.
    check("撞名修复:无锚目录(basename=collide)**不去解析 slug** → 不判定(不漏别人 squad)",
          gate_cwd(home, AG, collide) is None)
    # with the anchor added, it is an OC project, the slug comes from the anchor,
    # and dev is in that squad, so it allows
    os.makedirs(os.path.join(collide, ".oc"))
    open(os.path.join(collide, ".oc", "project"), "w").write("collide\n")
    check("锚驱动:有 .oc/project=collide → Agent dev 放行(锚=opt-in)",
          gate_cwd(home, AG, collide) is None)
    # the retired flat anchor is no longer recognized, so it reads as not an OC
    # project and OC roles are denied
    flat = tempfile.mkdtemp(prefix="oc-flat-")
    open(os.path.join(flat, ".oc-project"), "w").write("collide\n")
    # the retired anchor is equivalent to no anchor, so silent, not deny
    check("旧锚退役:.oc-project=collide 不再认 → 等价无锚 → 不判定",
          gate_cwd(home, AG, flat) is None)
    # a completely anchor-less directory reads as not an OC project, so OC roles are denied
    bare = tempfile.mkdtemp(prefix="oc-bare-")
    # hard isolation is now non-involvement rather than deny — a non-OC project is
    # simply not this gate's business
    check("无锚目录 → 非 OC 项目 → 不判定(gate 不介入,不是 deny)",
          gate_cwd(home, AG, bare) is None)

    # ── The gate prefers <cwd>/.oc/squad.json (anchor == slug), falling back to
    # the legacy path ─────────────────────────────────────────────────────
    ocp = tempfile.mkdtemp(prefix="oc-ocp-")
    os.makedirs(os.path.join(ocp, ".oc"))
    open(os.path.join(ocp, ".oc", "project"), "w").write("ocp\n")
    json.dump({"profiles": ["dev"]}, open(os.path.join(ocp, ".oc", "squad.json"), "w"))   # .oc/ has dev
    json.dump({"profiles": []}, open(os.path.join(cdir, "ocp.json"), "w"))                  # the legacy cache is empty, a conflicting value
    check("ADR 0041:.oc/squad.json 优先于旧缓存(dev 在 .oc/、旧缓存空 → 放行 = 读了 .oc/)",
          gate_cwd(home, AG, ocp) is None)
    # anchor != slug (an OC_PROJECT override): that .oc/ is not read; falls back
    # to the legacy cache, preventing a read/write into the wrong project
    e = env(home); e["OC_PROJECT"] = "ocp"   # slug=ocp, but cwd has no anchor, so ocp/.oc/ must not be read
    import subprocess as _sp
    r = _sp.run([sys.executable, GATE], env=e, cwd=bare, input=json.dumps(AG), capture_output=True, text=True, timeout=15)
    dec = (lambda o: json.loads(o)["hookSpecificOutput"]["permissionDecision"] if o else None)((r.stdout or "").strip())
    check("OC_PROJECT 覆盖但 cwd 无匹配锚 → 回旧缓存(此处旧缓存空 → deny)", dec == "deny")

    # ── Unified gating for mcp / skill, end to end through the CC adapter ────
    # The managed set comes from resources.{mcp,skill}; the squad comes from squad.json.
    proj = tempfile.mkdtemp(prefix="oc-0050-")
    os.makedirs(os.path.join(proj, ".oc"))
    open(os.path.join(proj, ".oc", "project"), "w").write("p50\n")
    json.dump({"resources": {
        "mcp": [{"name": "a-browser"}, {"name": "a-cu"}],
        "skill": [{"name": "build-smoke"}, {"name": "software-development"}],
    }}, open(os.path.join(proj, ".oc", "team.json"), "w"))
    json.dump({"profiles": [], "skills": [], "mcp": ["a-browser"], "plugins": []},
              open(os.path.join(proj, ".oc", "squad.json"), "w"))
    MCP_ON = {"tool_name": "mcp__a-browser__browser_navigate", "tool_input": {}}
    MCP_OFF = {"tool_name": "mcp__a-cu__click", "tool_input": {}}
    MCP_NONOC = {"tool_name": "mcp__brain-mcp__work_next", "tool_input": {}}
    check("mcp 门:a-browser 在 squad → 放行", gate_cwd(home, MCP_ON, proj) is None)
    check("mcp 门:a-cu OC管辖未开 → deny", gate_cwd(home, MCP_OFF, proj) == "deny")
    check("mcp 门:brain-mcp 非 OC 管辖 → 放行(不误伤工作环)", gate_cwd(home, MCP_NONOC, proj) is None)
    # skill's permissive default: an empty squad.skills allows, protecting a role's bundled skills
    SK = {"tool_name": "Skill", "tool_input": {"skill": "software-development"}}
    check("skill 门:squad.skills 空 → software-development 放行(采纳前宽)", gate_cwd(home, SK, proj) is None)
    # once any skill is adopted (squad.skills non-empty), an unenabled one denies
    json.dump({"profiles": [], "skills": ["build-smoke"], "mcp": ["a-browser"], "plugins": []},
              open(os.path.join(proj, ".oc", "squad.json"), "w"))
    check("skill 门:已采纳(skills=[build-smoke])→ 未开的 software-development deny", gate_cwd(home, SK, proj) == "deny")
    check("skill 门:已采纳 → build-smoke 自身放行", gate_cwd(home, {"tool_name": "Skill", "tool_input": {"skill": "build-smoke"}}, proj) is None)
    # a missing team.json means an empty managed set, so it allows (fail-open, never blocking by accident)
    noTeam = tempfile.mkdtemp(prefix="oc-noteam-")
    os.makedirs(os.path.join(noTeam, ".oc"))
    open(os.path.join(noTeam, ".oc", "project"), "w").write("nt\n")
    check("无 team.json → mcp 管辖集空 → a-browser 放行(fail-open)", gate_cwd(home, MCP_ON, noTeam) is None)

    print(f"\n== {_ok}/{_ok + _fail} checks passed ==")
    return 1 if _fail else 0


if __name__ == "__main__":
    sys.exit(main())
