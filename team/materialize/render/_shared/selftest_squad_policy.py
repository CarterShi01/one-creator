#!/usr/bin/env python3
"""selftest — squad_policy.py(hand-neutral 策略内核,ADR 0050)。纯函数、零 I/O、零平台。

验放行优先级 + 每 kind 强度(DENY_WHEN_KIND_EMPTY):
  · 非 OC 资源永远放行(不误伤 brain-mcp / 内置 skill / 通用 agent)
  · 已 enable 放行 / OC 管辖未开 → 严 kind(profile/mcp)deny、宽 kind(skill)采纳前放行采纳后 deny
  · cc-plugin / 未知 kind / 空 ref → passthrough
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import squad_policy as P

_ok = _fail = 0


def check(name, cond):
    global _ok, _fail
    globals()["_ok" if cond else "_fail"] += 1
    print(f"{'✅' if cond else '❌'} {name}")


def d(kind, name, squad, managed):
    return P.decide(P.ResourceRef(kind, name), squad, managed).decision


def main():
    MGD = {"profile": {"dev", "qa"}, "mcp": {"a-browser", "a-cu"}, "skill": {"software-development", "build-smoke"}}

    # ── 1. 非 OC 资源:永远放行(核心不变式)──
    check("非 OC mcp(brain-mcp)→ allow", d("mcp", "brain-mcp", {}, MGD) == P.ALLOW)
    check("非 OC profile(claude 内置)→ allow", d("profile", "claude", {}, MGD) == P.ALLOW)
    check("非 OC skill(内置/插件未登记)→ allow", d("skill", "some-builtin", {}, MGD) == P.ALLOW)

    # ── 2. 已 enable:放行 ──
    check("profile dev 已开 → allow", d("profile", "dev", {"profiles": ["dev"]}, MGD) == P.ALLOW)
    check("mcp a-browser 已开 → allow", d("mcp", "a-browser", {"mcp": ["a-browser"]}, MGD) == P.ALLOW)
    check("skill 已开 → allow", d("skill", "build-smoke", {"skills": ["build-smoke"]}, MGD) == P.ALLOW)

    # ── 3. 严 kind(profile/mcp):OC 管辖但本项目没开 → deny(含 squad 空=选 B)──
    check("profile qa OC管辖未开 → deny", d("profile", "qa", {"profiles": ["dev"]}, MGD) == P.DENY)
    check("profile 空 squad → dev 也 deny(选 B)", d("profile", "dev", {}, MGD) == P.DENY)
    check("mcp a-cu OC管辖未开 → deny", d("mcp", "a-cu", {"mcp": ["a-browser"]}, MGD) == P.DENY)
    check("mcp 空 squad → a-browser deny(opt-in)", d("mcp", "a-browser", {}, MGD) == P.DENY)

    # ── 4. 宽 kind(skill):采纳前(squad 空)放行,采纳后(非空)对未开的 deny ──
    check("skill 空 squad → software-development 放行(采纳前宽,保护角色自带)",
          d("skill", "software-development", {}, MGD) == P.ALLOW)
    check("skill 空 squad(skills 键缺失)→ 放行",
          d("skill", "build-smoke", {"profiles": ["dev"]}, MGD) == P.ALLOW)
    check("skill 已采纳(squad.skills 非空)→ 未开的 software-development deny(转严)",
          d("skill", "software-development", {"skills": ["build-smoke"]}, MGD) == P.DENY)

    # ── 5. 不可门控 / 空 ref → passthrough ──
    check("cc-plugin → passthrough(不运行期门控)", d("cc-plugin", "superpowers/superpowers", {}, MGD) == P.ALLOW)
    check("未知 kind → passthrough", d("toolset", "x", {}, MGD) == P.ALLOW)
    check("空 name → passthrough", P.decide(P.ResourceRef("profile", ""), {}, MGD).decision == P.ALLOW)
    check("None ref → passthrough", P.decide(None, {}, MGD).decision == P.ALLOW)

    # ── 6. KIND_TO_KEY 与 brain-mcp squad_api 对齐(单一真相)──
    check("KIND_TO_KEY 覆盖四 kind", set(P.KIND_TO_KEY) == {"profile", "skill", "mcp", "cc-plugin"})
    check("enabled_names 容错缺键=空", P.enabled_names({}, "mcp") == set())

    print(f"\n== {_ok}/{_ok + _fail} checks passed ==")
    return 1 if _fail else 0


if __name__ == "__main__":
    sys.exit(main())
