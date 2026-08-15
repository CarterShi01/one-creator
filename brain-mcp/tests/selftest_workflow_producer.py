#!/usr/bin/env python3
"""Workflow producer boundary: fixed template, mode-a, owner and wake delegation."""
from __future__ import annotations

import os
import sys
import types
import importlib.util

HERE = os.path.dirname(os.path.abspath(__file__))
BRAIN = os.path.dirname(HERE)
sys.path.insert(0, BRAIN)
import _paths  # noqa: F401,E402
import workflow_adapter as WA  # noqa: E402


checks = []


def check(label, condition, got=None):
    print(("  ✓ " if condition else "  ✗ ") + label +
          ("" if condition else " | got=%r" % (got,)))
    checks.append(bool(condition))


class Engine:
    def __init__(self, mode="mode-a"):
        self.mode = mode
        self.seen = None

    def list_workflows(self):
        return ["/fixed/sample.yaml"]

    def _load_yaml(self, path):
        return {"name": "sample", "automation": {"mode": self.mode}}

    def load_roster(self):
        return {"cto"}, set()

    def load_project_refs(self):
        return {"project://sample"}

    def validate_workflow(self, wf, roles, skills, **kwargs):
        return [], []

    def instantiate(self, wf, **kwargs):
        self.seen = kwargs
        kick = kwargs["wake"]({"project_ref": "project://sample"})
        return {
            "workitem": {"id": "wi-1", "project_ref": "project://sample"},
            "root": "root-1", "tasks": {"a": "card-1"}, "deduped": False,
            "request_id": "req-1", "kick": kick,
        }


class FakeService:
    pass


fake_service = types.ModuleType("workitem_service")
fake_service.WorkItemService = FakeService
fake_node = types.ModuleType("runner_node")
fake_node.kick = lambda owner, project: {"ok": True, "owner": owner, "project": project}
old_service = sys.modules.get("workitem_service")
old_node = sys.modules.get("runner_node")
sys.modules["workitem_service"] = fake_service
sys.modules["runner_node"] = fake_node
try:
    engine_path = os.path.join(os.path.dirname(BRAIN), "tools", "script", "workflow.py")
    spec = importlib.util.spec_from_file_location("oc_real_workflow_engine", engine_path)
    assert spec is not None and spec.loader is not None
    real_engine = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(real_engine)
    real_roles, _real_skills = real_engine.load_roster()
    check("runtime role closure joins Team business roles and Domain system operators",
          {"dev", "team-builder"} <= real_roles, sorted(real_roles))

    engine = Engine()
    WA._MODULE = engine
    out = WA.instantiate("sample", "sample:2026-W33", {"topic": "x"}, "founder")
    check("returns bounded producer receipt", out["ok"] and out["workitem_id"] == "wi-1", out)
    check("request owner is the authenticated principal",
          engine.seen["created_by_ref"] == "principal://founder", engine.seen)
    check("runner kick stays a hint after durable creation",
          out["kick"] == {"ok": True, "owner": "founder", "project": "sample"}, out["kick"])

    for label, args, expected in (
        ("path-like workflow name is rejected", ("../sample", "x", {}, "founder"),
         "invalid-workflow-name"),
        ("stable run id is mandatory", ("sample", "", {}, "founder"),
         "stable-run-id-required"),
        ("unknown template is rejected", ("missing", "x", {}, "founder"),
         "unknown-workflow"),
        ("non-JSON inputs are rejected", ("sample", "x", {"bad": {1, 2}}, "founder"),
         "inputs-must-be-json"),
    ):
        try:
            WA.instantiate(*args)
        except WA.WorkflowProducerError as error:
            check(label, expected in str(error), str(error))
        else:
            check(label, False, "not rejected")

    WA._MODULE = Engine(mode="mode-b")
    try:
        WA.instantiate("sample", "x", {}, "founder")
    except WA.WorkflowProducerError as error:
        check("unattended producer accepts mode-a only",
              "requires-mode-a" in str(error), str(error))
    else:
        check("unattended producer accepts mode-a only", False, "not rejected")
finally:
    WA._MODULE = None
    if old_service is None:
        sys.modules.pop("workitem_service", None)
    else:
        sys.modules["workitem_service"] = old_service
    if old_node is None:
        sys.modules.pop("runner_node", None)
    else:
        sys.modules["runner_node"] = old_node

print("\n== selftest_workflow_producer %s ==" % ("PASS" if all(checks) else "FAIL"))
sys.exit(0 if all(checks) else 1)
