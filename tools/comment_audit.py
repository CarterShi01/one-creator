#!/usr/bin/env python3
"""Report comments and docstrings that still need work, ignoring code strings.

Usage:
    comment_audit.py <path> [<path> ...]     # files or directories
    comment_audit.py --summary <path> ...    # totals only

Flags three things per file: CJK inside comments or docstrings, ADR references,
and dated history notes. Unlike a plain grep this never counts runtime strings,
which legitimately stay in the project's language.

See docs/design/80-verification/verification.md
"""
import ast
import io
import os
import re
import subprocess
import sys
import tokenize

CJK = re.compile(r"[一-鿿]")
ADR = re.compile(r"\bADR[\s\-_]*\d{3,4}\b", re.I)
DATE = re.compile(r"\b20\d\d-\d\d-\d\d\b")
JS_CMT = re.compile(r"^\s*(//|/\*|\*(?!/))")
ROOT = subprocess.run(["git", "rev-parse", "--show-toplevel"],
                      capture_output=True, text=True).stdout.strip()


def python_comment_text(src):
    """Yield (lineno, text) for every comment and docstring in a Python file."""
    try:
        for tok in tokenize.generate_tokens(io.StringIO(src).readline):
            if tok.type == tokenize.COMMENT:
                yield tok.start[0], tok.string
    except (tokenize.TokenError, IndentationError, SyntaxError):
        return
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return
    owners = (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
    for node in ast.walk(tree):
        if isinstance(node, owners):
            doc = ast.get_docstring(node, clean=False)
            if doc:
                yield getattr(node, "lineno", 0), doc


def _trailing_slash_slash(line):
    """Index of a real `//` comment start in `line`, honoring string literals.

    A naive substring search false-positives on scheme strings like
    `project://demo`.
    """
    quote = None
    i, n = 0, len(line)
    while i < n:
        c = line[i]
        if quote:
            if c == "\\":
                i += 2
                continue
            if c == quote:
                quote = None
            i += 1
            continue
        if c in "\"'`":
            quote = c
            i += 1
            continue
        if c == "/" and i + 1 < n and line[i + 1] == "/":
            return i
        i += 1
    return None


def js_comment_text(src):
    """Yield (lineno, text) for // and /* */ comment lines in a JS/TS file."""
    in_block = False
    for i, line in enumerate(src.split("\n"), 1):
        stripped = line.strip()
        if in_block:
            yield i, line
            if "*/" in stripped:
                in_block = False
        elif stripped.startswith("/*") or stripped.startswith("{/*"):
            yield i, line
            in_block = "*/" not in stripped
        elif JS_CMT.match(line):
            yield i, line
        else:
            idx = _trailing_slash_slash(line)
            if idx is not None:
                yield i, line[idx:]


def audit(path):
    try:
        src = open(path, encoding="utf-8").read()
    except (OSError, UnicodeDecodeError):
        return 0, 0, 0
    if path.endswith(".py"):
        chunks = list(python_comment_text(src))
    elif path.endswith((".ts", ".tsx", ".js", ".jsx")):
        chunks = list(js_comment_text(src))
    else:
        return 0, 0, 0
    zh = sum(1 for _, t in chunks for ln in t.split("\n") if CJK.search(ln))
    adr = sum(len(ADR.findall(t)) for _, t in chunks)
    dates = sum(len(DATE.findall(t)) for _, t in chunks)
    return zh, adr, dates


def expand(paths):
    out = []
    for p in paths:
        if os.path.isdir(p):
            listing = subprocess.run(
                ["git", "ls-files", f"{p}/*.py", f"{p}/*.ts", f"{p}/*.tsx",
                 f"{p}/*.js", f"{p}/*.jsx"],
                cwd=ROOT, capture_output=True, text=True).stdout
            out += [os.path.join(ROOT, x) for x in listing.split("\n") if x.strip()]
        elif p.endswith((".py", ".ts", ".tsx", ".js", ".jsx")):
            out.append(p)
    return sorted(set(out))


def main(argv):
    summary = "--summary" in argv
    paths = expand([a for a in argv[1:] if not a.startswith("--")])
    rows, tz, ta, td = [], 0, 0, 0
    for p in paths:
        zh, adr, dates = audit(p)
        tz, ta, td = tz + zh, ta + adr, td + dates
        if zh or adr or dates:
            rows.append((zh + adr + dates, zh, adr, dates,
                         os.path.relpath(p, ROOT)))
    rows.sort(reverse=True)
    if not summary:
        if rows:
            print(f"{'work':>5} {'zh':>4} {'ADR':>4} {'date':>4}  file")
        for w, zh, adr, dates, f in rows:
            print(f"{w:5} {zh:4} {adr:4} {dates:4}  {f}")
    print(f"\n{len(paths)} files scanned | {len(rows)} need work | "
          f"zh-comment-lines={tz} ADR-refs={ta} dates={td}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
