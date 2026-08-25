"""Load a host command's procedure body from ``bodies/<name>.md``.

The bodies migrated verbatim from the retired ``distribution/entrypoints/specs``.
Their YAML frontmatter (description / argument-hint / capability requirements)
duplicated identity that now lives in the class and in the Contexture Prompt, so
it is stripped rather than translated — one declaration, one place to disagree.
"""
from __future__ import annotations

import re
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_FRONTMATTER = re.compile(r"\A---\n.*?\n---\n+", re.DOTALL)


def command(name: str) -> str:
    path = _HERE / "bodies" / f"{name}.md"
    if not path.is_file():
        raise FileNotFoundError(f"missing command body: {path}")
    return _FRONTMATTER.sub("", path.read_text(encoding="utf-8")).strip()


__all__ = ["command"]
