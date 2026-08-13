#!/usr/bin/env python3
"""Reject newly added ADR references and dated history notes in source.

Usage:
    check_comment_hygiene.py [<base-ref>]     # default: origin/master

Only *added* lines are inspected, so the existing backlog never blocks a PR
while new drift always does. Escape hatch: append `noqa: comment-hygiene`.

See docs/design/code-comment-convention.md §5.
"""
import re
import subprocess
import sys

SUFFIXES = ("*.py", "*.ts", "*.tsx", "*.js", "*.jsx")

# ADR tooling legitimately spells ADR ids in code (parsers, error messages).
ALLOW_PREFIXES = ("docs/adr/scripts/", "project/documents/ops/",
                  "tools/check_comment_hygiene.py")

ADR_REF = re.compile(r"\bADR[\s\-_]*\d{3,4}\b", re.I)
DATE = re.compile(r"\b20\d\d-\d\d-\d\d\b")
COMMENT = re.compile(r"^\s*(#|//|\*(?!/))")
ESCAPE = re.compile(r"noqa:\s*comment-hygiene")


def added_lines(base):
    """Yield (path, line_no, text) for every added line in the diff."""
    diff = subprocess.run(
        ["git", "diff", "-U0", f"{base}...HEAD", "--", *SUFFIXES],
        capture_output=True, text=True).stdout
    path, lineno = None, 0
    for raw in diff.splitlines():
        if raw.startswith("+++ b/"):
            path, lineno = raw[6:], 0
        elif raw.startswith("@@"):
            m = re.search(r"\+(\d+)", raw)
            lineno = int(m.group(1)) if m else 0
        elif raw.startswith("+") and path:
            yield path, lineno, raw[1:]
            lineno += 1


def main(argv):
    base = argv[1] if len(argv) > 1 else "origin/master"
    problems = []
    for path, lineno, text in added_lines(base):
        if path.startswith(ALLOW_PREFIXES) or ESCAPE.search(text):
            continue
        if ADR_REF.search(text):
            problems.append((path, lineno, "ADR reference in source", text))
        elif COMMENT.match(text) and DATE.search(text):
            problems.append((path, lineno, "dated history note", text))

    for path, lineno, why, text in problems:
        print(f"::error file={path},line={lineno}::{why}: {text.strip()[:100]}")
    if problems:
        print(f"\n{len(problems)} violation(s). Comments record the end state "
              f"only — ADR rationale lives in docs/adr/, history in git blame.\n"
              f"See docs/design/code-comment-convention.md")
        return 1
    print("comment hygiene: clean")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
