#!/usr/bin/env python3
"""A gate against **hardcoded-depth repo-root path arithmetic**.

    python3 brain-mcp/tests/selftest_repo_root_anchors.py

## This is a family of bugs, not four coincidences

    1. verify_goal_layer's directory listing -- a directory move left
       the listing hardcoded to the old depth
    2. _TEAM_FILES pointing at a capability/ directory that had already
       been removed
    3. projects_registry.decl_path() -- a directory move added a level
       and the dirname chain wasn't updated to match
    4. oc_store.default_home() -- a historical case; that fallback has
       since been removed outright along with the Storage cutover

**Two properties in common, and both are needed for the bug to be
invisible**:

  - The path is computed by **counting `dirname` calls**, and
    refactoring moves directories around.
  - When the count is wrong, there's a layer of **silent degradation**
    that catches the failure (an unreadable path returns `{}`, or a
    missing directory just gets created).

The second property is what let these live so long -- no gate ever went
red, the affected half of the feature just silently stopped working.
`declarations()`'s "declared but not materialized on this hand" branch
had been dead since one such directory move, and the premise behind
on-demand materialization rests on exactly that branch.

## How this gate decides

**Only chains of ≥3 `dirname` levels are examined.** A two-level chain
has a legitimate use -- finding a sibling package directory
(`domains/store`, `kernel/intent`) -- and that isn't repo-root-seeking
behavior; every one of the four real cases above was three levels or
deeper. "Walk up to some root" was never going to take only two hops in
the first place.

For every occurrence of this pattern, the gate **actually evaluates
it**, and asserts the result lands in exactly `{repo root, brain-mcp
root}` -- a path anchor inside this repo can only legitimately be one
of those two; landing anywhere else (especially the repo's **parent**
directory) means the depth count was wrong.

**This gate doesn't require rewriting the code.** Walking up from an
anchor file (`while not isfile(_paths.py)`) is a better pattern, but
this gate only checks whether the *result* is correct -- which means it
works for either style.

Dependency surface: stdlib only.
"""
import ast
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BRAIN = os.path.join(REPO, "brain-mcp")
OK = []

# The roots this is allowed to resolve to. Anything else means the depth count was wrong.
ANCHORS = {REPO: "repo 根", BRAIN: "brain-mcp 根"}

# Exemptions: cases that are **not** computing a repo anchor. Each one must state what it's actually computing.
EXEMPT = {
    # (relative path, line number) -> reason
}


def chk(label, cond, got=None):
    print(("  ✓ " if cond else "  ✗ ") + label + ("" if cond else "\n      got: %r" % (got,)))
    OK.append(bool(cond))


def _chains(path):
    """Finds every expression in this file that nests dirname calls >=2 levels deep, returning (line number, depth, starting point)."""
    tree = ast.parse(open(path, encoding="utf-8").read(), filename=path)
    # Only the **outermost** chain is kept. `ast.walk` also visits
    #    nested inner Calls, so a three-level chain would otherwise get
    #    counted twice -- once as three levels, and again as the inner
    #    two-level chain nested inside it -- and that inner one naturally
    #    computes a different directory. The first version of this gate
    #    had exactly this bug and produced 7 false positives (a buggy
    #    gate is worse than no gate at all, because it trains people to
    #    ignore red).
    nested = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and _is_dirname(node.func) and node.args:
            arg = node.args[0]
            if isinstance(arg, ast.Call) and _is_dirname(arg.func):
                nested.add(id(arg))
    out = []
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and _is_dirname(node.func)):
            continue
        if id(node) in nested:
            continue                                   # it's nested inside another chain
        depth, inner = 0, node
        while isinstance(inner, ast.Call) and _is_dirname(inner.func):
            depth += 1
            inner = inner.args[0] if inner.args else None
        # **Only chains of >=3 levels are examined.** A two-level
        # chain has a legitimate use -- finding a **sibling package
        # directory** (`workitem_store`'s `domains/store`, `surface`'s
        # `kernel/intent`) -- which isn't repo-root-seeking behavior, so
        # the check doesn't apply. All four real cases in this family
        # were 3 levels or deeper; "walk up to some root" was never
        # going to take only two hops.
        if depth < 3:
            continue
        # starting point: is it `abspath(__file__)`, or already a directory-shaped name
        from_file = isinstance(inner, ast.Call) and "abspath" in ast.dump(inner)
        out.append((node.lineno, depth, from_file, _name_of(inner)))
    return out


def _is_dirname(func):
    return isinstance(func, ast.Attribute) and func.attr == "dirname"


def _name_of(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Call):
        return ast.dump(node)[:40]
    return "?"


def _resolve(path, depth, from_file, start):
    """Actually evaluates the chain. When the starting point is a variable like `_HERE` that's already had dirname applied once, one fewer level is subtracted."""
    base = os.path.dirname(os.path.abspath(path))
    levels = depth - 1 if from_file else depth
    # patterns like `_HERE = dirname(abspath(__file__))`: the name itself already means "this file's own directory"
    if not from_file and start in ("_HERE", "HERE", "_DIR", "here"):
        levels = depth
    result = base
    for _ in range(levels):
        result = os.path.dirname(result)
    return result


def main():
    print("── 逐处把 dirname 链真的算一遍 ──────────────────────────────")
    checked, bad = 0, []
    for root, dirs, files in os.walk(BRAIN):
        dirs[:] = [d for d in dirs if d not in ("__pycache__", "node_modules", ".git")]
        for name in sorted(files):
            if not name.endswith(".py"):
                continue
            path = os.path.join(root, name)
            rel = os.path.relpath(path, REPO)
            try:
                chains = _chains(path)
            except SyntaxError:
                continue
            for lineno, depth, from_file, start in chains:
                if (rel, lineno) in EXEMPT:
                    continue
                checked += 1
                got = _resolve(path, depth, from_file, start)
                if got not in ANCHORS:
                    bad.append("%s:%d 算出 %s(dirname×%d,起点 %s)"
                               % (rel, lineno, got.replace(REPO, "<repo>"), depth, start))

    chk("扫到了 dirname 链(闸没空转)", checked >= 8, checked)
    chk("★ 每条 dirname 链都落在 repo 根或 brain-mcp 根 —— "
        "算到别处(尤其是 repo 的**父目录**)必是数错了层", not bad, bad)

    print("\n共 %d 处;repo 根 = %s" % (checked, REPO))
    print("repo root anchors selftest: %d 过 · %d 败" % (sum(OK), len(OK) - sum(OK)))
    return all(OK)


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
