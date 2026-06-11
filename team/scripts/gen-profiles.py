#!/usr/bin/env python3
"""ADR 0015 — expand the FLAT source into the Hermes profile-distribution shape.

Source of truth per role is now a single flat file ``roles/<role>.md`` (the SOUL/persona).
The Hermes-native distribution layout (SOUL.md + config.overrides.yaml + distribution.yaml +
skills/) is GENERATED here into ``.gen/profiles/<role>/`` so ``install-team.sh`` keeps consuming
the native format unchanged. Generation is lossless — it reproduces byte-equivalent config/
distribution to the former hand-written per-role files (proven by the equivalence check in ADR 0015):

  · config.overrides.yaml ← model(roster/defaults) + toolsets(roster) + agent.disabled_toolsets(roster)
                            + mcp_servers(roster.mcp × catalog/toolhands.yaml endpoints — URL stored once)
  · distribution.yaml     ← name(role) + description(roster.does) + constant template

Run by install-team.sh before its role loop; safe to re-run (it rebuilds .gen/profiles/ from scratch).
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


def _load(*parts):
    return yaml.safe_load(open(os.path.join(TEAM, *parts))) or {}


def main():
    roster = _load("roster.yaml")
    defaults = roster.get("defaults", {}) or {}
    toolhands = (_load("catalog", "toolhands.yaml")).get("toolhands", {}) or {}

    if os.path.isdir(GEN):
        shutil.rmtree(GEN)
    n = 0
    for r in roster.get("roles", []):
        role = r.get("name")
        soul = os.path.join(TEAM, "roles", f"{role}.md")
        if not role or not os.path.isfile(soul):
            continue
        d = os.path.join(GEN, role)
        os.makedirs(os.path.join(d, "skills"), exist_ok=True)
        shutil.copyfile(soul, os.path.join(d, "SOUL.md"))

        cfg = {
            "model": {"default": r.get("model", defaults.get("model"))},
            "toolsets": r.get("toolsets"),
            "agent": {"disabled_toolsets": r.get("disabled_toolsets", [])},
            "mcp_servers": {
                name: {"url": toolhands[name]["endpoint"]} for name in (r.get("mcp") or [])
            },
        }
        with open(os.path.join(d, "config.overrides.yaml"), "w", encoding="utf-8") as f:
            yaml.safe_dump(cfg, f, allow_unicode=True, sort_keys=False)

        dist = dict(name=role, description=r.get("does", ""), **DIST_TMPL)
        with open(os.path.join(d, "distribution.yaml"), "w", encoding="utf-8") as f:
            yaml.safe_dump(dist, f, allow_unicode=True, sort_keys=False)
        n += 1
    print(f"gen-profiles(ADR 0015): 从 roster + roles/*.md 生成 {n} 个 .gen/profiles/<role>/")


if __name__ == "__main__":
    main()
