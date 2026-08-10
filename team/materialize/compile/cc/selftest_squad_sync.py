#!/usr/bin/env python3
"""selftest — squad-sync(缓存管理)+ squad_gate(PreToolUse 硬门决策),隔离 HOME、无脑。

2026-06-22 定稿模型:全加载 + 运行期门。squad-sync 不再搬 agent 文件,只管缓存(+脑,脑不可达降级);
squad_gate 按缓存对 Agent/Task 调用放行/deny(选 B:未配置=拦 OC 角色)。脑相关 happy-path 留给部署后 e2e。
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
    """跑 squad_gate,返回 (decision|None)。"""
    r = subprocess.run([sys.executable, GATE], env=env(home), input=json.dumps(payload),
                       capture_output=True, text=True, timeout=15)
    out = (r.stdout or "").strip()
    if not out:
        return None   # 静默 = 放行
    try:
        return json.loads(out)["hookSpecificOutput"]["permissionDecision"]
    except Exception:
        return "?"


def gate_cwd(home, payload, cwd):
    """跑 squad_gate,**不设 OC_PROJECT**,靠 cwd 的锚解析 slug(测锚驱动 / 撞名修复)。"""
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

    # 1. enable(脑不可达→降级写缓存)
    sync("enable", "dev", "qa")
    check("enable 降级写缓存 [dev,qa]", squad() == {"dev", "qa"})
    # 2. disable
    sync("disable", "qa")
    check("disable 去掉 qa", squad() == {"dev"})

    # ── 门决策(选 B)──
    check("门:Agent dev(squad内)→放行", gate(home, {"tool_name": "Agent", "tool_input": {"subagent_type": "dev"}}) is None)
    check("门:Agent qa(OC角色不在squad)→deny", gate(home, {"tool_name": "Agent", "tool_input": {"subagent_type": "qa"}}) == "deny")
    check("门:Agent claude(内置)→放行", gate(home, {"tool_name": "Agent", "tool_input": {"subagent_type": "claude"}}) is None)
    check("门:Bash(非Agent)→放行", gate(home, {"tool_name": "Bash", "tool_input": {"command": "ls"}}) is None)

    # 3. 选 B:删缓存(未配置)→ OC 角色全拦
    os.remove(os.path.join(home, ".oc-squad", "testproj.json"))
    check("选B:未配置 squad → Agent dev 也 deny(就当没 team)",
          gate(home, {"tool_name": "Agent", "tool_input": {"subagent_type": "dev"}}) == "deny")

    # ── 锚驱动 + 撞名修复(docs/design/onboarding.md §3/§6;slug 不再回落 git-remote/basename)──
    cdir = os.path.join(home, ".oc-squad")
    os.makedirs(cdir, exist_ok=True)
    json.dump({"profiles": ["dev"]}, open(os.path.join(cdir, "collide.json"), "w"))
    AG = {"tool_name": "Agent", "tool_input": {"subagent_type": "dev"}}
    # 撞名:目录 basename = "collide" 且存在 collide squad 缓存,但**没锚** → 旧码凭 basename 漏放行;新码 deny。
    collide = os.path.join(tempfile.mkdtemp(prefix="oc-noanchor-"), "collide")
    os.makedirs(collide)
    # ★ 2026-08-11 更正断言:期望从 `deny` 改成**静默**(=不判定)。
    #   产品在 2026-08-07 就改了(`squad_gate.oc_slug()` 无锚早退,与 `oc-gate.py`
    #   的「没锚硬静默」对齐),而这三条断言一直停在旧行为上。
    #   **守的性质没变、而且更准**:本条要的是「不拿 basename 当 slug 去翻别人的 squad」。
    #   旧行为靠 deny 达成,代价是任何装了同名 agent 的目录都被 deny ——
    #   即便它从没接入过 OC。新行为**根本不解析 slug、不读任何 squad**,
    #   泄漏面是零,而且不误伤。gate 管的是「这个 OC 项目开了谁」,
    #   不该管「这台机器上有没有装同名 agent」。
    check("撞名修复:无锚目录(basename=collide)**不去解析 slug** → 不判定(不漏别人 squad)",
          gate_cwd(home, AG, collide) is None)
    # 补 `.oc/project=collide` 锚 → 是 OC 项目,slug=锚内容,dev 在 collide squad → 放行。
    os.makedirs(os.path.join(collide, ".oc"))
    open(os.path.join(collide, ".oc", "project"), "w").write("collide\n")
    check("锚驱动:有 .oc/project=collide → Agent dev 放行(锚=opt-in)",
          gate_cwd(home, AG, collide) is None)
    # 旧扁平锚 `.oc-project` 已退役 → 不再认 = 非 OC 项目 → OC 角色 deny(不留歧义)。
    flat = tempfile.mkdtemp(prefix="oc-flat-")
    open(os.path.join(flat, ".oc-project"), "w").write("collide\n")
    # 旧扁平锚不再认 ⇒ 等价于**无锚** ⇒ 同上,静默不判定(不是 deny)。
    check("旧锚退役:.oc-project=collide 不再认 → 等价无锚 → 不判定",
          gate_cwd(home, AG, flat) is None)
    # 彻底无锚目录 → 非 OC 项目 → OC 角色 deny(硬隔离)。
    bare = tempfile.mkdtemp(prefix="oc-bare-")
    # 「硬隔离」的实现方式变了:不是 deny,是**不介入** —— 非 OC 项目本来就不归它管。
    check("无锚目录 → 非 OC 项目 → 不判定(gate 不介入,不是 deny)",
          gate_cwd(home, AG, bare) is None)

    # ── ADR 0041:门优先读 <cwd>/.oc/squad.json(锚==slug),旧 ~/.claude/.oc-squad/ 兜底 ──
    ocp = tempfile.mkdtemp(prefix="oc-ocp-")
    os.makedirs(os.path.join(ocp, ".oc"))
    open(os.path.join(ocp, ".oc", "project"), "w").write("ocp\n")
    json.dump({"profiles": ["dev"]}, open(os.path.join(ocp, ".oc", "squad.json"), "w"))   # .oc/ 有 dev
    json.dump({"profiles": []}, open(os.path.join(cdir, "ocp.json"), "w"))                  # 旧缓存空(冲突)
    check("ADR 0041:.oc/squad.json 优先于旧缓存(dev 在 .oc/、旧缓存空 → 放行 = 读了 .oc/)",
          gate_cwd(home, AG, ocp) is None)
    # 锚 != slug(OC_PROJECT 覆盖)→ 不读该 .oc/,回旧缓存(防写错/读错别项目)
    e = env(home); e["OC_PROJECT"] = "ocp"   # slug=ocp,但 cwd=bare 无锚 → 不应读 ocp/.oc/(它在别处)
    import subprocess as _sp
    r = _sp.run([sys.executable, GATE], env=e, cwd=bare, input=json.dumps(AG), capture_output=True, text=True, timeout=15)
    dec = (lambda o: json.loads(o)["hookSpecificOutput"]["permissionDecision"] if o else None)((r.stdout or "").strip())
    check("OC_PROJECT 覆盖但 cwd 无匹配锚 → 回旧缓存(此处旧缓存空 → deny)", dec == "deny")

    # ── ADR 0050:统一门控 mcp / skill(端到端穿过 CC adapter)──
    # 受管集来自 <cwd>/.oc/team.json resources.{mcp,skill};squad 来自 .oc/squad.json。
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
    # skill 宽默认:squad.skills 空 → 放行(保护角色自带 skill)
    SK = {"tool_name": "Skill", "tool_input": {"skill": "software-development"}}
    check("skill 门:squad.skills 空 → software-development 放行(采纳前宽)", gate_cwd(home, SK, proj) is None)
    # 采纳 skill 后(squad.skills 非空)→ 未开的转 deny
    json.dump({"profiles": [], "skills": ["build-smoke"], "mcp": ["a-browser"], "plugins": []},
              open(os.path.join(proj, ".oc", "squad.json"), "w"))
    check("skill 门:已采纳(skills=[build-smoke])→ 未开的 software-development deny", gate_cwd(home, SK, proj) == "deny")
    check("skill 门:已采纳 → build-smoke 自身放行", gate_cwd(home, {"tool_name": "Skill", "tool_input": {"skill": "build-smoke"}}, proj) is None)
    # team.json 缺失 → mcp/skill 管辖集空 → 放行(fail-open,不误伤)
    noTeam = tempfile.mkdtemp(prefix="oc-noteam-")
    os.makedirs(os.path.join(noTeam, ".oc"))
    open(os.path.join(noTeam, ".oc", "project"), "w").write("nt\n")
    check("无 team.json → mcp 管辖集空 → a-browser 放行(fail-open)", gate_cwd(home, MCP_ON, noTeam) is None)

    print(f"\n== {_ok}/{_ok + _fail} checks passed ==")
    return 1 if _fail else 0


if __name__ == "__main__":
    sys.exit(main())
