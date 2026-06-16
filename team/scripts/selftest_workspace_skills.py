#!/usr/bin/env python3
"""Selftest for workspace-scoped skills (ADR 0024 phase-1 slice).

Proves, against the REAL vendored Hermes resolver (agent/skill_utils.py
get_all_skills_dirs), that a project-exclusive skill placed under
``projects/<slug>/skills`` resolves ONLY when that project is active, while a
profile-global skill is always visible.

Builds a hermetic temp hermes-home that mirrors production layout (profile home
!= top-level projects/ dir), runs the activation glue, then resolves skills in a
fresh subprocess per scenario (HERMES_HOME set at launch — no in-process cache
or env bleed). No live system is touched.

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

_RESOLVE_SNIPPET = textwrap.dedent(
    """
    import sys, os, json, pathlib
    sys.path.insert(0, os.environ["OC_VENDOR_HERMES"])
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


def resolve_skill_names(hermes_home: Path) -> set:
    """Run the REAL engine resolver in a fresh process with HERMES_HOME set."""
    env = dict(os.environ, HERMES_HOME=str(hermes_home), OC_VENDOR_HERMES=VENDOR)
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

    with tempfile.TemporaryDirectory(prefix="oc_wss_") as tmp:
        root = Path(tmp)
        profile = "dev"
        prof_home = root / "profiles" / profile

        # profile-global skill (always resident, lives in the profile's own skills/)
        _write_skill(prof_home / "skills", "global-demo", "always-on demo skill")
        # a profile config with a comment + unrelated key (to exercise non-clobber)
        (prof_home).mkdir(parents=True, exist_ok=True)
        (prof_home / "config.yaml").write_text(
            "# dev profile config\nmodel: tc-code\nskills:\n  disabled: []\n", encoding="utf-8")

        # project-exclusive skill under top-level projects/<slug>/skills (NOT under profile)
        _write_skill(root / "projects" / "idea-factory" / "skills", "ruthless-vc", "毒辣投资人 critique idea")
        (root / "projects" / "other-proj" / "skills").mkdir(parents=True, exist_ok=True)  # empty

        # baseline: no project active
        base = resolve_skill_names(prof_home)
        print("scenario: no project active ->", sorted(base))
        check("global-demo visible at baseline", "global-demo" in base)
        check("ruthless-vc NOT visible at baseline", "ruthless-vc" not in base)

        # activate idea-factory
        dirs = glue.activate(root, profile, "idea-factory")
        print(f"scenario: activate idea-factory (external_dirs={dirs})")
        names = resolve_skill_names(prof_home)
        print("  resolved ->", sorted(names))
        check("ruthless-vc VISIBLE only when idea-factory active", "ruthless-vc" in names)
        check("global-demo still visible", "global-demo" in names)
        check("activation wrote an absolute projects path",
              bool(dirs) and dirs[0].endswith("/projects/idea-factory/skills") and Path(dirs[0]).is_absolute())

        # switch to other-proj (has no skills)
        glue.activate(root, profile, "other-proj")
        names = resolve_skill_names(prof_home)
        print("scenario: switch to other-proj ->", sorted(names))
        check("ruthless-vc GONE when switched to other-proj", "ruthless-vc" not in names)
        check("global-demo survives the switch", "global-demo" in names)

        # clear (leave the workspace)
        glue.clear(root, profile)
        names = resolve_skill_names(prof_home)
        print("scenario: clear ->", sorted(names))
        check("ruthless-vc GONE after clear", "ruthless-vc" not in names)
        check("global-demo remains after clear", "global-demo" in names)

        # config not clobbered: unrelated key survives
        cfg_txt = (prof_home / "config.yaml").read_text(encoding="utf-8")
        check("unrelated config key (model) preserved", "tc-code" in cfg_txt)

    print()
    if failures:
        print(f"✗ {len(failures)} FAILED: {failures}")
        return 1
    print("✓ workspace-scoped skills: all checks passed (real engine resolver)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
