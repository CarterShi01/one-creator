#!/usr/bin/env python3
"""Offline boundary test for the Project Intent Brain MCP surface."""
from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BRAIN = os.path.dirname(HERE)
REPO = os.path.dirname(BRAIN)
sys.path.insert(0, BRAIN)
sys.path.insert(0, REPO)

import _paths  # noqa: F401,E402
import citizen_reflect as reflect  # noqa: E402
import project_intent_api as API  # noqa: E402
from domain import StoreError  # noqa: E402

OK = []


def check(label, condition, got=None):
    OK.append(bool(condition))
    print(("✓ " if condition else "✗ ") + label
          + ("" if condition else " — %r" % (got,)))


class ProbeMCP:
    def __init__(self):
        self.tools = {}
        self.resources = {}

    def tool(self):
        def decorate(fn):
            self.tools[fn.__name__] = fn
            return fn
        return decorate

    def resource(self, address):
        def decorate(fn):
            self.resources[address] = fn
            return fn
        return decorate


async def io(fn, *args, **kwargs):
    return fn(*args, **kwargs)


def main():
    specs = reflect.tool_specs(API.ProjectIntentManager)
    by_name = {spec["name"]: spec for spec in specs}
    expected_reflected = {
        "project_intent_get", "project_intent_query", "project_intent_validate",
        "project_intent_ask_context", "project_intent_dream",
        "project_intent_create", "project_intent_patch", "project_intent_accept",
        "project_intent_reject", "project_intent_archive", "project_intent_supersede",
    }
    check("reflection exposes eleven public Manager tools and hides set_links",
          set(by_name) == expected_reflected, sorted(by_name))
    check("transition approval parameters are present on the MCP contract",
          {"approval_ref", "approval_choice", "approval_source"}
          <= set(by_name["project_intent_accept"]["inputSchema"]["properties"]),
          by_name["project_intent_accept"]["inputSchema"])
    check("supersede includes the replacement ref in its reflected input",
          "replacement_ref" in by_name["project_intent_supersede"]["inputSchema"]["properties"],
          by_name["project_intent_supersede"]["inputSchema"])

    all_tools = expected_reflected | {"project_intent_link"}
    probe = ProbeMCP()
    result = API.register(
        probe, io=io, principal="founder", role="cockpit", tools=all_tools,
        cockpit_principals={"founder"})
    check("Brain MCP registers the exact twelve-tool Project Intent surface",
          set(probe.tools) == all_tools and result["tools"] == 12,
          sorted(probe.tools))
    check("both graph and node Resource templates are registered",
          set(probe.resources) == {
              "project-intent://{project}",
              "project-intent://{project}/{node}",
          }, sorted(probe.resources))

    try:
        API.ProjectIntentManager().invoke("project_intent_query", project="one-creator")
    except StoreError as unbound:
        shaped = API._shape(unbound)
    else:
        shaped = None
    check("unbound production storage fails closed with a stable error code",
          shaped == {"ok": False, "error": {
              "code": "project-intent-storage-unavailable",
              "message": "Project Intent storage adapter is not connected yet.",
          }}, shaped)

    # Project slug and board slug are allowed to diverge.  The row-level scope
    # gate must receive the declared board, not assume both identities coincide.
    old_declarations = API.projects_registry.declarations
    old_check = API.SCOPE.check_sync
    seen = []
    try:
        API.projects_registry.declarations = lambda: {
            "one-creator": {"board": "oc-board"}}
        API.SCOPE.check_sync = lambda board, tool: seen.append((board, tool)) or None
        API._guard("project_intent_query", {"project": "one-creator"})
    finally:
        API.projects_registry.declarations = old_declarations
        API.SCOPE.check_sync = old_check
    check("scope guard resolves Project to its declared board",
          seen == [("oc-board", "project_intent_query")], seen)

    templates = API.project_intent_resources.templates()
    check("resource provider and Manager declarations stay aligned",
          {item["uriTemplate"] for item in templates} == set(probe.resources), templates)

    _check_wired_store(check)

    passed = sum(OK)
    print("\nproject-intent Brain MCP selftest: %d 过 · %d 败" %
          (passed, len(OK) - passed))
    return passed == len(OK)


def _check_wired_store(check):
    """The wired path, against a throwaway Object DB.

    The fail-closed assertion above proves an *unbound* store degrades cleanly;
    it passes whether or not production ever binds one, which is exactly how
    this domain sat with a registered surface and nowhere to write for as long
    as it did. These assertions prove the other half.
    """
    import contextlib
    import importlib
    import json
    import os
    import tempfile

    import object_repository
    import object_store
    import wiring
    from project.model import Project
    from project_intent_rows import ProjectIntentRows

    path = os.path.join(tempfile.mkdtemp(), "oc.db")
    connection = object_store.connect(path)
    with contextlib.closing(connection), object_store.txn(connection):
        # the node table carries a foreign key to project(slug), so a project
        # row has to exist before its graph can
        connection.execute(
            "INSERT INTO project(slug, owner_ref, status, exposure, revision,"
            " created_at, updated_at, doc, context_json) VALUES(?,?,?,?,?,?,?,?,?)",
            ("demo", "principal://founder", "active", "private", 1,
             "2026-08-17T00:00:00Z", "2026-08-17T00:00:00Z",
             json.dumps({"title": "Demo"}), "{}"))

    store = Project.__store__
    bound = getattr(store, "_impl", None)
    try:
        store.bind(object_repository.ObjectRows("project", path=path))
        wiring.wire_project_intent_citizen(store=ProjectIntentRows(path=path))
        manager = importlib.import_module("project.intent.manager").ProjectIntentManager()

        def create(kind, title, request_id):
            return manager.invoke("project_intent_create", project_ref="project://demo",
                                  kind=kind, title=title, request_id=request_id,
                                  created_by_ref="principal://founder")

        first = create("intent", "第一条意图", "r1")
        check("wired store persists a created node", first["created"] is True)

        replay = create("intent", "第一条意图", "r1")
        check("same request_id resolves to the same node, not a second one",
              replay["ref"] == first["ref"] and replay["deduped"] is True)

        second = create("intent", "第二条意图", "r2")
        check("ordinal advances within one kind",
              second["entry"]["ordinal"] > first["entry"]["ordinal"])

        # rewiring stands in for a restart: an in-process counter would restart
        # at the first ordinal and collide with everything already stored
        wiring.wire_project_intent_citizen(store=ProjectIntentRows(path=path))
        manager = importlib.import_module("project.intent.manager").ProjectIntentManager()
        third = create("intent", "重启后", "r3")
        check("ordinal continues from stored state across a rewire",
              third["entry"]["ordinal"] > second["entry"]["ordinal"])

        assumption = create("assumption", "一条前提", "r4")
        check("each kind carries its own ordinal sequence",
              assumption["entry"]["ordinal"] == first["entry"]["ordinal"])

        graph = manager.invoke("project_intent_query", project="demo")
        check("query returns every persisted node with no graph errors",
              len(graph["nodes"]) == 4 and graph["errors"] == [], graph["errors"])

        node = manager.invoke("project_intent_get", node_ref=first["ref"])
        check("a node round-trips through the row store", node["title"] == "第一条意图")

        try:
            manager.invoke("project_intent_patch", node_ref=first["ref"],
                           expected_revision=99, title="改")
        except Exception as error:  # noqa: BLE001
            stale = type(error).__name__ == "ConflictError"
        else:
            stale = False
        check("a stale revision is refused rather than silently applied", stale)
    finally:
        # never leave the throwaway database bound to the shared citizen
        if bound is None:
            store._impl = None
        else:
            store.bind(bound)


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
