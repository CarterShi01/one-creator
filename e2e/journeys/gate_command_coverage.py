#!/usr/bin/env python3
"""gate_command_coverage.py — 闸 A:命令覆盖闸(M 轴,e2e-persona-simulation-redesign.md §2.5)。

闭集从 `oc_app/capabilities/commands/bodies/*.md` **代码派生**(不是手写清单),
对照 `journeys/m*.sh` 脚本头部 `# uses: <cmd> <cmd> ...` 声明的并集,少一个就红。
新加命令没有真手旅程覆盖 = 这道闸不过。

没有跨手旅程的命令只能凭精确、可执行的替代证据进入 WAIVED；新增命令默认仍会使闸失败。

用法:  gate_command_coverage.py           # 人读输出 + exit code(0=过,1=不过)
       gate_command_coverage.py --json    # 机器读
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
JOURNEYS_DIR = os.path.join(ROOT, "e2e", "journeys")

# 显式豁免:命令 → (理由, 出处)。**每条都要有理由**,不许拿这当垃圾桶
# (同 hand-oc-contact-surface.md §A2a 的纪律:不许往闭集里塞裸串不留判据)。
WAIVED = {
    "adopt": (
        "项目接管是安装期能力，确定性覆盖由 project adoption probe、native install selftest "
        "与 OC App project-adoption application-root contract 共同提供。",
        "distribution/tests/selftest_project_adoption_probe.py; "
        "distribution/tests/selftest_native_install.py; oc_app/tests/check_application_root.py",
    ),
    "oc": (
        "总览命令不写业务状态；命令正文由 capability manifest freshness 与 agent interface gate 校验，"
        "安装/发现链另由 M0 覆盖。",
        "tools/distribution/compile_capability_manifest.py --check; "
        "tools/verification/agent_interface_gate.py; e2e/journeys/m0-onboarding.sh",
    ),
    "runner": (
        "Runner 的机器协议有独立 HTTP 契约与 stale-flow 测试；真实 runner 轴由 live-real-e2e T5 "
        "覆盖，避免在默认 M 轴重复产生外部执行。",
        "oc_app/tests/check_runner_http.py; oc_app/tests/check_runner_stale_flow.py; "
        "e2e/journeys/live-real-e2e.sh",
    ),
    "team": (
        "团队能力已有独立 cases 与 application-root contract；/do 的配队路径也在 M5 间接覆盖。",
        "e2e/cases/team-mgmt.sh; oc_app/tests/check_application_root.py; "
        "e2e/journeys/m2-m7-core-flow.sh",
    ),
}


def real_command_closet(hand="claude-code"):
    if hand != "claude-code":
        raise ValueError(f"unsupported command target: {hand}")
    # Command bodies moved out of distribution into the OC App MCP host during the
    # capability-driven refactor (distribution/entrypoints/specs → here).
    specs = os.path.join(ROOT, "oc_app", "capabilities", "commands", "bodies")
    return sorted(os.path.splitext(name)[0] for name in os.listdir(specs)
                  if name.endswith(".md"))


def declared_coverage():
    covered = set()
    per_file = {}
    for name in sorted(os.listdir(JOURNEYS_DIR)):
        if not (name.startswith("m") and name.endswith(".sh")):
            continue
        path = os.path.join(JOURNEYS_DIR, name)
        with open(path, encoding="utf-8") as f:
            first_lines = [next(f, "") for _ in range(4)]
        m = re.search(r"#\s*uses:\s*(.*)", "".join(first_lines))
        raw = m.group(1) if m else ""
        cmds = set() if raw.lstrip().startswith("(none") else set(raw.split())
        per_file[name] = sorted(cmds)
        covered |= cmds
    return covered, per_file


def main(argv):
    as_json = "--json" in argv
    closet = real_command_closet()
    covered, per_file = declared_coverage()
    missing = sorted(set(closet) - covered)
    hard_missing = [m for m in missing if m not in WAIVED]
    waived_missing = [m for m in missing if m in WAIVED]

    if as_json:
        print(json.dumps({
            "closet": closet, "covered": sorted(covered), "per_file": per_file,
            "missing": missing, "hard_missing": hard_missing,
            "waived": {m: WAIVED[m][0] for m in waived_missing},
        }, ensure_ascii=False, indent=2))
        return 1 if hard_missing else 0

    print(f"命令闭集(oc_app/capabilities/commands/bodies): {len(closet)} 个 —— {', '.join(closet)}")
    print(f"M 轴真手覆盖: {len(covered & set(closet))} 个 —— {', '.join(sorted(covered & set(closet)))}")
    print()
    for name, cmds in per_file.items():
        print(f"  {name:<32} uses: {' '.join(cmds) or '(none)'}")
    print()
    if waived_missing:
        print("已豁免(有理由,不算闸失败):")
        for m in waived_missing:
            reason, src = WAIVED[m]
            print(f"  · /{m} —— {reason}\n    出处:{src}")
        print()
    if hard_missing:
        print(f"✗ 闸不过:{len(hard_missing)} 个命令零覆盖且无豁免 —— {', '.join(hard_missing)}")
        return 1
    print(f"✓ 闸过(覆盖 {len(closet) - len(waived_missing)}/{len(closet)},豁免 {len(waived_missing)} 个)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
