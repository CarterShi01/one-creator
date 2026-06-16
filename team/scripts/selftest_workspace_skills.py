#!/usr/bin/env python3
"""Selftest for workspace-scoped skills (ADR 0024 phase-1 slice).

Proves, against the REAL vendored Hermes resolver (agent/skill_utils.py
get_all_skills_dirs), that a project-exclusive skill resolves ONLY when its
project is active, while a profile-global skill is always visible — for both
activation forms:

  * STATIC  : external_dirs = ["${HERMES_HOME}/projects/<slug>/skills"]
  * AUTO    : external_dirs = ["${TERMINAL_CWD}/.oc-skills"]  + per-workspace symlink

Container-faithful: a real profile session has env HERMES_HOME = the TOP-LEVEL
home while the active profile is bound via a context OVERRIDE (set_hermes_home_
override), not the env var. So ``${HERMES_HOME}`` expands to the top-level home
(where projects/ lives) while config/local-skills resolve to the profile. The
resolver subprocess replicates exactly that split.

Each scenario runs in a fresh subprocess (no in-process cache / env bleed). No
live system is touched.

    python3 team/scripts/selftest_workspace_skills.py
    OC_VENDOR_HERMES=/path/to/vendor/hermes-agent python3 ...   # override engine path
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
# module file name has dashes; load it explicitly
import importlib.util as _ilu

_spec = _ilu.spec_from_file_location("oc_workspace_skills", HERE / "oc-workspace-skills.py")
glue = _ilu.module_from_spec(_spec)
_spec.loader.exec_module(glue)  # type: ignore

VENDOR = os.environ.get("OC_VENDOR_HERMES") or "/home/claude-user/workspace/one-creator/vendor/hermes-agent"

# Resolver replicating a profile session: env HERMES_HOME = top-level home,
# active profile bound via context override (as the gateway does).
_RESOLVE_SNIPPET = textwrap.dedent(
    """
    import sys, os, json, pathlib
    sys.path.insert(0, os.environ["OC_VENDOR_HERMES"])
    ov = os.environ.get("OC_PROFILE_OVERRIDE")
    if ov:
        from hermes_constants import set_hermes_home_override
        set_hermes_home_override(ov)
    from agent.skill_utils import get_all_skills_dirs
    names = []
    for d in get_all_skills_dirs():
        p = pathlib.Path(d)
        if p.is_dir():
            for sk in p.iterdir():
                if (sk / "SKILL.md").is_file():
                    names.append(sk.name)
    print(json.dumps(sorted(set(names))))
    """
)


def resolve_skill_names(top_home: Path, profile_override: Path | None = None,
                        terminal_cwd: Path | None = None) -> set:
    """Run the REAL engine resolver in a fresh process.

    top_home          -> env HERMES_HOME (top-level; what ${HERMES_HOME} expands to)
    profile_override  -> context override (the active profile; what config/local resolve to)
    terminal_cwd      -> env TERMINAL_CWD (what the auto sentinel expands against)
    """
    env = dict(os.environ, HERMES_HOME=str(top_home), OC_VENDOR_HERMES=VENDOR)
    if profile_override is not None:
        env["OC_PROFILE_OVERRIDE"] = str(profile_override)
    else:
        env.pop("OC_PROFILE_OVERRIDE", None)
    if terminal_cwd is not None:
        env["TERMINAL_CWD"] = str(terminal_cwd)
    else:
        env.pop("TERMINAL_CWD", None)
    out = subprocess.run([sys.executable, "-c", _RESOLVE_SNIPPET], env=env,
                         capture_output=True, text=True)
    if out.returncode != 0:
        raise RuntimeError(f"resolver failed:\n{out.stderr}")
    return set(json.loads(out.stdout.strip().splitlines()[-1]))


def _write_skill(skills_dir: Path, name: str, desc: str) -> None:
    d = skills_dir / name
    d.mkdir(parents=True, exist_ok=True)
    (d / "SKILL.md").write_text(f"---\nname: {name}\ndescription: \"{desc}\"\n---\n# {name}\n", encoding="utf-8")


def main() -> int:
    if not (Path(VENDOR) / "agent" / "skill_utils.py").is_file():
        print(f"SKIP: vendor engine not found at {VENDOR} (set OC_VENDOR_HERMES)")
        return 0

    failures = []

    def check(label, cond):
        print(f"  {'✓' if cond else '✗'} {label}")
        if not cond:
            failures.append(label)

    # ── STATIC form: external_dirs = ${HERMES_HOME}/projects/<slug>/skills ──
    print("[static] external_dirs = ${HERMES_HOME}/projects/<slug>/skills")
    with tempfile.TemporaryDirectory(prefix="oc_wss_static_") as tmp:
        root = Path(tmp)                      # top-level home (== env HERMES_HOME)
        prof = root / "profiles" / "dev"      # active profile (== override)
        _write_skill(prof / "skills", "global-demo", "always-on demo skill")
        (prof / "config.yaml").write_text("# dev\nmodel: tc-code\nskills:\n  disabled: []\n", encoding="utf-8")
        _write_skill(root / "projects" / "idea-factory" / "skills", "ruthless-vc", "毒辣投资人 critique idea")
        (root / "projects" / "other-proj" / "skills").mkdir(parents=True, exist_ok=True)

        base = resolve_skill_names(root, profile_override=prof)
        print("  no project ->", sorted(base))
        check("global-demo at baseline", "global-demo" in base)
        check("ruthless-vc NOT at baseline", "ruthless-vc" not in base)

        dirs = glue.activate(root, "dev", "idea-factory")
        print(f"  activate idea-factory (external_dirs={dirs})")
        names = resolve_skill_names(root, profile_override=prof)
        print("    ->", sorted(names))
        check("entry is the portable ${HERMES_HOME} form", dirs == ["${HERMES_HOME}/projects/idea-factory/skills"])
        check("ruthless-vc VISIBLE when idea-factory active", "ruthless-vc" in names)
        check("global-demo still visible", "global-demo" in names)

        glue.activate(root, "dev", "other-proj")
        names = resolve_skill_names(root, profile_override=prof)
        print("  switch to other-proj ->", sorted(names))
        check("ruthless-vc GONE on other-proj", "ruthless-vc" not in names)

        glue.clear(root, "dev")
        names = resolve_skill_names(root, profile_override=prof)
        check("ruthless-vc GONE after clear", "ruthless-vc" not in names)
        check("global-demo remains after clear", "global-demo" in names)
        check("unrelated config key (model) preserved", "tc-code" in (prof / "config.yaml").read_text())

    # ── AUTO form: sentinel ${TERMINAL_CWD}/.oc-skills + per-workspace symlink ──
    print("\n[auto] external_dirs = ${TERMINAL_CWD}/.oc-skills (auto-follows workspace)")
    with tempfile.TemporaryDirectory(prefix="oc_wss_auto_") as tmp:
        root = Path(tmp)
        prof = root / "profiles" / "dev"
        _write_skill(prof / "skills", "global-demo", "always-on demo skill")
        (prof / "config.yaml").write_text("model: tc-code\n", encoding="utf-8")
        _write_skill(root / "projects" / "idea-factory" / "skills", "ruthless-vc", "毒辣投资人")

        ws_if = root / "ws" / "idea-factory"
        ws_other = root / "ws" / "some-foreign-repo"
        ws_if.mkdir(parents=True)
        ws_other.mkdir(parents=True)

        glue.set_auto(root, "dev")                        # external_dirs = [sentinel], once
        glue.link_workspace(ws_if, root, "idea-factory")  # ws/.oc-skills -> projects/idea-factory/skills

        names_if = resolve_skill_names(root, profile_override=prof, terminal_cwd=ws_if)
        print("  TERMINAL_CWD=idea-factory ->", sorted(names_if))
        check("auto: ruthless-vc active in idea-factory workspace", "ruthless-vc" in names_if)
        check("auto: global-demo present", "global-demo" in names_if)

        names_other = resolve_skill_names(root, profile_override=prof, terminal_cwd=ws_other)
        print("  TERMINAL_CWD=foreign-repo ->", sorted(names_other))
        check("auto: ruthless-vc GONE in a different workspace (no manual switch)", "ruthless-vc" not in names_other)
        check("auto: global-demo present everywhere", "global-demo" in names_other)

    print()
    if failures:
        print(f"✗ {len(failures)} FAILED: {failures}")
        return 1
    print("✓ workspace-scoped skills: all checks passed (real engine resolver, container-faithful)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
