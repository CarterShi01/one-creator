#!/usr/bin/env python3
"""Vendor-free P3 Task policy matrix."""

import copy
import os
import sys


HERE = os.path.dirname(os.path.abspath(__file__))
BRAIN = os.path.dirname(HERE)
sys.path.insert(0, BRAIN)
import _paths  # noqa: F401,E402
import task_policy as policy  # noqa: E402
from task_errors import NotAllowed, TaskNotFound  # noqa: E402


URI = "https://oc.enjoyapier.cloud/extensions/task/v1"


def _metadata(mode="self", assigned="agent://dev-codex"):
    return {
        URI: {
            "createdByRef": "principal://founder",
            "projectRef": "project://one-creator",
            "assignedAgentRef": assigned,
            "coordinatorRef": None,
            "dependencyTaskRefs": [],
            "execution": {
                "mode": mode,
                "backendRef": None,
                "nativeRefs": [],
                "surfaceRef": "hand://codex/one-creator",
            },
        }
    }


def _authorize(metadata, capabilities):
    return policy.authorize_create(
        capabilities=capabilities,
        principal="founder",
        effective_agent_ref="agent://dev-codex",
        metadata=metadata,
        extension_uri=URI,
        writable_project_refs={"project://one-creator"},
        delegate_agent_refs={"agent://peer", "agent://hermes"},
        coordinator_agent_refs={"agent://hermes"},
        allowed_backend_refs={"infra://hermes-kanban"},
        allowed_surface_refs={"hand://codex/one-creator", "hermes-webui://kanban"},
    )


def _denied(metadata, capabilities):
    try:
        _authorize(metadata, capabilities)
        return False
    except NotAllowed:
        return True


def main():
    assert _authorize(_metadata(), {policy.CREATE_SELF}) == "create-self"

    reassigned = _metadata(assigned="agent://peer")
    assert _denied(reassigned, {policy.CREATE_SELF})

    dependency = _metadata()
    dependency[URI]["dependencyTaskRefs"] = ["task://other"]
    assert _denied(dependency, {policy.CREATE_SELF})

    delegated = _metadata("delegated", "agent://peer")
    assert _authorize(delegated, {policy.DELEGATE}) == "delegate"
    outside = _metadata("delegated", "agent://unknown")
    assert _denied(outside, {policy.DELEGATE})

    orchestrated = _metadata("orchestrated", "agent://hermes")
    orchestrated[URI]["coordinatorRef"] = "agent://hermes"
    orchestrated[URI]["execution"]["backendRef"] = "infra://hermes-kanban"
    assert _authorize(orchestrated, {policy.ORCHESTRATE}) == "orchestrate"

    cockpit_only = copy.deepcopy(orchestrated)
    cockpit_only[URI]["execution"]["backendRef"] = "infra://cockpit-only"
    assert _denied(cockpit_only, {policy.ORCHESTRATE})

    other_project = _metadata()
    other_project[URI]["projectRef"] = "project://private-other"
    assert _denied(other_project, {policy.CREATE_SELF})
    try:
        policy.authorize_read(other_project, URI, {"project://one-creator"})
        raise AssertionError("out-of-scope read must look not-found")
    except TaskNotFound:
        pass
    forged = _metadata()
    forged[URI]["createdByRef"] = "principal://someone-else"
    assert _denied(forged, {policy.CREATE_SELF})
    agent_created = _metadata()
    agent_created[URI]["createdByRef"] = "agent://dev-codex"
    assert _authorize(agent_created, {policy.CREATE_SELF}) == "create-self"
    try:
        policy.authorize_executor(_metadata(), URI, "agent://peer")
        raise AssertionError("wrong executor must look not-found")
    except TaskNotFound:
        pass

    print("PASS Task create/read/executor policy matrix")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
