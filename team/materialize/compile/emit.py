#!/usr/bin/env python3
"""command / hook: hand-global resolution plus the capability-matrix policy layer.

command and hook are registered in the capability catalog alongside skill/mcp/
cc-plugin, but resolve at a different scope. skill/mcp/cc-plugin are per-subagent
capabilities resolved per role; command/hook are per-hand global plumbing,
installed once and visible everywhere for that hand — they resolve hand-global
here, stay out of the per-role resource kinds, and never pollute a per-role
profile.

This module is the hand-neutral decision layer, the single source for what exists
and what policy applies:
  · commands_for_hand(hand) / hooks_for_hand(hand) — the hand-global list
  · emit_strategy(hand, kind)                      — 'native' | 'degrade' | 'skip'

Platform mechanism stays in each adapter, holding the installer's invariant that
adding a platform means its adapter decides its own implementation. This module
only supplies the list and the policy, never a platform's persistence details.

CLI:
  python3 emit.py --plan [hand]     # each hand's command/hook list and policy
  python3 emit.py --selftest
"""
import os
import sys

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
TEAM = HERE                                            # walk up to team/, depth-independent
while os.path.basename(TEAM) != "team" and TEAM != os.path.dirname(TEAM):
    TEAM = os.path.dirname(TEAM)
sys.path.insert(0, os.path.join(TEAM, "materialize", "model"))
import roster_resolver as rres     # the registry and the symmetric primitive

ENGINES_F = os.path.join(TEAM, "core", "hands.yaml")   # hands.yaml lives in core/, the declaration layer
STRATEGIES = ("native", "degrade", "skip")


def _hands_cfg():
    if not os.path.isfile(ENGINES_F):
        return {}
    return (yaml.safe_load(open(ENGINES_F, encoding="utf-8")) or {}).get("hands", {}) or {}


def _projection(hand):
    return (_hands_cfg().get(hand) or {}).get("projection") or {}


# ────────────── Hand-global lists, reusing the symmetric primitive ──────────
def _for_hand(hand, kind, registry=None):
    """The resources of one kind visible to a hand globally: hand label in {'*', hand};
    project is unrestricted since command/hook are a hand-global surface, not a
    project one. Returns the resource dicts with their kind-specific fields."""
    out = [r for r in rres.resources_in_scope(hand=hand, registry=registry)
           if (r.get("labels") or {}).get("kind") == kind]
    return sorted(out, key=lambda r: r.get("name") or "")


def commands_for_hand(hand, registry=None):
    """A hand's command resources — the hand-global tier-0 control surface."""
    return _for_hand(hand, "command", registry)


def hooks_for_hand(hand, registry=None):
    """A hand's hook resources; a declared disabled hook is not materialized."""
    return [h for h in _for_hand(hand, "hook", registry) if h.get("enabled", True)]


# ─────────────────── Capability-matrix policy ───────────────────
def emit_strategy(hand, kind):
    """This hand's projection strategy for this flat kind, from hands.yaml. 'native'
    emits directly, 'degrade' falls back to rules/standing/pointers, 'skip' emits
    nothing.

    When hands.yaml declares no emit strategy explicitly, it derives conservatively:
    hook follows whether the hand supports ambient hooks; command skips for hermes
    and is native otherwise; an unknown hand skips.
    """
    proj = _projection(hand)
    emit = proj.get("emit") or {}
    if kind in emit and emit[kind] in STRATEGIES:
        return emit[kind]
    # conservative fallback
    if kind == "hook":
        amb = proj.get("ambient") or {}
        if "supported" in amb:
            return "native" if amb.get("supported") else "degrade"
    if kind == "command":
        return "skip" if hand == "hermes" else "native"
    return "skip"


def plan(hand=None, registry=None):
    """A dry-run view: each hand's command/hook list plus its policy."""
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

    # 1) hand-global list
    cc_cmd = [r["name"] for r in commands_for_hand("claude-code", reg)]
    for want in ("ask", "do", "next", "result", "learn", "brain",
                 "team", "work", "project", "ocgoal"):
        if want not in cc_cmd:
            errs.append(f"commands_for_hand(claude-code) 缺 {want}:{cc_cmd}")
    cc_hook = [h["name"] for h in hooks_for_hand("claude-code", reg)]
    if "session-start" not in cc_hook:
        errs.append(f"hooks_for_hand(claude-code) 缺 session-start:{cc_hook}")
    # 2) a disabled hook does not appear in the list
    if "equip-gap" in cc_hook:
        errs.append("hooks_for_hand 不应含 disabled 的 equip-gap")
    # 3) another hand also sees hand:'*' commands/hooks; policy decides what to
    # project, not the list
    cx_cmd = [r["name"] for r in commands_for_hand("codex", reg)]
    for want in ("ask", "do", "next", "result", "learn", "brain",
                 "team", "work", "project", "ocgoal"):
        if want not in cx_cmd:
            errs.append(f"commands_for_hand(codex) 应见 hand:'*' 命令 {want}:{cx_cmd}")
    # 4) strategy checks: native, explicit vs fallback, and hermes command=skip
    if emit_strategy("hermes", "command") != "skip":
        errs.append("hermes command 策略应 skip(动词原生)")
    if emit_strategy("claude-code", "command") not in ("native",):
        errs.append(f"claude-code command 策略应 native,实={emit_strategy('claude-code','command')}")
    if emit_strategy("claude-code", "hook") not in ("native",):
        errs.append(f"claude-code hook 策略应 native(ambient.supported:true),实={emit_strategy('claude-code','hook')}")
    if emit_strategy("codex", "hook") not in ("degrade",):
        errs.append(f"codex hook 策略应 degrade(ambient.supported:false),实={emit_strategy('codex','hook')}")
    # 5) list resources carry kind-specific fields for the downstream adapter
    ss = next((h for h in hooks_for_hand("claude-code", reg) if h["name"] == "session-start"), None)
    if not (ss and ss.get("intent") == "session-start" and ss.get("file") == "session-start.sh"):
        errs.append(f"session-start hook 资源缺 intent/file:{ss}")
    wk = next((r for r in commands_for_hand("claude-code", reg) if r["name"] == "do"), None)
    if not (wk and wk.get("argument-hint")):   # named to match CC's own field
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
