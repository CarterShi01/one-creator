"""Where the long prose lives.

A remit or a procedure is measured in kilobytes — the retired declarations had a
median of 3.2 KB apiece — so it stays in markdown and the class holds only
identity and composition.  Inlining it as a triple-quoted string reads fine for
two profiles and stops being readable at thirty.

Layout, and why the two differ:

    profiles/architect.py  ->  profiles/architect.md      one class, one body, side by side
    skills/design.py       ->  skills/bodies/<name>.md    several small classes per module

A profile class carries its own equipment list, so pairing it 1:1 with its body
keeps both in view. A skill class is a handful of lines whose whole content is
the body, so the bodies share one directory named for the skill rather than for
the module that happens to hold the class.
"""
from __future__ import annotations

import re
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_FRONTMATTER = re.compile(r"\A---\n.*?\n---\n+", re.DOTALL)


def _read(path: Path) -> str:
    if not path.is_file():
        raise FileNotFoundError(
            f"missing body: {path.relative_to(_HERE.parents[2])} — a Skill with no "
            "procedure is refused by the framework, so declare the file or drop "
            "the declaration."
        )
    # The retired markdown carried YAML frontmatter duplicating name/description.
    # Identity now lives in the class, so the frontmatter is stripped rather than
    # translated: keeping it would give one declaration two places to disagree.
    return _FRONTMATTER.sub("", path.read_text(encoding="utf-8")).strip()


def profile(name: str) -> str:
    """The remit of one profile, from ``profiles/<name>.md``."""
    return _read(_HERE / "profiles" / f"{name}.md")


def skill(name: str) -> str:
    """The procedure of one skill, from ``skills/bodies/<name>.md``."""
    return _read(_HERE / "skills" / "bodies" / f"{name}.md")


__all__ = ["profile", "skill"]
