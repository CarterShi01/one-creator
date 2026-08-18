#!/usr/bin/env python3
"""Brain disclosure reads DomainSurface v2 and never owns Distribution commands."""
from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "brain-mcp"))
import _paths  # noqa: F401,E402
import disclosure_catalog  # noqa: E402


def check(label, condition, detail=None):
    print(("  ✓ " if condition else "  ✗ ") + label)
    if not condition:
        raise AssertionError(f"{label}: {detail!r}")


def main():
    domains = {item["domain"]: item for item in disclosure_catalog.domain_summaries()}
    check("all eleven Domains are disclosed",
          set(domains) == {"team", "project", "goal", "infra", "memory", "desk",
                           "notebook", "workitem", "architecture", "project-intent",
                           "activity"},
          sorted(domains))
    check("commands are outside Brain", disclosure_catalog.command_bundle("project") is None)
    check("implemented resources come from v2",
          {"project://index", "goal://index", "area://index"}
          <= set(disclosure_catalog.implemented_resource_templates()))
    check("public Team/Project/Goal mutations are closed",
          set(disclosure_catalog.mutation_tools(
              domains={"team", "project", "goal"}, command_exposure="l3"))
          == {"team_upsert", "project_upsert", "goal_upsert", "area_upsert",
              "focus_update", "project_components_update",
              "project_context_update", "goal_context_update"})
    check("WorkItem mutation façade includes hidden Brain application operations",
          set(disclosure_catalog.mutation_tools(domains={"workitem"}))
          == {"workitem_create", "workitem_update", "workitem_accept",
              "workitem_cancel", "workitem_abandon", "workitem_ledger"})
    check("management dispatch is Brain runtime policy over a real operator",
          set(disclosure_catalog.profile_ask_management_profiles()) == {"infra-manager"})
    print("Brain disclosure v2 selftest: all green")


if __name__ == "__main__":
    main()
