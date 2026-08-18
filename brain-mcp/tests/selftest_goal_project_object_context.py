#!/usr/bin/env python3
"""Exercise Goal/Project authority, Context Resources, visibility, and host CAS."""

import json
import os
import re
import subprocess
import sys
import tempfile

BRAIN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(BRAIN)
for path in (os.path.join(BRAIN, "app"), os.path.join(BRAIN, "kernel"),
             os.path.join(BRAIN, "kernel", "boundary"),
             os.path.join(BRAIN, "domains", "project"), REPO):
    if path not in sys.path:
        sys.path.insert(0, path)

import citizen_reflect  # noqa: E402
import action_session  # noqa: E402
import context_compiler  # noqa: E402
import object_scope  # noqa: E402
import wiring  # noqa: E402
from domain import ConflictError  # noqa: E402
from goal.context import GoalContext  # noqa: E402
from goal.manager import GoalManager, configure_ports as configure_goal  # noqa: E402
from goal.model import Focus, Goal  # noqa: E402
from project.context import ProjectContext  # noqa: E402
from project.manager import ProjectManager, configure_ports as configure_project  # noqa: E402
from project.model import Project  # noqa: E402
from object_repository import ObjectRows  # noqa: E402
from project.workitem.model import WorkItem, workitem_context_config  # noqa: E402


CHECKS = []


def check(label, condition, got=None):
    print(("  ✓ " if condition else "  ✗ ") + label +
          ("" if condition else " | got: %r" % (got,)))
    CHECKS.append(bool(condition))


def envelope_is_transport_safe(envelope):
    config_shape = {"version", "environment", "sources", "sinks", "channels"}
    forbidden_keys = {"authorization", "cookie", "token", "desk_handle",
                      "notebook_handle", "runtime_handle"}

    def safe(value):
        if isinstance(value, dict):
            keys = {str(key).lower() for key in value}
            return (keys != config_shape and not keys.intersection(forbidden_keys)
                    and all(safe(item) for item in value.values()))
        if isinstance(value, list):
            return all(safe(item) for item in value)
        if isinstance(value, str):
            return not value.startswith("/") and re.match(r"^[A-Za-z]:[\\/]", value) is None
        return True

    return safe(envelope)


def check_action_sessions():
    action_project = action_session.compile_target("project://one-creator")
    action_goal = action_session.compile_target("goal://first-3-users")
    check("Cockpit Action compiles Project and Goal with the shared boundary",
        action_project["context"]["subject_ref"] == "project://one-creator"
        and action_goal["context"]["subject_ref"] == "goal://first-3-users")
    check("Cockpit Action projection excludes raw ContextConfig",
        "context" not in action_project["subject"]
        and set(action_project["subject"]) == {"ref", "kind"})
    check("Cockpit Action envelope excludes credentials, handles, and absolute paths",
        envelope_is_transport_safe(action_project)
        and envelope_is_transport_safe(action_goal))


def main():
    with tempfile.TemporaryDirectory() as temporary:
        path = os.path.join(temporary, "oc.db")
        os.environ["OC_OBJECT_DB_PATH"] = path
        subprocess.run([sys.executable, os.path.join(REPO, "tools", "import_goal_project_objects.py"),
                        "import", "--db", path], check=True, capture_output=True, text=True)
        wiring.wire_object_citizens(path)

        configure_goal(area_record=lambda row: dict(row), goal_record=lambda row: dict(row),
                       context_pack=lambda protocol, subject, visibility:
                       context_compiler.compile_host(protocol, subject, principal="founder",
                                                     visibility=visibility, budget=2),
                       session_envelope=lambda protocol, subject, visibility, projection:
                       context_compiler.compile_session(
                           protocol, subject, principal="founder", visibility=visibility,
                           budget=2, subject_projection=projection))
        configure_project(project_record=lambda row, visibility: dict(row),
                          visible_projects=lambda: object_scope.visible_projects("founder", path=path),
                          context_pack=lambda protocol, subject, visibility:
                          context_compiler.compile_host(protocol, subject, principal="founder",
                                                        visibility=visibility, budget=2),
                          session_envelope=lambda protocol, subject, visibility, projection:
                          context_compiler.compile_session(
                              protocol, subject, principal="founder", visibility=visibility,
                              budget=2, subject_projection=projection))

        goal = Goal.get("first-3-users")
        goal_pack = GoalContext().compile(goal, __import__("context_environment").resolve(
            principal="founder", budget=2)).to_dict()
        project = Project.get("one-creator")
        project_pack = ProjectContext().compile(project, __import__("context_environment").resolve(
            principal="founder", budget=2)).to_dict()
        check("Goal ContextPack keeps host URI", goal_pack["subject_ref"] == "goal://first-3-users")
        check("Project ContextPack keeps host URI", project_pack["subject_ref"] == "project://one-creator")
        check("Budget produces explicit omissions", goal_pack["truncated"] and project_pack["truncated"])
        check("Packs are plain JSON", bool(json.loads(json.dumps(project_pack))))

        goal_resource = citizen_reflect.read_uri(
            GoalManager, "goal://first-3-users/context", visibility="founder")
        project_resource = citizen_reflect.read_uri(
            ProjectManager, "project://one-creator/context", visibility="founder")
        check("Goal /context Resource is JSON", json.loads(goal_resource["contents"][0]["text"])["schema_version"] == 1)
        check("Project /context Resource is JSON", json.loads(project_resource["contents"][0]["text"])["schema_version"] == 1)

        goal_session = json.loads(citizen_reflect.read_uri(
            GoalManager, "goal://first-3-users/session", visibility="founder")
            ["contents"][0]["text"])
        project_session = json.loads(citizen_reflect.read_uri(
            ProjectManager, "project://one-creator/session", visibility="founder")
            ["contents"][0]["text"])
        check("Goal command boundary receives SessionEnvelope",
            goal_session["context"]["subject_ref"] == "goal://first-3-users"
            and goal_session["subject"]["slug"] == "first-3-users"
            and goal_session["runtime_policy"] == {}, goal_session)
        check("Project command boundary receives SessionEnvelope",
            project_session["context"]["subject_ref"] == "project://one-creator"
            and project_session["subject"]["slug"] == "one-creator"
            and project_session["runtime_policy"] == {}, project_session)
        check("Command sessions retain explicit budget omissions",
            goal_session["context"]["truncated"]
            and project_session["context"]["truncated"])

        workitem_ref = "workitem://one-creator/wi_action_context"
        unit_ref = "work://one-creator/wi_action_context-test"
        ObjectRows("workitem", path=path).put_row(workitem_ref, {
            "id": "wi_action_context", "project_ref": "project://one-creator",
            "title": "Action Context", "objective": "Compile a scoped Action session.",
            "goal_refs": [], "success_criteria": ["SessionEnvelope is bounded"],
            "constraints": [], "ask": None, "ledger": [],
            "labels": {"kind": "feature", "intent": "build", "source": "founder",
                       "impact": "medium", "urgency": "normal", "risk": "low",
                       "horizon": "this-week", "tags": ["context"]},
            "context": workitem_context_config(unit_ref),
            "execution_policy": {"coordinator_role_ref": None, "required_role_refs": [],
                                 "allowed_role_refs": [], "preferred_hand_refs": [],
                                 "allowed_hand_refs": [], "workflow_ref": None},
            "runtime": {"board_ref": "kanban://one-creator/wi_action_context-test",
                        "root_card_ref": None, "binding_state": "pending", "last_error": None},
            "artifact_index_ref": None, "status": "active",
            "created_by_ref": "principal://founder", "planner_ref": None,
            "autonomy": None, "revision": 1,
            "created_at": "2026-08-14T00:00:00Z", "updated_at": "2026-08-14T00:00:00Z",
        })
        WorkItem.__store__.bind(ObjectRows("workitem", path=path))
        action_workitem = action_session.compile_target(workitem_ref)
        required_sources = [source for source in action_workitem["context"]["inventory"]["sources"] if source.get("required")]
        check("Cockpit Action compiles authorized WorkItem through the shared boundary", action_workitem["context"]["subject_ref"] == workitem_ref and {source["id"] for source in required_sources} == {"workitem", "work-unit"}, action_workitem)
        check("WorkItem Action envelope remains transport-safe", envelope_is_transport_safe(action_workitem), action_workitem)

        command_root = os.path.join(REPO, "distribution", "entrypoints", "specs")
        commands = {name: open(os.path.join(command_root, name + ".md"), encoding="utf-8").read()
                for name in ("work", "project", "ocgoal")}
        check("Three command fixtures consume SessionEnvelope",
            all("SessionEnvelope" in text for text in commands.values()))
        check("Commands do not duplicate Context compiler constructors",
            not any(token in text for text in commands.values()
                  for token in ("ContextGuide(", "ContextInventory(",
                            "ContextInstructions(", "compile_context(")))
        check_action_sessions()
        changed = dict(goal.context)
        changed["environment"] = dict(changed["environment"], explicit_refs=["repo://one-creator/docs"])
        result = GoalManager().invoke("goal_context_update", "first-3-users", changed, goal.revision)
        check("Goal ContextConfig CAS advances host revision", result["revision"] == goal.revision + 1)
        try:
            GoalManager().invoke("goal_context_update", "first-3-users", changed, goal.revision)
        except ConflictError:
            check("Stale Goal ContextConfig CAS is rejected", True)
        else:
            check("Stale Goal ContextConfig CAS is rejected", False)

        before_focus = Focus.read()
        GoalManager().invoke("focus_update", main_thread=before_focus["main_thread"] + "!")
        check("Focus singleton patches through Object DB",
              Focus.read()["main_thread"] == before_focus["main_thread"] + "!")

        private = next(row for row in Project.rows() if row.get("exposure") == "private")
        configure_project(visible_projects=lambda: object_scope.visible_projects("unrelated", path=path))
        old_principal = os.environ.get("OC_MCP_PRINCIPAL")
        os.environ["OC_MCP_PRINCIPAL"] = "unrelated"
        try:
            citizen_reflect.read_uri(ProjectManager,
                                     "project://%s/context" % private["slug"],
                                     visibility="partner")
        except citizen_reflect.ResourceNotFound:
            check("Denied Project context matches absence", True)
        else:
            check("Denied Project context matches absence", False)
        try:
            action_session.compile_target("project://%s" % private["slug"])
        except KeyError:
            check("Denied Action target matches absence", True)
        else:
            check("Denied Action target matches absence", False)
        try:
            action_session.compile_target("goal://first-3-users")
        except KeyError:
            check("Non-owner Goal Action target matches absence", True)
        else:
            check("Non-owner Goal Action target matches absence", False)
        if old_principal is None:
            os.environ.pop("OC_MCP_PRINCIPAL", None)
        else:
            os.environ["OC_MCP_PRINCIPAL"] = old_principal

        os.environ.pop("OC_OBJECT_DB_PATH", None)

    print("\ngoal/project object context selftest: %d passed · %d failed" %
          (sum(CHECKS), len(CHECKS) - sum(CHECKS)))
    return all(CHECKS)


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
