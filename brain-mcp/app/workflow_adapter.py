"""Brain-owned adapter for unattended Workflow production.

Hermes cron is a trigger, not a Storage writer.  This adapter deliberately runs
inside Brain's already-wired composition root, loads only repository-declared
Workflow templates, and delegates graph creation to the existing Workflow and
WorkItem services.  It owns no queue or execution state.
"""
from __future__ import annotations

import importlib.util
import json
import os
import re


WORKFLOW_NAME = re.compile(r"^[a-z0-9](?:[a-z0-9._-]{0,126}[a-z0-9])?$")
RUN_ID_MAX = 240
_MODULE = None


class WorkflowProducerError(ValueError):
    """A safe, caller-facing producer contract violation."""


def _root():
    return os.environ.get("OC_ROOT") or "/one-creator"


def _engine():
    global _MODULE
    if _MODULE is not None:
        return _MODULE
    path = os.path.join(_root(), "workflows", "scripts", "workflow.py")
    if not os.path.isfile(path):
        raise WorkflowProducerError("workflow-engine-unavailable")
    spec = importlib.util.spec_from_file_location("oc_workflow_engine", path)
    if spec is None or spec.loader is None:
        raise WorkflowProducerError("workflow-engine-unavailable")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    _MODULE = module
    return module


def _template(engine, name):
    name = str(name or "").strip()
    if not WORKFLOW_NAME.fullmatch(name):
        raise WorkflowProducerError("invalid-workflow-name")
    matches = []
    for path in engine.list_workflows():
        wf = engine._load_yaml(path)
        if str(wf.get("name") or "") == name:
            matches.append((path, wf))
    if not matches:
        raise WorkflowProducerError("unknown-workflow")
    if len(matches) != 1:
        raise WorkflowProducerError("ambiguous-workflow")
    return matches[0]


def instantiate(name, run_id, inputs, principal):
    """Create an allowlisted mode-a Workflow graph under ``principal``."""
    run_id = str(run_id or "").strip()
    if not run_id or len(run_id) > RUN_ID_MAX:
        raise WorkflowProducerError("stable-run-id-required")
    if inputs is None:
        inputs = {}
    if not isinstance(inputs, dict):
        raise WorkflowProducerError("inputs-must-be-object")
    try:
        encoded_inputs = json.dumps(inputs, ensure_ascii=False, sort_keys=True)
    except (TypeError, ValueError):
        raise WorkflowProducerError("inputs-must-be-json") from None
    if len(inputs) > 64 or len(encoded_inputs.encode("utf-8")) > 65536:
        raise WorkflowProducerError("inputs-too-large")
    principal = str(principal or "").strip()
    if not principal:
        raise WorkflowProducerError("principal-required")

    engine = _engine()
    path, wf = _template(engine, name)
    errors, _warnings = engine.validate_workflow(
        wf, *engine.load_roster(), project_refs=engine.load_project_refs(), path=path)
    if errors:
        raise WorkflowProducerError("workflow-validation-failed: " + "; ".join(errors[:5]))
    automation = wf.get("automation") if isinstance(wf.get("automation"), dict) else {}
    if automation.get("mode") != "mode-a":
        raise WorkflowProducerError("unattended-workflow-requires-mode-a")

    from workitem_service import WorkItemService
    import runner_node

    actor = "principal://" + principal.replace("principal://", "", 1)

    def wake(manifest):
        project = str(manifest.get("project_ref") or "").replace("project://", "", 1)
        return runner_node.kick(principal, project)

    result = engine.instantiate(
        wf, overrides=dict(inputs), run_id=run_id,
        workitems=WorkItemService(), wake=wake, created_by_ref=actor)
    manifest = result["workitem"]
    return {
        "ok": True,
        "workflow": name,
        "run_id": run_id,
        "workitem_id": manifest["id"],
        "workitem_ref": "workitem://%s/%s" % (
            str(manifest["project_ref"]).replace("project://", "", 1), manifest["id"]),
        "root": result["root"],
        "tasks": len(result["tasks"]),
        "deduped": bool(result["deduped"]),
        "template_drift": bool(result.get("template_drift")),
        "request_id": result["request_id"],
        "kick": result.get("kick"),
    }


__all__ = ["WorkflowProducerError", "instantiate"]
