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

    passed = sum(OK)
    print("\nproject-intent Brain MCP selftest: %d 过 · %d 败" %
          (passed, len(OK) - passed))
    return passed == len(OK)


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
