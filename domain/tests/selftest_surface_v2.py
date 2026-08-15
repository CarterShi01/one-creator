#!/usr/bin/env python3
"""Red/green contract tests for DomainSurface v2."""
from __future__ import annotations

import ast
import json
import sys
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from domain.surface_compile.catalog import compile_catalog  # noqa: E402
from domain.surface_compile.discover import manager_class, manifests  # noqa: E402
from domain.operation import WRITE_KINDS  # noqa: E402
from domain.refs import RefError, operation_ref  # noqa: E402


def check(label: str, condition: bool, detail: object = None) -> None:
    print(("  ✓ " if condition else "  ✗ ") + label
          + ("" if condition else f" | {detail!r}"))
    if not condition:
        raise AssertionError(label)


def main() -> int:
    first = compile_catalog(REPO)
    second = compile_catalog(REPO)
    check("same source produces the same catalog digest",
          first.content_digest == second.content_digest)
    document = first.to_dict()
    check("catalog schema is v2", document["schema"] == "oc.domain-surface-catalog/2")
    check("all ten concrete Domains are present", len(first.domains) == 10)

    v1 = {str(doc["domain"]): doc for _, doc in manifests(REPO)}
    for surface in first.domains:
        name = surface.definition.ref.parts[0]
        old = v1[name]
        manager = manager_class(name)
        old_mutations = ({method for kind in WRITE_KINDS
                          for method, _fn in manager.methods(kind=kind)}
                         if manager else
                         {str(item["name"]) for item in old.get("mutations") or []})
        new_mutations = {item.source_name for item in surface.operations
                         if item.kind == "mutation"}
        check(f"{name}: every declared mutation is represented", old_mutations == new_mutations,
              (old_mutations - new_mutations, new_mutations - old_mutations))
        old_resources = ({str(getattr(fn, "__address__"))
                          for _method, fn in manager.methods(kind="read")
                          if getattr(fn, "__address__", None)}
                         if manager else
                         {str(item["uriTemplate"])
                          for item in (old.get("resources") or {}).get("read") or []})
        new_resources = {item.uri_template for item in surface.resources}
        check(f"{name}: every declared resource is represented", old_resources == new_resources)
        check(f"{name}: truth owner is unchanged",
              surface.definition.truth.owner == name)

    try:
        operation_ref("project", "claude-code")
    except RefError:
        pass
    else:
        raise AssertionError("Hand identity was accepted in OperationRef")
    print("  ✓ stable refs reject Hand/runtime identities")

    banned = {"team", "brain_mcp", "agent_profile", "distribution"}
    leaks = []
    for path in sorted((REPO / "domain").rglob("*.py")):
        if "tests" in path.parts:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            names = []
            if isinstance(node, ast.Import):
                names = [alias.name.split(".")[0] for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module.split(".")[0]]
            for imported in names:
                if imported in banned:
                    leaks.append(f"{path.relative_to(REPO)}:{node.lineno}:{imported}")
    check("Domain production code has no upward imports", not leaks, leaks)

    rendered = json.dumps(first.to_dict(), ensure_ascii=False, sort_keys=True)
    check("catalog carries no Hand/wire/endpoint fields",
          all(token not in rendered for token in ('"hand":', '"wire_name":',
                                                   '"api_binding":',
                                                   '"endpoint_template":',
                                                   '"commands":')))
    print("DomainSurface v2 selftest: all green")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
