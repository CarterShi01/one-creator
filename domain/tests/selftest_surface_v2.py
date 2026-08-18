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

from domain.compiler import discover  # noqa: E402
from domain.compiler.catalog import compile_catalog  # noqa: E402
from domain.compiler.discover import manager_class, manifests  # noqa: E402
from domain.compiler.reflect import compile_surface  # noqa: E402
from domain.compiler.serialize import source_digest  # noqa: E402
from domain.operation import WRITE_KINDS  # noqa: E402
from domain.refs import RefError, operation_ref  # noqa: E402

# The digest of no input at all: what a Domain hashes to once its source files
# stop being found.
EMPTY_SOURCE_DIGEST = source_digest(REPO, [])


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
    check("all eleven concrete Domains are present", len(first.domains) == 11)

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
        check(f"{name}: source digest covers real files",
              surface.source_digest != EMPTY_SOURCE_DIGEST)

    # A Domain's directory is declared, not inferred from its name. Point one at
    # a directory that is not there and the compiler must say so. Without the
    # check this call returns a perfectly valid surface whose `source_digest` is
    # the digest of nothing — `project-intent` declares no repo-relative truth
    # path, so its owned source is all it ever contributes — and the drift gate
    # then passes forever while watching an empty set.
    missing = "no/such/home"
    saved = dict(discover.DOMAIN_PATHS)
    discover.DOMAIN_PATHS["project-intent"] = missing
    try:
        compile_surface(REPO, REPO / missing / "manager.py",
                        {"domain": "project-intent"}, manager_class("project-intent"))
    except ValueError as error:
        check("a Domain whose home is missing fails loudly",
              "no manager.py" in str(error), str(error))
    else:
        raise AssertionError("a missing Domain home compiled to an empty digest")
    finally:
        discover.DOMAIN_PATHS.clear()
        discover.DOMAIN_PATHS.update(saved)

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
