#!/usr/bin/env python3
"""squad_gate.py — PreToolUse 硬门(ADR 0038,选 B)。

全加载模型:所有 OC 角色都在 ~/.claude/agents(CC 启动全进注册表)。运行期"用什么开什么"靠本门:
每次 Agent/Task 调用,读【本项目 squad 缓存】,**非本项目 squad 的 OC 角色 → permissionDecision:deny**。
- 内置/非 OC agent(claude/Explore/Plan/general-purpose…)→ 放行(只管 OC 角色)。
- 选 B:squad 未配置(无缓存/空)→ OC 角色一律 deny(= 就当没 team)。
- enable/disable 改 squad 缓存 → 本门每次调用 live 读 → **即时生效、零重启**(绕开 CC 不热重载)。

读 stdin 的 PreToolUse JSON(tool_name + tool_input.subagent_type)。deny 用官方契约输出 JSON;放行=静默 exit 0。
fail-open:任何异常都放行(绝不因门自身故障卡住正常工具)。
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from oc_project import oc_slug  # noqa: E402 — 锚驱动判据,与 oc-gate 共用(docs/design/onboarding.md §3)

HOME = os.path.expanduser(os.environ.get("OC_CC_HOME", "~/.claude"))
LIB = os.path.join(HOME, "agents-library")
CACHE_DIR = os.path.join(HOME, ".oc-squad")


def _allow():
    sys.exit(0)   # 静默 = 走正常权限流(放行)


def _deny(role, reason):
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny",
        "permissionDecisionReason": reason,
    }}, ensure_ascii=False))
    sys.exit(0)   # 决定经 JSON 表达;exit 0(deny 也 0,靠 JSON)


def _oc_roles():
    """OC 角色权威清单 = 库里的 .md 名(apply.sh 写)。"""
    try:
        return {f[:-3] for f in os.listdir(LIB) if f.endswith(".md")}
    except OSError:
        return set()


def _slug():
    # 锚驱动判据(docs/design/onboarding.md §3):OC_PROJECT env > `.oc/project` 锚 > ""。
    # **不回落 git-remote/basename** —— 没锚 = slug="" = 无 squad 缓存 = 选 B 下 OC 角色全拦,
    # 消除"非接入目录凭 basename/仓名撞上已接入 slug → 漏别人 squad"(§6)。
    return oc_slug()


def _oc_squad_path(slug):
    """`<cwd>/.oc/squad.json` —— **仅当 cwd 锚内容 == slug**(防 OC_PROJECT env 覆盖时读错别项目 .oc/)。"""
    d = os.path.join(os.getcwd(), ".oc")
    try:
        for line in open(os.path.join(d, "project"), encoding="utf-8"):
            line = line.strip()
            if line and not line.startswith("#"):
                return os.path.join(d, "squad.json") if line == slug else None
    except OSError:
        pass
    return None


def _squad_profiles(slug):
    """本项目已 enable 的 profile 集(squad 缓存;无=空=B 下全拦)。
    优先 `<cwd>/.oc/squad.json`(锚==slug,ADR 0041 统一位置),兜底旧 `~/.claude/.oc-squad/<slug>.json`(过渡,不损伤原功能)。"""
    for path in (p for p in (_oc_squad_path(slug), os.path.join(CACHE_DIR, f"{slug}.json")) if p):
        try:
            data = json.load(open(path, encoding="utf-8"))
            return set(data.get("profiles") or [])
        except Exception:
            continue
    return set()


def main():
    try:
        ev = json.load(sys.stdin)
    except Exception:
        _allow()
    tool = ev.get("tool_name") or ""
    if tool not in ("Agent", "Task"):     # 只管子代理调用(matcher 已限,这里二次保险)
        _allow()
    role = (ev.get("tool_input") or {}).get("subagent_type") or ""
    if not role or role not in _oc_roles():
        _allow()                          # 非 OC 角色(内置/通用)→ 放行
    squad = _squad_profiles(_slug())
    if role in squad:
        _allow()                          # 已 enable → 放行
    # OC 角色但不在本项目 squad(含选 B 的未配置=空 squad)→ 硬拦
    _deny(role, f"角色 '{role}' 不在本项目 squad(用什么开什么)。"
                f"先 /team enable {role}(即时生效,无需重启)再委派;就当没 team 时一律不放行。")


if __name__ == "__main__":
    main()
