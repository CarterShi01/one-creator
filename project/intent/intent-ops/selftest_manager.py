#!/usr/bin/env python3
"""Project Intent manager/graph contract selftest with an injected memory store.

This is not a persistence implementation.  It exercises the stable port
contract, lifecycle, typed graph rules, CAS and pure Ask/Dream views while the
production store deliberately remains unbound.
"""
from __future__ import annotations

import copy
import importlib
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
if REPO not in sys.path:
    sys.path.insert(0, REPO)

from domain import ConflictError, InvariantError  # noqa: E402

manager_module = importlib.import_module("project.intent.manager")
model = importlib.import_module("project.intent.model")

OK = []
CLOCK = "2026-08-11T00:00:00Z"


def check(label, condition, got=None):
    OK.append(bool(condition))
    print(("  ✓ " if condition else "  ✗ ") + label
          + ("" if condition else "\n      got: %r" % (got,)))


def expect(label, error_type, call):
    try:
        call()
    except error_type:
        check(label, True)
    except Exception as error:  # noqa: BLE001
        check(label, False, "%s: %s" % (type(error).__name__, error))
    else:
        check(label, False, "no exception")


class MemoryRows:
    """Minimal InjectedStore test double; CAS remains atomic at put_row()."""

    label = "memory://project-intent-selftest"

    def __init__(self):
        self.data = {}

    def rows(self):
        return [copy.deepcopy(row) for row in self.data.values()]

    def get_row(self, key):
        row = self.data.get(key)
        return copy.deepcopy(row) if row is not None else None

    def put_row(self, key, entry, expected=None):
        current = self.data.get(key)
        if expected is not None:
            if current is None or current.get("revision") != expected:
                raise ConflictError("memory store CAS conflict")
        if entry is None:
            self.data.pop(key, None)
            return False
        created = current is None
        self.data[key] = dict(copy.deepcopy(entry), ref=key)
        return created

    def lock(self, key=None):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def create(manager, request_id, **values):
    return manager.invoke(
        "project_intent_create", project_ref="project://one-creator",
        request_id=request_id, created_by_ref="principal://founder", **values)


def main():
    store = MemoryRows()
    allocate, ordinal = manager_module.default_test_allocators()
    model.ProjectIntent.__store__.bind(store)
    manager_module.configure_ports(
        clock=lambda: CLOCK,
        id_allocator=allocate,
        ordinal_allocator=ordinal,
        project_refs=lambda: {"project://one-creator"},
    )
    manager = manager_module.ProjectIntentManager()

    print("── create + kind-specific contract ─────────────────────────")
    root = create(manager, "root", kind="intent", title="Preserve the larger picture")
    root_ref = root["ref"]
    check("intent starts proposed with all-mode and a typed stable ref",
          root["created"] and root_ref.startswith("project-intent://one-creator/I-")
          and root["entry"]["state"] == "proposed"
          and root["entry"]["refinement_mode"] == "all", root)
    replay = create(manager, "root", kind="intent", title="Preserve the larger picture")
    check("request id replay is idempotent", replay.get("deduped") is True
          and len(model.ProjectIntent.rows()) == 1, replay)
    expect("truth is rejected outside assumption", InvariantError,
           lambda: create(manager, "bad-truth", kind="decision", title="Bad",
                          truth="unknown"))
    expect("unknown Project ref is rejected", InvariantError,
           lambda: manager.invoke(
               "project_intent_create", project_ref="project://missing", kind="intent",
               title="Bad project", request_id="missing",
               created_by_ref="principal://founder"))

    constraint = create(manager, "constraint", kind="constraint",
                        title="Do not create a second canonical writer")
    evidence = create(manager, "evidence", kind="evidence",
                      title="Historical reversals were caused by local optimization")
    assumption = create(manager, "assumption", kind="assumption",
                        title="Nightly review improves graph quality")
    child = create(manager, "child", kind="intent", title="Ask checks alignment first")
    constraint_ref, evidence_ref = constraint["ref"], evidence["ref"]
    assumption_ref, child_ref = assumption["ref"], child["ref"]
    check("assumption defaults to unknown truth",
          model.ProjectIntent.get(assumption_ref).truth == "unknown")

    print("── typed edges + graph invariants ───────────────────────────")
    manager.invoke("project_intent_set_links", node_ref=root_ref,
                   constrained_by=[constraint_ref], expected_revision=1)
    manager.invoke("project_intent_set_links", node_ref=root_ref,
                   supported_by=[evidence_ref], expected_revision=2)
    manager.invoke("project_intent_set_links", node_ref=root_ref,
                   refined_by=[child_ref], expected_revision=3)
    expect("wrong-kind refined_by is rejected", InvariantError,
           lambda: manager.invoke("project_intent_set_links", node_ref=child_ref,
                                  refined_by=[constraint_ref], expected_revision=1))
    expect("refinement cycles are rejected before write", InvariantError,
           lambda: manager.invoke("project_intent_set_links", node_ref=child_ref,
                                  refined_by=[root_ref], expected_revision=1))
    check("failed edge writes leave the graph valid",
          manager.invoke("project_intent_validate", project="one-creator")["ok"])

    print("── lifecycle + CAS + supersedes ─────────────────────────────")
    manager.invoke("project_intent_accept", node_ref=root_ref, expected_revision=4)
    expect("accepted semantics cannot be patched in place", InvariantError,
           lambda: manager.invoke("project_intent_patch", node_ref=root_ref,
                                  title="Silent rewrite", expected_revision=5))
    expect("stale CAS never overwrites", ConflictError,
           lambda: manager.invoke("project_intent_patch", node_ref=root_ref,
                                  ordinal=42, expected_revision=4))

    replacement = create(manager, "replacement", kind="intent",
                         title="Ask and Dream continuously test alignment")
    replacement_ref = replacement["ref"]
    manager.invoke("project_intent_set_links", node_ref=replacement_ref,
                   supersedes=[root_ref], expected_revision=1)
    manager.invoke("project_intent_accept", node_ref=replacement_ref, expected_revision=2)
    manager.invoke("project_intent_supersede", node_ref=root_ref,
                   replacement_ref=replacement_ref, expected_revision=5)
    check("accepted meaning evolves through accepted replacement + supersedes",
          model.ProjectIntent.get(root_ref).state == "superseded"
          and model.ProjectIntent.get(replacement_ref).state == "accepted")
    operation_names = {name for name, _fn in manager_module.ProjectIntentManager.methods()}
    check("no hard-delete operation exists",
          not {name for name in operation_names if "delete" in name or "remove" in name},
          sorted(operation_names))

    print("── deterministic read/Ask/Dream views ───────────────────────")
    graph = manager.invoke("project_intent_query", project="one-creator",
                           start_refs=[replacement_ref], depth=1)
    ask = manager.invoke("project_intent_ask_context", project="one-creator")
    dream = manager.invoke("project_intent_dream", project="one-creator")
    check("bounded graph query returns replacement and its old node",
          {replacement_ref, root_ref} <= {row["ref"] for row in graph["nodes"]}, graph)
    check("Ask gets accepted normative nodes and unresolved assumptions",
          replacement_ref in {row["ref"] for row in ask["normative_nodes"]}
          and assumption_ref in {
              row["ref"] for row in ask["unresolved_or_refuted_assumptions"]}
          and ask["absence_is_approval"] is False, ask)
    check("Dream is propose-only and anchored to the same graph fingerprint",
          dream["mode"] == "propose-only" and dream["proposals"] == []
          and dream["input_fingerprint"] == ask["fingerprint"]
          and dream["proposal_schema"]["canonical_write"] is False, dream)

    passed = sum(OK)
    print("\nproject-intent manager selftest: %d 过 · %d 败" %
          (passed, len(OK) - passed))
    return passed == len(OK)


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
