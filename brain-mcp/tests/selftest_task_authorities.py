#!/usr/bin/env python3
"""P4 cross-domain Task URI resolution gate."""

import copy
import os
import sys


HERE = os.path.dirname(os.path.abspath(__file__))
BRAIN = os.path.dirname(HERE)
sys.path.insert(0, BRAIN)
import _paths  # noqa: F401,E402
from task_authorities import AuthoritySnapshot  # noqa: E402
from task_errors import ValidationError  # noqa: E402


URI = "https://oc.enjoyapier.cloud/extensions/task/v1"


def _metadata():
    return {URI: {
        "projectRef": "project://one-creator",
        "goalRefs": [],
        "assignedAgentRef": "agent://dev",
        "coordinatorRef": None,
        "execution": {"mode": "self", "backendRef": None, "nativeRefs": []},
    }}


def main():
    authority = AuthoritySnapshot()
    assert "project://one-creator" in authority.projects
    assert "agent://dev" in authority.agents
    assert "agent://hermes" in authority.agents
    assert "agent://hermes" in authority.coordinators
    assert "infra://hermes-kanban" in authority.backends

    metadata = authority.validate_task_metadata(_metadata(), URI)
    assert metadata[URI]["execution"]["surfaceRef"] == "hand://claude-code/one-creator"

    backend = _metadata()
    backend[URI]["assignedAgentRef"] = "agent://cto"
    backend[URI]["execution"].update({
        "mode": "orchestrated", "backendRef": "infra://hermes-kanban"})
    authority.validate_task_metadata(backend, URI)
    assert backend[URI]["execution"]["surfaceRef"] == "hermes-webui://kanban"

    for path, value in (
        (("projectRef",), "project://missing"),
        (("goalRefs",), ["goal://missing"]),
        (("assignedAgentRef",), "agent://missing"),
    ):
        bad = copy.deepcopy(_metadata())
        bad[URI][path[0]] = value
        try:
            authority.validate_task_metadata(bad, URI)
            raise AssertionError("unknown reference must fail: %s" % path[0])
        except ValidationError:
            pass

    print("PASS Task cross-domain authorities")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
