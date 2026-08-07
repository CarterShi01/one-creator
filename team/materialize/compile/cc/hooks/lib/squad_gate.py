#!/usr/bin/env python3
"""squad_gate.py — CC 侧 squad 运行期门的【平台 adapter】(ADR 0050:enable 两阶段统一)。

**薄 adapter** —— 整门只需本文件补**三样 hand-specific 件**,其余全复用 `_shared/`:
  ① classify  : CC 工具语法 → 平台中立 ResourceRef
  ② emit      : Verdict → CC permissionDecision JSON
  ③ _oc_roles : profile 管辖集来源(CC = ~/.claude/agents-library;各手 agent 库位置不同)
共享件(hand-neutral,加 Codex/L2 直接复用,不再抄):
  · squad_policy.decide        策略内核(该不该放行)
  · squad_runtime.read_enabled / read_managed_resources   从 .oc/ 读 squad + mcp/skill 管辖集(ADR 0041)
  · oc_project.oc_slug/oc_dir  锚驱动 slug 判据

CC 工具语法 → kind:Agent/Task→profile · mcp__<server>__*→mcp(<server>) · Skill→skill · 其它→放行。
门每次调用 **live 读** → enable/disable 即时生效、零重启;fail-open:任何异常都放行。
"""
import json
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _HERE)                                              # 部署态:_shared/*.py 与本文件同住 hooks/lib/
sys.path.insert(0, os.path.normpath(os.path.join(_HERE, "..", "..", "..", "_shared")))  # 源码态:render/_shared/
import squad_policy as policy  # noqa: E402 — hand-neutral 策略内核
import squad_runtime as rt  # noqa: E402 — hand-neutral 运行期 I/O(.oc/ 读取)
from oc_project import oc_slug, oc_dir  # noqa: E402 — 锚驱动 slug 判据(与 oc-gate / squad-sync 共用)

HOME = os.path.expanduser(os.environ.get("OC_CC_HOME", "~/.claude"))
LIB = os.path.join(HOME, "agents-library")
CACHE_DIR = os.path.join(HOME, ".oc-squad")


# ─────────────── ① 平台事件 → ResourceRef(CC 工具语法)───────────────
def classify(tool_name, tool_input):
    """CC PreToolUse 工具 → 平台中立 ResourceRef;不门控的工具 → None。"""
    ti = tool_input or {}
    if tool_name in ("Agent", "Task"):
        return policy.ResourceRef("profile", ti.get("subagent_type") or "")
    if tool_name == "Skill":
        return policy.ResourceRef("skill", ti.get("skill") or ti.get("command") or "")
    if tool_name.startswith("mcp__"):
        # mcp__<server>__<tool> → server 名(MCP 客户端命名约定,CC/Codex 通用)。
        server = tool_name[len("mcp__"):].split("__", 1)[0]
        return policy.ResourceRef("mcp", server)
    return None


# ─────────────── ③ profile 管辖集来源(CC 特定)+ 组装管辖清单 ───────────────
def _oc_roles():
    """profile 管辖集 = 库里的 .md 名(apply.sh 写的 OC 角色权威清单;CC 特定路径)。"""
    try:
        return {f[:-3] for f in os.listdir(LIB) if f.endswith(".md")}
    except OSError:
        return set()


def managed(ocdir):
    """OC 管辖清单 {kind: set(names)}:mcp/skill 共享读 .oc/team.json,profile 用 CC 库。"""
    m = rt.read_managed_resources(ocdir)   # {mcp, skill}(hand-neutral)
    m["profile"] = _oc_roles()             # profile 源 = CC agents-library(hand-specific)
    return m


# ─────────────── ② Verdict → CC 裁决 JSON ───────────────
def _emit(verdict):
    if verdict.allowed:
        sys.exit(0)   # 放行 = 静默(走正常权限流)
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny",
        "permissionDecisionReason": verdict.reason,
    }}, ensure_ascii=False))
    sys.exit(0)       # 决定经 JSON 表达;exit 0(deny 也 0)


def main():
    try:
        ev = json.load(sys.stdin)
    except Exception:
        sys.exit(0)   # 读不到事件 → 放行(fail-open)
    ref = classify(ev.get("tool_name") or "", ev.get("tool_input") or {})
    if ref is None or not ref.name:
        sys.exit(0)   # 不门控的工具 → 放行
    slug = oc_slug()
    if not slug:
        # 没锚 = 非 OC 项目 → 放行,不判定(2026-08-07 修:与 oc-gate.py"没锚硬静默"对齐)。
        # 之前这里没有这道早退:_oc_roles() 读的是机器级 agents-library(全局物化,不看锚),
        # 于是任何目录只要调用一个恰好与 OC 角色同名的 agent 就会被 deny——即便那个目录从未
        # 接入 OC。squad 门管的是"这个 OC 项目开了谁",不该管"这台机器上有没有装同名 agent"。
        sys.exit(0)
    ocdir = oc_dir(slug)
    squad = rt.read_enabled(ocdir, CACHE_DIR, slug)   # hand-neutral:.oc/squad.json 优先,旧缓存兜底
    _emit(policy.decide(ref, squad, managed(ocdir)))


if __name__ == "__main__":
    main()
