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

    print(f"\n== {_ok}/{_ok + _fail} checks passed ==")
    return 1 if _fail else 0


if __name__ == "__main__":
    sys.exit(main())
