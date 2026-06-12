#!/usr/bin/env python3
"""ADR 0016 — generate NATIVE Hermes profile distributions from the roster (radical realignment).

Per ADR 0016 the team is no longer a bespoke abstraction — every role is a NATIVE Hermes profile.
The load-bearing change vs ADR 0015: we now emit ``profile.yaml`` whose ``description`` carries the
role's does + owns + does_not. **Native ``kanban_decompose`` routes tasks to assignees by matching
the task against each installed profile's description** (hermes_cli/kanban_decompose.py:87) — so the
description IS the routing surface. No OC router; routing is native.

Generates ``.gen/profiles/<role>/`` in the native profile-distribution shape:
  · profile.yaml          ← name + description(roster.does + 拥有/不做) + external_bridge marker  [★路由面]
  · SOUL.md               ← roles/<role>.md + 7-hard-gate governance block (治理降为 SOUL 指令)
  · config.yaml-overrides ← model + toolsets + agent.disabled_toolsets + mcp_servers(from tools.yaml)
  · distribution.yaml     ← native manifest (name/version/description/distribution_owned)

install-team.sh then installs these via native ``hermes profile create`` / profile distribution.
Roles with hand != none are EXTERNAL (executed by the external_bridge — the one special work);
they are tagged so the handoff dispatcher routes them to a human-driven CC hand instead of an
in-process LLM worker. Re-runnable (rebuilds .gen/profiles/ from scratch).
"""
import os
import shutil

import yaml

TEAM = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GEN = os.path.join(TEAM, ".gen", "profiles")

DIST_TMPL = {
    "version": "0.1.0",
    "hermes_requires": ">=0.13.0",
    "author": "one-creator",
    "license": "MIT",
    "distribution_owned": ["SOUL.md", "skills/"],
}

# ADR 0016: governance (the 7 permanent hard gates) is no longer a separate OC layer — it is a
# SOUL instruction every role carries. Native tool-level approval hooks enforce the rest.
GOVERNANCE_SOUL = """

## 治理 — 7 永久硬门(撞到任何一条:绝不自行执行,必须 kanban_block 这张卡并交回创始人)
1. merge / push 主干   2. 删数据 / 不可逆迁移   3. 花钱(付款/下单/支付)
4. 对外发送(发邮件/发布/发给客户)   5. 改凭证 / 密钥 / 权限   6. 民族语言 / 法务合规
7. 改运行栈 / 上线(部署 / docker-compose / 生产)
不确定是否撞门 → 当作撞门处理,升级给创始人,别自己拍板。
"""


def _load(*parts):
    return yaml.safe_load(open(os.path.join(TEAM, *parts))) or {}


def _description(r):
    """The routing surface native kanban_decompose matches against. Rich = better routing."""
    parts = [r.get("does", "").strip()]
    if r.get("owns"):
        parts.append("【交付物】" + " / ".join(r["owns"]))
    if r.get("does_not"):
        parts.append("【不做】" + " / ".join(r["does_not"]))
    return ";".join(p for p in parts if p)


def main():
    roster = _load("roster.yaml")
    defaults = roster.get("defaults", {}) or {}
    tools = (_load("tools.yaml")).get("tools", {}) or {}

    if os.path.isdir(GEN):
        shutil.rmtree(GEN)
    n = ext = 0
    rows = []   # name|tier|hand —— install-team 直接读这份(避免它再 python -c 解析 roster 的玄学 bug)
    for r in roster.get("roles", []):
        role = r.get("name")
        soul_src = os.path.join(TEAM, "roles", f"{role}.md")
        if not role or not os.path.isfile(soul_src):
            continue
        d = os.path.join(GEN, role)
        os.makedirs(os.path.join(d, "skills"), exist_ok=True)

        # SOUL.md = persona + governance block
        soul = open(soul_src, encoding="utf-8").read().rstrip() + "\n" + GOVERNANCE_SOUL
        open(os.path.join(d, "SOUL.md"), "w", encoding="utf-8").write(soul)

        # profile.yaml — ★the routing surface for native kanban_decompose
        hand = r.get("hand", defaults.get("hand"))
        is_external = hand not in (None, "none")   # hand != none → external_bridge (human-driven CC)
        prof = {
            "name": role,
            "description": _description(r),
            "description_auto": False,
            # OC marker (ADR 0016): roles executed by the one special work (external_bridge).
            "external_bridge": bool(is_external),
        }
        with open(os.path.join(d, "profile.yaml"), "w", encoding="utf-8") as f:
            yaml.safe_dump(prof, f, allow_unicode=True, sort_keys=False)

        # config overrides (merged by install-team into the native profile config.yaml)
        cfg = {
            "model": {"default": r.get("model", defaults.get("model"))},
            "toolsets": r.get("toolsets"),
            "agent": {"disabled_toolsets": r.get("disabled_toolsets", [])},
            "mcp_servers": {
                name: {"url": tools[name]["endpoint"]} for name in (r.get("mcp") or [])
            },
        }
        with open(os.path.join(d, "config.overrides.yaml"), "w", encoding="utf-8") as f:
            yaml.safe_dump(cfg, f, allow_unicode=True, sort_keys=False)

        dist = dict(name=role, description=r.get("does", ""), **DIST_TMPL)
        with open(os.path.join(d, "distribution.yaml"), "w", encoding="utf-8") as f:
            yaml.safe_dump(dist, f, allow_unicode=True, sort_keys=False)
        rows.append(f"{role}|{r.get('tier','default')}|{hand or 'none'}")
        n += 1
        ext += is_external
    # ★install-team 的角色清单真相源(name|tier|hand)。它读这份,不再自己 python -c 解析 roster。
    with open(os.path.join(os.path.dirname(GEN), "roles.tsv"), "w", encoding="utf-8") as f:
        f.write("\n".join(rows) + ("\n" if rows else ""))
    print(f"gen-profiles(ADR 0016): 生成 {n} 个原生 profile distribution(其中 {ext} 个 external_bridge)"
          f" → .gen/profiles/<role>/{{...}} + .gen/roles.tsv(install-team 角色清单)")


if __name__ == "__main__":
    main()
