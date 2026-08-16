#!/usr/bin/env python3
"""Project declaration → target-neutral project-context installation plan.

No new capability matrix is invented: each hand's targets and capabilities are
declared by Distribution's target descriptor, and this module only
reads them:
  · `content.rules_file` — which rules file that hand reads inside a project
  · `ambient.supported`  — whether it has a hook, which decides the strategy:
        true  → native:  the hook reads `.oc/project.json`, so the project's rules
                         file is left alone
        false → degrade: with no hook, the project identity is only seen if it
                         lands in the rules file

Two targets with different risk:
  · `.oc/project.json` — a disposable cache, gitignored and does not travel.
                         Written by default.
  · the managed block in <rules_file> — lives in the project repo and travels with
                         git, hence opt-in (`--rules`), as the fallback for a hand
                         with no hook. The block carries BEGIN/END markers, is
                         rewritten idempotently, and is not a source of truth.

Resident Hermes is a lifecycle exception: it does not identify a Project from a
rules file in the repo — Brain injects the scope from the Storage project
registry. This module only reports; it never writes the provider home.
"""
import os

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
DIST = os.path.dirname(HERE)
REPO = os.path.dirname(DIST)


def targets():
    """Distribution target descriptors keyed by target/Hand id."""
    root = os.path.join(REPO, "distribution", "targets")
    out = {}
    for name in ("claude-code", "codex", "hermes"):
        path = os.path.join(root, name + ".yaml")
        if os.path.isfile(path):
            out[name] = yaml.safe_load(open(path, encoding="utf-8")) or {}
    return out


def strategy(hand):
    """This hand's project-context strategy from its Distribution descriptor.

    native  = has a hook and can read `.oc/project.json` at session start, so the
              repo's rules file is left alone
    degrade = no hook, so the project identity must land in the rules file to be seen
    """
    h = targets().get(hand)
    if h is None:
        return None
    value = (h.get("project_context") or {}).get("strategy")
    return {"native": "native", "emulated": "degrade", "registry": "native"}.get(value)


def rules_file(hand):
    h = targets().get(hand) or {}
    return (h.get("project_context") or {}).get("rules_file")


def plan(decl, hand, workdir):
    """One project → one hand → which targets to write. Pure computation, no disk."""
    st = strategy(hand)
    if st is None:
        return {"hand": hand, "error": f"Distribution 没有 target '{hand}' —— 先增加 "
                                       f"distribution/targets/{hand}.yaml 与 renderer"}
    if hand == "hermes":
        return {"hand": hand, "strategy": st, "targets": [],
                "note": "Hermes resident run 的 Project scope 由 Brain 从 Storage "
                        "project.registry 注入；不向 Provider Home 写业务副本"}
    targets = [{"path": os.path.join(workdir, ".oc", "project.json"),
                "kind": "cache", "travels": False}]
    rf = rules_file(hand)
    if rf:
        targets.append({"path": os.path.join(workdir, rf), "kind": "rules",
                        "travels": True, "opt_in": True,
                        "required": st == "degrade"})
    return {"hand": hand, "strategy": st, "targets": targets}
