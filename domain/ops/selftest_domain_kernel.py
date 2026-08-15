#!/usr/bin/env python3
"""Structural gates over the `domain/` base classes.

Holds the properties the type system cannot express but that must hold. A
discipline has to be an assertion, not a comment.

    python3 domain/ops/selftest_domain_kernel.py
"""
import ast
import glob
import os
import re
import sys

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if REPO not in sys.path:
    sys.path.insert(0, REPO)

from domain import Citizen, Manager, schema                      # noqa: E402
from domain import citizen_registry, manager_registry            # noqa: E402

OK = []


def chk(label, cond, got=None):
    print(("  ✓ " if cond else "  ✗ ") + label + ("" if cond else "  | got: %r" % (got,)))
    OK.append(bool(cond))


def _import_citizens():
    """Import the migrated citizens; one line per citizen."""
    loaded = []
    try:
        import goal.manager                                       # noqa: F401
        loaded.append("goal")
    except ImportError as error:
        print("  (goal 未迁或导入失败:%s)" % error)
    return loaded


def main():
    loaded = _import_citizens()
    print("已迁公民:%s" % (loaded or "无"))

    # ── 1. Dependency surface: no pydantic, no brain-mcp ─────────────────
    banned = ("pydantic", "brain_mcp")
    leaked = [m for m in banned if m in sys.modules]
    chk("声明层没有引入禁用依赖(pydantic / brain-mcp)", not leaked, leaked)

    # ── 2. Every Citizen must have a store and a key ─────────────────────
    for name, cls in citizen_registry().items():
        chk("%s 有 store" % name, cls.__store__ is not None)
        chk("%s 有 key" % name, bool(cls.__key__))
        chk("%s 有 key Field 契约" % name, cls.__key_field__ is not None)

    # ── 2b. Every Document must have a store; singletons have no key ─────
    from domain import document_registry
    for name, cls in document_registry().items():
        chk("%s(单例文档)有 store" % name, cls.__store__ is not None)

    # ── 3. Every Citizen / Document must be owned by a Manager ───────────
    owned = {c.__name__ for m in manager_registry().values() for c in m.__owns__}
    for name in (*citizen_registry(), *document_registry()):
        chk("%s 有 manager" % name, name in owned, sorted(owned))

    # ── 4. A method body may not be `...` ────────────────────────────────
    for mname, mcls in manager_registry().items():
        for fname, fn in mcls.methods():
            chk("%s.%s 方法体不是 `...`" % (mname, fname), not schema.body_is_ellipsis(fn))

    # ── 5. No write-locked field among @write's parameters ───────────────
    for mname, mcls in manager_registry().items():
        leaks = schema.write_locked_leaks(mcls)
        chk("%s 的 @write 无 write-locked 泄漏" % mname, not leaks, leaks)
        for opname, fn in mcls.methods(kind="write"):
            operation = fn.__operation__
            chk("%s.%s target 由本 Manager 拥有" % (mname, opname),
                operation.target in mcls.__owns__)
            chk("%s.%s validators 全部类型化且脚本存在" % (mname, opname),
                all(validator.argv and os.path.isfile(os.path.join(REPO, validator.argv[0]))
                    for validator in operation.validators), operation.validators)

    # ── 6. Every Manager must declare profile and domain ─────────────────
    for mname, mcls in manager_registry().items():
        chk("%s 声明了 domain" % mname, bool(mcls.__domain__))
        chk("%s 持有 typed DomainDefinition" % mname, bool(mcls.__definition__))
        chk("%s 声明了 system operator" % mname,
            bool(mcls.__definition__.operator))
        chk("%s 有 summary(L0 那一行)" % mname, bool(mcls.summary()))

    # ── 7. Every public method needs a docstring: the L1/L2 copy source ──
    for mname, mcls in manager_registry().items():
        for fname, fn in mcls.methods():
            chk("%s.%s 有 docstring" % (mname, fname), bool(schema.summary(fn)))

    # ── 8. The key-shape regex must match ingress's copy exactly ─────────
    #    The two regexes (the declaration layer's KEY_RE and ingress's SLUG_RE)
    #    are a deliberate duplication: one is a domain constraint, the other a
    #    security boundary, and they live in different dependency layers.
    #    A duplication has to be an assertion, not a comment.
    from domain.citizen import KEY_RE
    ingress_path = os.path.join(REPO, "brain-mcp", "kernel", "boundary", "ingress.py")
    ingress_src = open(ingress_path, encoding="utf-8").read()
    match = re.search(r'^SLUG_RE\s*=\s*re\.compile\(r"([^"]+)"\)', ingress_src, re.M)
    chk("ingress.SLUG_RE 找得到", bool(match))
    if match:
        chk("domain.KEY_RE 与 ingress.SLUG_RE 逐字相同",
            KEY_RE.pattern == match.group(1), (KEY_RE.pattern, match.group(1)))

    # ── 9. Delegating resource modules may hold no URI literal ───────────
    #    Those modules are zero-logic adapters now. If someone puts a
    #    "temporary" implementation back in, this goes red: it holds the rule
    #    that there is exactly one implementation.
    for delegated in (os.path.join(REPO, "brain-mcp", "domains", "goal", "goal_resources.py"),
                      os.path.join(REPO, "brain-mcp", "domains", "project",
                                   "project_resources.py")):
        if not os.path.isfile(delegated):
            continue
        src = open(delegated, encoding="utf-8").read()
        body = "\n".join(ln for ln in src.splitlines()
                         if not ln.lstrip().startswith("#"))
        body = re.sub(r'""".*?"""', "", body, flags=re.S)          # strip docstrings
        leaked = re.findall(r'"(?:area|goal|project)://[^"]*"', body)
        chk("%s 已是纯委派(无 URI 字面量)" % os.path.basename(delegated),
            not leaked, leaked)

    # ── 10. Manager exceptions must be in the family the boundary maps ───
    #    The boundary maps error codes by exception family:
    #      CitizenNotFound → not-found · ConflictError → conflict
    #      InvariantError / CitizenError → validation · anything else → fallback
    #    The fallback means "the service is down" and callers retry blindly. So a
    #    contract refusal raising an out-of-family `ValueError` or bare
    #    `RuntimeError` degrades from "you passed the wrong thing" into "try
    #    again later" — and no number of retries helps.
    #
    #    Exempt: cases like `_port()`, where the runtime really is unwired and a
    #    bare RuntimeError is correct.
    family_exempt = {"未知端口", "端口未注入"}
    #    `domain/manager.py` is excluded: it is the base (decorator definitions),
    #    and its TypeErrors are declaration-time errors that blow up at import and
    #    never reach a request boundary. Including it would force declaration-time
    #    errors into the citizen exception family, conflating two different things.
    for manager_py in sorted(glob.glob(os.path.join(REPO, "*", "manager.py"))):
        if os.path.basename(os.path.dirname(manager_py)) == "domain":
            continue
        tree = ast.parse(open(manager_py, encoding="utf-8").read(), filename=manager_py)
        stray = []
        for node in ast.walk(tree):
            if not (isinstance(node, ast.Raise) and isinstance(node.exc, ast.Call)):
                continue
            name = getattr(node.exc.func, "id", None)
            if name not in ("ValueError", "RuntimeError", "TypeError", "Exception"):
                continue
            text = ast.get_source_segment(open(manager_py, encoding="utf-8").read(), node) or ""
            if any(mark in text for mark in family_exempt):
                continue
            stray.append("%s:%d %s" % (os.path.basename(os.path.dirname(manager_py)),
                                       node.lineno, name))
        chk("%s/manager.py 只抛边界翻得出来的异常族"
            % os.path.basename(os.path.dirname(manager_py)), not stray, stray)

    print("\ndomain kernel selftest: %d 过 · %d 败" % (sum(OK), len(OK) - sum(OK)))
    return all(OK)


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
