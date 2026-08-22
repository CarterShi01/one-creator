"""Pure Project Intent graph invariant checks."""

from __future__ import annotations

from oc_app.domains.project_intent.models.entities import IntentNode, make_ref
from oc_app.domains.project_intent.models.graph import graph_errors, graph_view, query_graph


def node(kind: str, suffix: str, **changes: object) -> IntentNode:
    node_id = {"intent": "I", "constraint": "C", "assumption": "A", "decision": "D", "evidence": "E"}[kind] + "-" + suffix
    value = {"ref": make_ref("one-creator", node_id), "node_id": node_id, "project_ref": "project://one-creator",
             "kind": kind, "title": kind, "created_by_ref": "principal://founder", "created_at": "t", "updated_at": "t", "revision": 1}
    if kind == "intent": value["refinement_mode"] = "all"
    if kind == "assumption": value["truth"] = "unknown"
    value.update(changes)
    return IntentNode.model_validate(value)


def main() -> int:
    intent, constraint = node("intent", "ABCDEF123456"), node("constraint", "ABCDEF123457")
    assert not graph_errors("one-creator", [intent, constraint])
    bad = node("intent", "ABCDEF123458", refined_by=[constraint.ref])
    assert "refined_by target must be ['intent']" in graph_errors("one-creator", [bad, constraint])[0]
    a = node("intent", "ABCDEF123459")
    b = node("intent", "ABCDEF123460", refined_by=[a.ref])
    a = a.model_copy(update={"refined_by": [b.ref]})
    assert any("refined_by cycle" in error for error in graph_errors("one-creator", [a, b]))
    accepted = a.model_copy(update={"state": "accepted", "refined_by": []})
    view = graph_view("one-creator", [accepted])
    assert view["root_intents"] == [accepted.ref] and view["edges"] == []
    child = node("intent", "ABCDEF123461", refined_by=[accepted.ref])
    bounded = query_graph("one-creator", [accepted, child], start_refs=[accepted.ref], depth=1)
    assert {item["ref"] for item in bounded["nodes"]} == {accepted.ref, child.ref}
    try:
        query_graph("one-creator", [accepted], depth=9)
    except ValueError:
        pass
    else:
        raise AssertionError("unbounded Project Intent query depth was accepted")
    print("oc_app Project Intent graph: target-kind and cycle invariants pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
