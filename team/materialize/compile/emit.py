#!/usr/bin/env python3
"""emit.py — flat-artifact-kinds:command / hook 的 hand-global 解析 + capability-matrix 策略层。

打平后,command/hook 与 skill/mcp/cc-plugin 同注册进 capability catalog,但**解析作用域不同**:
skill/mcp/cc-plugin 是 per-subagent 能力(走 roster_resolver.resolve_resources,per-role);
command/hook 是**每手全局面 / plumbing**(装一次全手可见)→ 走 **hand-global** 解析(本模块),
不进 RESOURCE_KINDS、不污染 per-role profile。理由见 docs/design/flat-artifact-kinds.md §4。

本模块 = hand-neutral【决策层】(单一"什么 + 何策略"真相):
  · commands_for_hand(hand) / hooks_for_hand(hand)  —— hand-global 清单(复用 resources_in_scope)
  · emit_strategy(hand, kind)                       —— 'native' | 'degrade' | 'skip'(读 hands.yaml capability-matrix)

平台**机制**留在各 adapter(cc/apply.sh native emit;codex/apply.sh degrade),守 apply.sh 头部不变式
"加一路平台 = 它的 adapter 自己决定怎么实现"。本模块只给清单 + 策略,不碰各平台落盘细节。

CLI:
  python3 emit.py --plan [hand]     # 打印每手的 command/hook 清单 + 策略(dry-run 视图)
  python3 emit.py --selftest
"""
import os
import sys

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
TEAM = HERE                                            # 向上找 team/(深度无关)
while os.path.basename(TEAM) != "team" and TEAM != os.path.dirname(TEAM):
    TEAM = os.path.dirname(TEAM)
sys.path.insert(0, os.path.join(TEAM, "materialize", "model"))
import roster_resolver as rres     # 注册表 + 对称原语(resources_in_scope)

ENGINES_F = os.path.join(TEAM, "core", "hands.yaml")   # ADR 0055:hands.yaml 迁 core/(声明层)
STRATEGIES = ("native", "degrade", "skip")


def _hands_cfg():
    if not os.path.isfile(ENGINES_F):
        return {}
    return (yaml.safe_load(open(ENGINES_F, encoding="utf-8")) or {}).get("hands", {}) or {}


def _projection(hand):
    return (_hands_cfg().get(hand) or {}).get("projection") or {}


# ─────────────────────── hand-global 清单(复用对称原语)───────────────────────
def _for_hand(hand, kind, registry=None):
    """某手 hand-global 可见的某 kind 资源列表:labels.hand ∈ {'*', hand}(resources_in_scope);
    project 不限(command/hook 是手全局面,非项目面)。返回资源 dict 列表(含全部 kind-specific 字段)。"""
    out = [r for r in rres.resources_in_scope(hand=hand, registry=registry)
           if (r.get("labels") or {}).get("kind") == kind]
    return sorted(out, key=lambda r: r.get("name") or "")


def commands_for_hand(hand, registry=None):
    """某手的 command 资源列表(hand-global tier:0 控制面;能力型可绑=后续)。"""
    return _for_hand(hand, "command", registry)


def hooks_for_hand(hand, registry=None):
    """某手的 hook 资源列表(enabled != False;disabled 声明不物化)。"""
    return [h for h in _for_hand(hand, "hook", registry) if h.get("enabled", True)]


# ─────────────────────── capability-matrix 策略 ───────────────────────
def emit_strategy(hand, kind):
    """该手对该 flat-kind 的投影策略 = hands.yaml projection.emit[kind]。
    'native'(原生 emit)| 'degrade'(降级成 rules/standing/指针)| 'skip'(不投)。

    回退(hands.yaml 未显式声明 emit 时,保守派生,便于渐进接线):
      · hook  → projection.ambient.supported:true→native / false→degrade(现状语义)。
      · command → hermes→skip;其余→native。
      · 未知 hand → skip。
    """
    proj = _projection(hand)
    emit = proj.get("emit") or {}
    if kind in emit and emit[kind] in STRATEGIES:
        return emit[kind]
    # 回退派生
    if kind == "hook":
        amb = proj.get("ambient") or {}
        if "supported" in amb:
            return "native" if amb.get("supported") else "degrade"
    if kind == "command":
        return "skip" if hand == "hermes" else "native"
    return "skip"


def plan(hand=None, registry=None):
    """dry-run 视图:每手的 command/hook 清单 + 策略。"""
    reg = registry or rres.load_resources()
    hands = [hand] if hand else list(_hands_cfg().keys())
    out = {}
    for h in hands:
        out[h] = {
            "command": {"strategy": emit_strategy(h, "command"),
                        "names": [r["name"] for r in commands_for_hand(h, reg)]},
            "hook": {"strategy": emit_strategy(h, "hook"),
                     "names": [r["name"] for r in hooks_for_hand(h, reg)]},
        }
    return out


# ─────────────────────────────── selftest ───────────────────────────────
def selftest():
    errs = []
    reg = rres.load_resources()

    # 1) hand-global 清单:CC 应见六个主入口 + 四个显式域入口 + 全部 enabled hook(hand:'*')
    cc_cmd = [r["name"] for r in commands_for_hand("claude-code", reg)]
    for want in ("ask", "do", "next", "result", "learn", "brain",
                 "team", "work", "project", "ocgoal"):
        if want not in cc_cmd:
            errs.append(f"commands_for_hand(claude-code) 缺 {want}:{cc_cmd}")
    cc_hook = [h["name"] for h in hooks_for_hand("claude-code", reg)]
    if "session-start" not in cc_hook:
        errs.append(f"hooks_for_hand(claude-code) 缺 session-start:{cc_hook}")
    # 2) disabled hook(equip-gap)不出现在清单
    if "equip-gap" in cc_hook:
        errs.append("hooks_for_hand 不应含 disabled 的 equip-gap")
    # 3) codex 手也见 hand:'*' 命令/钩子(投哪由策略决定,不由清单裁)
    cx_cmd = [r["name"] for r in commands_for_hand("codex", reg)]
    for want in ("ask", "do", "next", "result", "learn", "brain",
                 "team", "work", "project", "ocgoal"):
        if want not in cx_cmd:
            errs.append(f"commands_for_hand(codex) 应见 hand:'*' 命令 {want}:{cx_cmd}")
    # 4) 策略:CC native(未接线时回退亦 native);codex 显式/回退;hermes command=skip
    if emit_strategy("hermes", "command") != "skip":
        errs.append("hermes command 策略应 skip(动词原生)")
    if emit_strategy("claude-code", "command") not in ("native",):
        errs.append(f"claude-code command 策略应 native,实={emit_strategy('claude-code','command')}")
    if emit_strategy("claude-code", "hook") not in ("native",):
        errs.append(f"claude-code hook 策略应 native(ambient.supported:true),实={emit_strategy('claude-code','hook')}")
    if emit_strategy("codex", "hook") not in ("degrade",):
        errs.append(f"codex hook 策略应 degrade(ambient.supported:false),实={emit_strategy('codex','hook')}")
    # 5) 清单资源携带 kind-specific 字段(下游 adapter 直接消费)
    ss = next((h for h in hooks_for_hand("claude-code", reg) if h["name"] == "session-start"), None)
    if not (ss and ss.get("intent") == "session-start" and ss.get("file") == "session-start.sh"):
        errs.append(f"session-start hook 资源缺 intent/file:{ss}")
    wk = next((r for r in commands_for_hand("claude-code", reg) if r["name"] == "do"), None)
    if not (wk and wk.get("argument-hint")):   # opt-B:命名对齐 CC 的 argument-hint(连字符)
        errs.append(f"do command 资源缺 argument-hint:{wk}")

    print("=== emit selftest ===")
    print(f"cc.command={cc_cmd} · cc.hook={len(cc_hook)} · "
          f"strategy cc.command={emit_strategy('claude-code','command')} "
          f"codex.hook={emit_strategy('codex','hook')} hermes.command={emit_strategy('hermes','command')}")
    if errs:
        for e in errs:
            print("  ✗", e)
        print(f"FAIL: {len(errs)} 错")
        return 1
    print("✓ PASS(hand-global 清单 + disabled 过滤 + capability-matrix 策略 + kind-specific 字段)")
    return 0


if __name__ == "__main__":
    a = sys.argv[1:]
    if "--selftest" in a:
        sys.exit(selftest())
    if "--plan" in a:
        import json
        i = a.index("--plan")
        h = a[i + 1] if len(a) > i + 1 and not a[i + 1].startswith("--") else None
        print(json.dumps(plan(h), ensure_ascii=False, indent=2))
        sys.exit(0)
    print(__doc__)
