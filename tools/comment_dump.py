#!/usr/bin/env python3
"""Dump every comment and docstring that still needs work, verbatim.

Usage:
    comment_dump.py <path> [<path> ...]

Prints each block between markers so it can be matched exactly for replacement,
without reading whole source files. Contiguous `#` comment lines are grouped
into one block, since they are almost always rewritten together.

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
ROOT = subprocess.run(["git", "rev-parse", "--show-toplevel"],
                      capture_output=True, text=True).stdout.strip()


def needs_work(text):
    return bool(CJK.search(text) or ADR.search(text) or DATE.search(text))


def python_blocks(src):
    """Yield (lineno, kind, text): grouped # comments, then docstrings."""
    lines = src.split("\n")
    comments = {}
    try:
        for tok in tokenize.generate_tokens(io.StringIO(src).readline):
            if tok.type == tokenize.COMMENT:
                comments[tok.start[0]] = tok.string
    except (tokenize.TokenError, IndentationError, SyntaxError):
        pass
    # Group runs of whole-line comments
    used, group = set(), []
    for ln in sorted(comments):
        if ln in used:
            continue
        run = [ln]
        nxt = ln + 1
        while nxt in comments and lines[nxt - 2].strip().startswith("#"):
            run.append(nxt)
            nxt += 1
        used.update(run)
        text = "\n".join(lines[n - 1] for n in run)
        group.append((run[0], "comment", text))
    yield from group

    try:
        tree = ast.parse(src)
    except SyntaxError:
        return
    owners = (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
    for node in ast.walk(tree):
        if isinstance(node, owners):
            doc = ast.get_docstring(node, clean=False)
            if doc:
                yield getattr(node, "lineno", 0), "docstring", doc


def _trailing_comment_start(line):
    """Index of a real trailing `//` in `line`, honoring string literals, or None.

    A naive `"//" in line` false-positives on scheme strings like `project://demo`.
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


def js_blocks(src):
    """Yield (lineno, kind, text) for grouped // runs and /* */ blocks."""
    lines = src.split("\n")
    i, n = 0, len(lines)
    while i < n:
        s = lines[i].strip()
        if s.startswith("/*") or s.startswith("{/*"):
            start = i
            while i < n and "*/" not in lines[i]:
                i += 1
            yield start + 1, "block", "\n".join(lines[start:i + 1])
        elif s.startswith("//"):
            start = i
            while i < n and lines[i].strip().startswith("//"):
                i += 1
            yield start + 1, "line", "\n".join(lines[start:i])
            continue
        else:
            idx = _trailing_comment_start(lines[i])
            if idx is not None:
                yield i + 1, "trailing", lines[i][idx:]
        i += 1


def main(argv):
    for path in argv[1:]:
        try:
            src = open(path, encoding="utf-8").read()
        except (OSError, UnicodeDecodeError):
            continue
        blocks = (python_blocks(src) if path.endswith(".py")
                  else js_blocks(src) if path.endswith((".ts", ".tsx", ".js", ".jsx"))
                  else [])
        hits = [b for b in blocks if needs_work(b[2])]
        if not hits:
            continue
        print(f"\n######## {os.path.relpath(path, ROOT) if ROOT else path}")
        for lineno, kind, text in sorted(hits):
            print(f"<<<<<<<< L{lineno} {kind}")
            print(text)
            print(">>>>>>>>")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
