#!/usr/bin/env python3
"""Prove a rewrite touched only comments and docstrings, never code.

Usage:
    assert_comment_only.py <git-ref> <path> [<path> ...]
    assert_comment_only.py --staged <path> [<path> ...]

Exits 0 when every path is semantically identical to its version at <git-ref>,
1 otherwise (offending paths are printed). Python is checked by comparing
docstring-stripped ASTs; TS/JS by comparing comment-stripped token streams.

See docs/design/80-verification/documentation.md.
"""
import ast
import subprocess
import sys

DOC_OWNERS = (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
JS_SUFFIXES = (".ts", ".tsx", ".js", ".jsx", ".mts", ".cts")


def _is_docstring(stmt):
    return (isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant)
            and isinstance(stmt.value.value, str))


def normalize_python(src):
    """AST with every docstring removed. Comments never enter the AST at all."""
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if isinstance(node, DOC_OWNERS) and node.body and _is_docstring(node.body[0]):
            node.body = node.body[1:] or [ast.Pass()]
    return ast.dump(tree)  # attributes (line/col) excluded by default


def normalize_js(src):
    """Token-ish stream with comments dropped and whitespace collapsed.

    Hand-rolled because the repo has no node_modules; handles the four
    constructs that can contain comment-like bytes: strings, template
    literals, regex literals, and comments themselves.
    """
    out, i, n = [], 0, len(src)
    prev = ""  # last significant char, decides regex-vs-divide
    while i < n:
        c = src[i]
        nxt = src[i + 1] if i + 1 < n else ""
        if c == "/" and nxt == "/":
            i = src.find("\n", i)
            if i < 0:
                break
        elif c == "/" and nxt == "*":
            end = src.find("*/", i + 2)
            i = n if end < 0 else end + 2
        elif c in "\"'":
            j = i + 1
            while j < n and src[j] != c:
                j += 2 if src[j] == "\\" else 1
            out.append(src[i:j + 1])
            prev, i = c, j + 1
        elif c == "`":
            j, depth = i + 1, 0
            while j < n:
                if src[j] == "\\":
                    j += 2
                    continue
                if src[j] == "{" and src[j - 1] == "$":
                    depth += 1
                elif src[j] == "}" and depth:
                    depth -= 1
                elif src[j] == "`" and not depth:
                    break
                j += 1
            out.append(src[i:j + 1])
            prev, i = "`", j + 1
        elif (c == "/" and prev not in ")]}" and prev != "<" and nxt != ">"
              and not (prev.isalnum() or prev in "_$")):
            # prev == "<" (closing tag `</x>`) or nxt == ">" (self-closing
            # `/>`) rule out JSX slashes, which otherwise get misread as a
            # regex literal opening and swallow real code up to the next
            # unrelated "/", hiding comments inside that span from every
            # other check in this module.
            j, klass = i + 1, False  # regex literal
            while j < n:
                if src[j] == "\\":
                    j += 2
                    continue
                if src[j] == "[":
                    klass = True
                elif src[j] == "]":
                    klass = False
                elif src[j] == "/" and not klass:
                    break
                j += 1
            while j + 1 < n and src[j + 1].isalpha():
                j += 1
            out.append(src[i:j + 1])
            prev, i = "/", j + 1
        elif c.isspace():
            if out and out[-1] != " ":
                out.append(" ")
            i += 1
        else:
            out.append(c)
            prev, i = c, i + 1
    return "".join(out).strip()


def normalize(path, src):
    if path.endswith(".py"):
        return normalize_python(src)
    if path.endswith(JS_SUFFIXES):
        return normalize_js(src)
    return None  # unsupported extension: skipped, not failed


def read_ref(ref, path):
    r = subprocess.run(["git", "show", f"{ref}:{path}"],
                       capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else None


def main(argv):
    if len(argv) < 3:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    ref = "" if argv[1] == "--staged" else argv[1]
    failed, checked, skipped = [], 0, 0
    for path in argv[2:]:
        old = read_ref(ref, path)
        if old is None:
            skipped += 1  # new file: nothing to compare against
            continue
        try:
            new = open(path, encoding="utf-8").read()
        except FileNotFoundError:
            failed.append(f"{path}: deleted")
            continue
        try:
            a, b = normalize(path, old), normalize(path, new)
        except SyntaxError as e:
            failed.append(f"{path}: does not parse — {e}")
            continue
        if a is None:
            skipped += 1
            continue
        checked += 1
        if a != b:
            failed.append(f"{path}: CODE CHANGED")
    for f in failed:
        print(f"  ✗ {f}", file=sys.stderr)
    print(f"comment-only check: {checked} verified, {skipped} skipped, "
          f"{len(failed)} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
