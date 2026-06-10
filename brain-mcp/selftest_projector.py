#!/usr/bin/env python3
"""Offline selftest for `project.sh cc --apply` (ADR 0013 §八 — materialize CC work-mode).
Runs the projector into a TEMP OC_CC_HOME (not real ~/.claude) and asserts what it generated.
No network. Run:  python3 brain-mcp/selftest_projector.py
"""
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
SCRIPT = os.path.join(REPO, "team", "scripts", "project.sh")
results = []


def check(name, cond, detail=""):
    results.append(bool(cond))
    print(("✅" if cond else "❌") + f" {name}" + (f"  — {detail}" if detail else ""))


def read(p):
    return open(p, encoding="utf-8").read() if os.path.exists(p) else ""


def fm_tools(agent_md):
    for line in agent_md.splitlines():
        if line.startswith("tools:"):
            return [t.strip() for t in line[len("tools:"):].split(",")]
    return []


def main():
    if not os.path.exists(SCRIPT):
        print(f"⚠ {SCRIPT} 不存在,跳过"); sys.exit(0)
    home = tempfile.mkdtemp()
    env = dict(os.environ, OC_CC_HOME=home, OC_TS_IP="100.80.85.62")
    r = subprocess.run(["bash", SCRIPT, "cc", "--apply"], env=env,
                       capture_output=True, text=True)
    check("project.sh cc --apply 退出 0", r.returncode == 0, r.stderr[-200:])
    check("打印 brain-mcp 手面注册命令", "claude mcp add --scope user brain-mcp" in r.stdout
          and "100.80.85.62:8930" in r.stdout)

    A = os.path.join(home, "agents")
    # 写角色:dev = write 类(含 Edit/Write/Bash)
    dev = read(os.path.join(A, "dev.md"))
    check("dev.md 生成", bool(dev))
    check("dev = write 工具(Edit/Write/Bash)", set(["Read", "Edit", "Write", "Bash"]) <= set(fm_tools(dev)), str(fm_tools(dev)))
    check("dev 不写 model: tc-code(继承会话,非 Hermes①)", "tc-code" not in dev)
    check("dev 含硬门 BLOCKED 规则 + 无看板工具说明", "BLOCKED" in dev and "没有看板" in dev)
    # 只读+测试:qa = read_test(Bash 有,Edit/Write 无)
    qa = read(os.path.join(A, "qa.md"))
    check("qa = read_test(有 Bash 无 Edit/Write)",
          "Bash" in fm_tools(qa) and "Edit" not in fm_tools(qa) and "Write" not in fm_tools(qa), str(fm_tools(qa)))
    # 纯只读:architect = read_only(无 Bash/Edit)
    arch = read(os.path.join(A, "architect.md"))
    check("architect = read_only(无 Bash/Edit/Write)",
          set(fm_tools(arch)) == {"Read", "Grep", "Glob"}, str(fm_tools(arch)))
    # hand=none 的 cto 不生成
    check("cto(hand=none)不生成 subagent", not os.path.exists(os.path.join(A, "cto.md")))

    # /work 命令
    check("/work 命令已装", "spawn" in read(os.path.join(home, "commands", "work.md")).lower()
          or "my_work" in read(os.path.join(home, "commands", "work.md")))
    # hooks
    ss = os.path.join(home, "hooks", "oc-session-start.sh")
    check("session-start hook 已装 + 可执行", os.path.exists(ss) and os.access(ss, os.X_OK))
    check("report-back hook 已装", os.path.exists(os.path.join(home, "hooks", "oc-report-back.sh")))
    # settings.json hooks
    import json
    s = json.load(open(os.path.join(home, "settings.json"), encoding="utf-8"))
    check("settings.json 接了 SessionStart + Stop hook",
          "SessionStart" in s.get("hooks", {}) and "Stop" in s.get("hooks", {}))

    # 幂等:再跑一次,hook 不重复
    subprocess.run(["bash", SCRIPT, "cc", "--apply"], env=env, capture_output=True, text=True)
    s2 = json.load(open(os.path.join(home, "settings.json"), encoding="utf-8"))
    check("幂等:重复 apply 不重复 hook", len(s2["hooks"]["SessionStart"]) == 1, str(len(s2["hooks"]["SessionStart"])))

    import shutil
    shutil.rmtree(home, ignore_errors=True)
    ok, n = sum(results), len(results)
    print(f"\n== {ok}/{n} checks passed ==")
    sys.exit(0 if ok == n else 1)


if __name__ == "__main__":
    main()
