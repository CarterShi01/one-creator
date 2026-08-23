#!/usr/bin/env python3
"""Carry the retired role bodies across, and report what a human still has to fix.

    python3 oc_app/tests/migration/carry_bodies.py            # report only
    python3 oc_app/tests/migration/carry_bodies.py --write     # write profiles/<name>.md

Three things are removed mechanically because they are provably not part of any
one identity:

* the YAML frontmatter — identity lives in the class now;
* the `OC Hand 执行纪律` section — byte-identical across twenty of the
  thirty-nine bodies, so it describes how any hand works a card, not who this
  profile is;
* the `记忆纪律` section — same shape, and it names another domain's storage.

Everything else is left alone and the residue is reported: a body still naming
an oc_app operation needs a human to rewrite that sentence, because only a human
can tell whether the sentence carries craft worth keeping.
"""
from __future__ import annotations

import pathlib
import re
import sys

REPO = pathlib.Path(__file__).resolve().parents[3]
SOURCE = REPO / "oc_app/domains/team/infrastructure/declaration_data/core/roles"
TARGET = REPO / "oc_app/domains/team/profiles"

_FRONTMATTER = re.compile(r"\A---\n.*?\n---\n+", re.DOTALL)
_SHARED_SECTIONS = re.compile(
    r"\n##\s*(?:OC Hand 执行纪律|记忆纪律)[^\n]*\n.*?(?=\n## |\Z)", re.DOTALL)
_OC_APP_TOKENS = re.compile(
    r"\b(team_commit|kanban_[a-z_]+|work_[a-z_]+|my_work|goal_[a-z_]+|"
    r"project_upsert|memory_[a-z_]+|notebook_[a-z_]+|workitem_[a-z_]+|"
    r"learn_deposit|recall_[a-z_]+|brain-mcp|Brain MCP|/do\b|/work\b)")


def carry(name: str) -> tuple[str, list[str]]:
    text = (SOURCE / f"{name}.md").read_text(encoding="utf-8")
    text = _FRONTMATTER.sub("", text)
    text = _SHARED_SECTIONS.sub("", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip() + "\n"
    residue = sorted({m.group() for m in _OC_APP_TOKENS.finditer(text)})
    return text, residue


def main(argv: list[str]) -> int:
    write = "--write" in argv
    names = sorted(p.stem for p in SOURCE.glob("*.md") if not p.stem.startswith("_"))
    dirty = 0
    for name in names:
        body, residue = carry(name)
        if write:
            (TARGET / f"{name}.md").write_text(body, encoding="utf-8")
        if residue:
            dirty += 1
            print(f"  {name:26} {len(body):5}字符  残留: {' '.join(residue)}")
    print(f"\n{len(names)} 份正文；{dirty} 份仍引用 oc_app，需要人工改写"
          f"{'（已写出）' if write else '（未写出，加 --write）'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
