#!/usr/bin/env python3
"""Emit one class per profile from the frozen baseline.

    python3 oc_app/tests/migration/emit_profiles.py --write

Mechanical only: labels and the equipment list come from the baseline, the remit
comes from the body already carried across. Anything requiring judgement — which
skills survive, what a demoted skill becomes — was decided before this runs and
is expressed as the skill registry below.
"""
from __future__ import annotations

import importlib
import json
import pathlib
import re
import sys

REPO = pathlib.Path(__file__).resolve().parents[3]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

TARGET = REPO / "oc_app/domains/team/profiles"
SKILL_MODULES = ("design", "engineering", "knowledge", "orchestration", "product", "security")
HAND_CONST = {"claude-code": "CLAUDE_CODE", "codex": "CODEX", "hermes": "HERMES"}


def registry() -> dict[str, tuple[str, str]]:
    """skill name -> (module, class name), built by asking each class its name."""
    out: dict[str, tuple[str, str]] = {}
    for module_name in SKILL_MODULES:
        module = importlib.import_module(f"oc_app.domains.team.skills.{module_name}")
        for class_name in module.__all__:
            out[getattr(module, class_name)().name] = (module_name, class_name)
    return out


def class_name(profile: str) -> str:
    return "".join(part.capitalize() for part in re.split(r"[-_]", profile))


def emit(name: str, view: dict, skills: dict[str, tuple[str, str]]) -> str:
    kept = sorted(s for s in view["skills"] if s in skills)
    imports: dict[str, list[str]] = {}
    for skill in kept:
        module, klass = skills[skill]
        imports.setdefault(module, []).append(klass)

    # Every hand the class names, primary and fallback alike, has to be imported.
    used = [HAND_CONST[view["hand"]]]
    used += [HAND_CONST[h] for h in view["fallback_hands"] if HAND_CONST[h] not in used]
    lines = ["from __future__ import annotations", "", "from .. import bodies",
             f"from ..hands import {', '.join(sorted(used))}", "from ..profile import Profile"]
    for module in sorted(imports):
        lines.append(f"from ..skills.{module} import {', '.join(sorted(imports[module]))}")

    labels = [f"hand = {HAND_CONST[view['hand']]}"]
    if view["division"]:
        labels.append(f'division = "{view["division"]}"')
    if view["model"]:
        labels.append(f'model = "{view["model"]}"')
    if view["project"] != "*":
        labels.append(f'project = "{view["project"]}"')
    if view["fallback_hands"]:
        joined = ", ".join(HAND_CONST[h] for h in view["fallback_hands"])
        labels.append(f"fallback_hands = ({joined},)")

    body = [f'    {label}' for label in labels]
    skill_args = "".join(f"                {skills[s][1]}(),\n" for s in kept)
    lines += ["", "", f"class {class_name(name)}(Profile):",
              *body, "",
              "    def __init__(self) -> None:",
              "        super().__init__(",
              f'            name="{name}",',
              f'            description="{short(view["description"])}",',
              f'            instructions=bodies.profile("{name}"),']
    if kept:
        lines += ["            skills=[", skill_args.rstrip("\n"), "            ],"]
    lines += ["        )", "", "", f'__all__ = ["{class_name(name)}"]', ""]
    return "\n".join(lines)


def short(description: str, limit: int = 90) -> str:
    """The routing card. The retired text appended 【交付物】/【不做】; those are in
    the remit body, where they can be read in full one `open` away."""
    text = " ".join(description.split())
    for marker in ("；【交付物】", ";【交付物】", "【交付物】"):
        text = text.split(marker, 1)[0]
    text = text.rstrip(" ;；,，")
    if len(text) > limit:
        text = text[:limit - 1].rstrip(" ;；,，") + "…"
    return text.replace('"', "'")


def main(argv: list[str]) -> int:
    baseline = json.loads(
        (REPO / "oc_app/tests/migration/baseline.json").read_text(encoding="utf-8"))
    skills = registry()
    write = "--write" in argv
    for name, view in sorted(baseline["profiles"].items()):
        if name == "architect":
            continue                      # hand-written first, left as the reference
        source = emit(name, view, skills)
        if write:
            (TARGET / f"{name.replace('-', '_')}.py").write_text(source, encoding="utf-8")
    print(f"{'wrote' if write else 'would write'} {len(baseline['profiles']) - 1} profiles")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
