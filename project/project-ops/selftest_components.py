#!/usr/bin/env python3
"""Red/green gate over Project components.

    python3 project/project-ops/selftest_components.py

Three things are being held:

    the closed set     a component is one of four declared names; a typo is an
                       error, never a quietly disabled capability
    the default        every capability on, so a project that has said nothing
                       about components compiles exactly as it did before there
                       were any
    the two gates      a component the project does not carry is absent from a
                       compiled inventory *before* the context configuration is
                       consulted; carrying one only makes it eligible

The last one is the reason this file exists. Components and context are two
separate fields answering two separate questions, and the failure mode when they
are confused is silent: a source that is still there because the other switch
happened to be on.

stdlib only — the inventory is compiled from a constructed row, so no store,
no database and no repo declaration is touched.
"""
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if REPO not in sys.path:
    sys.path.insert(0, REPO)

from project.components import (COMPONENTS, ComponentsConfig,  # noqa: E402
                                ComponentsContractError, default_components)
from project.context import ProjectContext  # noqa: E402
from project.model import Project  # noqa: E402

OK = []


def chk(label, cond, got=None):
    print(("  ✓ " if cond else "  ✗ ") + label + ("" if cond else "\n      got: %r" % (got,)))
    OK.append(bool(cond))


def raises(label, fn, fragment):
    try:
        fn()
    except ComponentsContractError as error:
        chk(label, fragment in str(error), str(error))
    except Exception as error:                       # noqa: BLE001 — any other type is the failure
        chk(label, False, "%s: %s" % (type(error).__name__, error))
    else:
        chk(label, False, "no error raised")


def row(*, components=None, context=None, goals=("first-3-users",)):
    return {"slug": "probe", "title": "Probe", "category": "lab", "area": "amplifier",
            "description": "a constructed project", "goals": list(goals),
            "context": context or Project.__fields__["context"].get_default(),
            "components": components or default_components(),
            "owner_ref": "principal://founder", "revision": 1,
            "created_at": "1970-01-01T00:00:00Z", "updated_at": "1970-01-01T00:00:00Z"}


def source_ids(**kw):
    return [source.id for source in ProjectContext().inventory(Project._from_row(row(**kw)), None).sources]


def without(name):
    config = default_components()
    config[name] = {"enabled": False}
    return config


def main():
    print("── the closed set ──")
    chk("four components are declared", set(COMPONENTS) ==
        {"workitem", "intent", "memory", "document"}, COMPONENTS)
    raises("an unknown component key is rejected",
           lambda: ComponentsConfig.from_mapping({**default_components(),
                                                  "desk": {"enabled": True}}),
           "unknown keys")
    raises("a missing component key is rejected",
           lambda: ComponentsConfig.from_mapping({"version": 1}), "missing keys")
    raises("an unknown version is rejected",
           lambda: ComponentsConfig.from_mapping({**default_components(), "version": 99}),
           "unsupported components config version")
    raises("a bare boolean is rejected — a component must stay an object",
           lambda: ComponentsConfig.from_mapping({**default_components(), "memory": True}),
           "must be an object")
    raises("asking about an undeclared name is an error, not a `False`",
           lambda: ComponentsConfig.from_mapping(default_components()).has("desk"),
           "unknown component")

    print("── the default ──")
    resolved = ComponentsConfig.from_mapping(default_components())
    chk("every capability is on by default", resolved.enabled == frozenset(COMPONENTS),
        sorted(resolved.enabled))
    chk("the model's default is the module's default",
        Project.__fields__["components"].get_default() == default_components())
    chk("a full project compiles all six sources",
        source_ids() == ["project", "intent", "documents", "memory",
                         "goal-first-3-users", "workitems"], source_ids())

    print("── one component off removes exactly its source ──")
    for name, dropped in (("intent", "intent"), ("document", "documents"),
                          ("memory", "memory"), ("workitem", "workitems")):
        got = source_ids(components=without(name))
        chk("%s off drops %r and nothing else" % (name, dropped),
            got == [item for item in source_ids() if item != dropped], got)

    print("── the two gates, in order ──")
    # Memory is the one capability the context configuration also has an opinion
    # about, so it is where confusing the two would show up first.
    narrowed = Project.__fields__["context"].get_default()
    narrowed["environment"]["memory_scopes"] = []
    chk("context alone can withhold a carried component",
        "memory" not in source_ids(context=narrowed))
    chk("components alone can withhold it while context still asks for it",
        "memory" not in source_ids(components=without("memory")))
    chk("a project without the component is unaffected by the context switch",
        source_ids(components=without("memory"), context=narrowed)
        == source_ids(components=without("memory")))

    print("── the model gate ──")
    # Field shape and invariant are checked separately because they fail for
    # different reasons: the field rejects a value the schema cannot describe,
    # the invariant rejects one the schema allows but the contract does not.
    spec = Project.__fields__["components"]
    chk("the field rejects a non-boolean `enabled`",
        bool(spec.violations({**default_components(), "memory": {"enabled": "yes"}})),
        spec.violations({**default_components(), "memory": {"enabled": "yes"}}))
    chk("the field accepts the default", not spec.violations(default_components()),
        spec.violations(default_components()))
    probe = Project._from_row(row(components={**default_components(),
                                              "version": 1, "memory": {"enabled": True}}))
    probe.components = {"version": 1, "memory": {"enabled": True}}
    try:
        probe.components_are_valid()
    except AssertionError as error:
        chk("the invariant rejects an incomplete declaration",
            "missing keys" in str(error), str(error))
    else:
        chk("the invariant rejects an incomplete declaration", False, "no error")

    print()
    print("project components selftest: %d 过 · %d 败" % (sum(OK), len(OK) - sum(OK)))
    return 0 if all(OK) else 1


if __name__ == "__main__":
    raise SystemExit(main())
