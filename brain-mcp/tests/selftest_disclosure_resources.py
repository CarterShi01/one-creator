#!/usr/bin/env python3
"""Offline tests for disclosure-plane read resources."""
from __future__ import annotations

import asyncio
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import _paths  # noqa: F401,E402

import board_resources  # noqa: E402
import board_resources_api  # noqa: E402
import context_resources  # noqa: E402
import context_resources_api  # noqa: E402
import disclosure_catalog  # noqa: E402
import goal_resources  # noqa: E402
import goal_resources_api  # noqa: E402
import notebook_resources  # noqa: E402
import notebook_resources_api  # noqa: E402
import project_resources  # noqa: E402
import project_resources_api  # noqa: E402
import project_intent_resources  # noqa: E402
import team_resources  # noqa: E402
import team_resources_api  # noqa: E402
import workitem_resources  # noqa: E402
import workitem_resources_api  # noqa: E402


class FakeMCP:
    def __init__(self):
        self.resources = {}

    def resource(self, uri):
        def decorate(function):
            self.resources[uri] = function
            return function
        return decorate


class NoResourceMCP:
    pass


async def direct_io(function, *args, **kwargs):
    return function(*args, **kwargs)


results = []

EXTRA_RESOURCE_MODULES = (team_resources, project_resources, goal_resources,
                          workitem_resources, board_resources, notebook_resources,
                          project_intent_resources)


def check(name, cond, detail=""):
    results.append(bool(cond))
    print(("✅" if cond else "❌") + f" {name}" + (f"  — {detail}" if detail else ""))


def _json_text(payload):
    return json.loads(payload["contents"][0]["text"])


def _patch(obj, name, value, undo):
    old = getattr(obj, name)
    setattr(obj, name, value)
    undo.append(lambda: setattr(obj, name, old))


def test_team_resources():
    undo = []
    try:
        roles = [{"name": "dev", "description": "build"}, {"name": "pm", "description": "scope"}]
        _patch(team_resources.TEAM, "project_roster", lambda project: roles, undo)
        _patch(team_resources.TEAM, "scoped_roster", lambda project, scope: roles[:1], undo)
        _patch(team_resources.TEAM, "roster_query",
               lambda role=None, capability=None, division=None, tier=None:
               ({"name": role, "description": "build"} if role else {"count": 2, "roles": roles}),
               undo)
        _patch(team_resources.TEAM, "project_resource_candidates",
               lambda project, hand: {"project": project, "hand": hand, "counts": {"skill": 1}},
               undo)

        roster = _json_text(team_resources.read("team://roster", visibility="founder"))
        check("team://roster equals team_roster() no-arg shape", roster["count"] == 2, roster)
        role = _json_text(team_resources.read("team://roster/dev", visibility="founder"))
        check("team://roster/{role} returns exact role record", role["name"] == "dev", role)
        surface = _json_text(team_resources.read("team://surface/proj/scope", visibility="founder"))
        check("team://surface/{project}/{scope} returns routing surface",
              surface["roster"] == [{"name": "dev", "description": "build", "has_description": True}],
              surface)
        candidates = _json_text(team_resources.read("team://resources/proj/cc", visibility="founder"))
        check("team://resources/{project}/{hand} returns candidate projection",
              candidates["project"] == "proj" and candidates["hand"] == "cc", candidates)
        listing = team_resources.list_(visibility="founder")
        check("team list exposes roster and exact role resources",
              {"team://roster", "team://roster/dev", "team://roster/pm"}
              <= {r["uri"] for r in listing["resources"]})
    finally:
        for fn in reversed(undo):
            fn()


def test_board_resources():
    undo = []
    try:
        _patch(board_resources.VIEWER, "resolve", lambda: "alice", undo)
        _patch(board_resources.TEAM, "roles_for_hand", lambda executor: ["dev"], undo)
        _patch(board_resources, "_project_live_boards", lambda project: [project, "wi_a"], undo)

        def list_for_roles(roles, status="ready", board=None, db_path=None, limit=50):
            return {"cards": [{"id": board + "-1", "assignee": "dev"}]}

        _patch(board_resources, "_list_for_roles", list_for_roles, undo)
        _patch(board_resources.DISPATCH, "resolve", lambda cards, viewer: (cards[:1], cards[1:]), undo)
        got = _json_text(board_resources.read("board://One Creator/mine", visibility="founder"))
        check("board://{project}/mine normalizes project and uses claude-code roles",
              got["project"] == "one-creator" and got["executor"] == "claude-code", got)
        check("board://{project}/mine keeps dispatch-filtered cards and reports unattributed",
              got["count"] == 1 and got.get("unattributed") == 1, got)

        _patch(board_resources.VIEWER, "resolve", lambda: None, undo)
        denied = False
        try:
            board_resources.read("board://one-creator/mine", visibility="founder")
        except context_resources.ResourceNotFound:
            denied = True
        check("board resource fails closed when viewer is anonymous", denied)
    finally:
        for fn in reversed(undo):
            fn()


def test_notebook_resources():
    root = tempfile.mkdtemp()
    old = os.environ.get("OC_NOTEBOOK_DIR")
    os.environ["OC_NOTEBOOK_DIR"] = root
    try:
        os.makedirs(os.path.join(root, "notes"))
        with open(os.path.join(root, "notes", "a.md"), "w", encoding="utf-8") as f:
            f.write("# A\nbody")
        got = notebook_resources.read("notebook://notes/a.md", visibility="founder")
        check("notebook://{path} returns markdown body", got["contents"][0]["text"] == "# A\nbody")
        listed = notebook_resources.list_(visibility="founder")
        check("notebook list exposes markdown files",
              "notebook://notes/a.md" in {r["uri"] for r in listed["resources"]})
        escaped = False
        try:
            notebook_resources.read("notebook://../escape.md", visibility="founder")
        except context_resources.ResourceNotFound:
            escaped = True
        check("notebook resource path escape is not_found", escaped)
    finally:
        shutil.rmtree(root, ignore_errors=True)
        if old is None:
            os.environ.pop("OC_NOTEBOOK_DIR", None)
        else:
            os.environ["OC_NOTEBOOK_DIR"] = old


GOAL_ENV = ("OC_PROJECT_DECL", "OC_GOAL_FOCUS", "OC_GOAL_AREAS", "OC_GOAL_GOALS",
            "OC_PROJECT_CORE", "OC_ALLOW_DECL_OVERRIDE")


def test_project_goal_resources():
    root = tempfile.mkdtemp()
    saved = {k: os.environ.get(k) for k in GOAL_ENV}
    try:
        view = os.path.join(root, "projects.v1.json")
        focus = os.path.join(root, "focus.yaml")
        # goal's read surface is now produced by reflection off GoalManager, which reads its own
        #   declaration source (goal/core/*.yaml) rather than project's derived view. That means the
        #   goal half of this test needs its own fixture; `OC_ALLOW_DECL_OVERRIDE=1` is a
        #   fail-closed switch -- redirecting the declaration source has to be a deliberate act (same
        #   pattern as appliers' OC_PROJECT_CORE).
        areas_yaml = os.path.join(root, "areas.yaml")
        goals_yaml = os.path.join(root, "goals.yaml")
        with open(areas_yaml, "w", encoding="utf-8") as f:
            f.write("version: 1\nareas:\n"
                    "- slug: venture\n  title: Venture\n  why: why\n  budget: 100\n"
                    "  standard: std\n  status: active\n  objects: [Project]\n")
        with open(goals_yaml, "w", encoding="utf-8") as f:
            f.write("version: 1\ngoals:\n"
                    "- slug: ship\n  area: venture\n  title: Ship\n  why: why\n"
                    "  horizon: 2026-Q4\n  success:\n  - works\n  status: active\n")
        # project's read surface has likewise been switched to reflection off ProjectManager,
        #   reading its own declaration source (project/core/<slug>.yaml) rather than a derived view.
        #   That means it needs its own fixture too.
        project_core = os.path.join(root, "project-core")
        os.makedirs(project_core)
        for slug, exposure, body in (
                ("public", "public", "public body"),
                ("private", "private", "private body")):
            with open(os.path.join(project_core, "%s.yaml" % slug), "w",
                      encoding="utf-8") as f:
                f.write("slug: %s\ntitle: %s\ncategory: lab\narea: venture\n"
                        "exposure: %s\ngoals: [ship]\nmembers: [alice]\n"
                        "description: %s\n"
                        % (slug, slug.capitalize(), exposure, body))
        os.environ["OC_ALLOW_DECL_OVERRIDE"] = "1"
        os.environ["OC_GOAL_AREAS"] = areas_yaml
        os.environ["OC_GOAL_GOALS"] = goals_yaml
        os.environ["OC_PROJECT_CORE"] = project_core
        with open(view, "w", encoding="utf-8") as f:
            json.dump({
                "projects": [
                    {"slug": "public", "board": "public", "title": "Public",
                     "category": "lab", "area": "venture", "description": "public body",
                     "exposure": "public", "goals": ["ship"], "members": ["alice"]},
                    {"slug": "private", "board": "private", "title": "Private",
                     "category": "lab", "area": "venture", "description": "private body",
                     "exposure": "private", "goals": ["ship"], "members": ["alice"]},
                ],
                "areas": [
                    {"slug": "venture", "title": "Venture", "why": "why", "standard": "std",
                     "budget": 100, "status": "active", "objects": ["Project"]},
                ],
                "goals": [
                    {"slug": "ship", "title": "Ship", "why": "why", "area": "venture",
                     "horizon": "2026-Q4", "success": ["works"], "status": "active"},
                ],
            }, f)
        with open(focus, "w", encoding="utf-8") as f:
            f.write("main_thread: ship\nweek_top:\n  - finish\nnot_doing:\n  - drift\n")
        os.environ["OC_PROJECT_DECL"] = view
        os.environ["OC_GOAL_FOCUS"] = focus

        projects = _json_text(project_resources.read("project://index", visibility="founder"))
        check("project://index lists declared projects", projects["count"] == 2, projects)
        public = _json_text(project_resources.read("project://public", visibility="partner"))
        check("project://{project} exposes public project without members",
              public["slug"] == "public" and public["description"] == "public body"
              and "members" not in public, public)
        denied = False
        try:
            project_resources.read("project://private", visibility="partner")
        except context_resources.ResourceNotFound:
            denied = True
        check("project:// private project is not visible to partner", denied)

        areas = _json_text(goal_resources.read("area://index", visibility="founder"))
        check("area://index lists areas and active budget",
              areas["count"] == 1 and areas["active_budget_sum"] == 100, areas)
        goal = _json_text(goal_resources.read("goal://ship", visibility="founder"))
        check("goal://{goal} returns exact goal declaration",
              goal["slug"] == "ship" and goal["success"] == ["works"], goal)
        focus_doc = _json_text(goal_resources.read("goal://focus", visibility="founder"))
        check("goal://focus reads current focus", focus_doc["main_thread"] == "ship", focus_doc)
        denied_focus = False
        try:
            goal_resources.read("goal://focus", visibility="partner")
        except context_resources.ResourceNotFound:
            denied_focus = True
        check("goal://focus is founder-only", denied_focus)
    finally:
        shutil.rmtree(root, ignore_errors=True)
        for key, value in saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        # Clear the cache after switching the declaration source back to the real files -- the
        # store caches by mtime, and swapping paths doesn't change mtime.
        from goal.model import Area, Goal, Focus
        from project.model import Project
        for cls in (Area, Goal, Focus, Project):
            cls.__store__.invalidate()


def test_object_project_goal_resources():
    """Exercise disclosure reads against the center authority, never YAML overrides."""
    from domain import default_context_config
    import egress
    import object_scope
    from object_repository import ObjectRows
    from goal.manager import configure_ports as configure_goal
    from goal.model import Area, Focus, Goal
    from project.manager import configure_ports as configure_project
    from project.model import Project

    with tempfile.TemporaryDirectory() as root:
        database = os.path.join(root, "oc.db")
        timestamp = "2026-08-14T00:00:00Z"
        common = {"owner_ref": "principal://founder", "revision": 1,
                  "created_at": timestamp, "updated_at": timestamp}
        stores = {name: ObjectRows(name, path=database)
                  for name in ("area", "goal", "focus", "project")}
        stores["area"].put_row("venture", {
            **common, "title": "Venture", "why": "why", "budget": 100,
            "standard": "std", "status": "active", "objects": ["Project"]})
        stores["goal"].put_row("ship", {
            **common, "area": "venture", "title": "Ship", "why": "why",
            "horizon": "2026-Q4", "success": ["works"], "status": "active",
            "context": default_context_config(memory_scopes=("project",),
                                              inheritance=("project",))})
        stores["focus"].put_row("current", {
            **common, "main_thread": "ship", "week_top": ["finish"],
            "not_doing": ["drift"]})
        for slug, exposure, body in (("public", "public", "public body"),
                                     ("private", "private", "private body")):
            stores["project"].put_row(slug, {
                **common, "title": slug.capitalize(), "category": "lab",
                "area": "venture", "division": None, "exposure": exposure,
                "goals": ["ship"], "members": ["alice"], "description": body,
                "status": "active", "board": slug,
                "context": default_context_config(memory_scopes=("project",),
                                                  inheritance=("goals",))})

        Area.__store__.bind(stores["area"])
        Goal.__store__.bind(stores["goal"])
        Focus.__store__.bind(stores["focus"])
        Project.__store__.bind(stores["project"])
        configure_goal(area_record=egress.area_record, goal_record=egress.goal_record)
        configure_project(project_record=project_resources._project_record,
                          visible_projects=lambda: object_scope.visible_projects(
                              "founder", path=database))

        projects = _json_text(project_resources.read("project://index", visibility="founder"))
        check("project://index lists center-backed projects", projects["count"] == 2, projects)
        configure_project(visible_projects=lambda: object_scope.visible_projects(
            "partner", path=database))
        public = _json_text(project_resources.read("project://public", visibility="partner"))
        check("project://{project} trims public project members",
              public["slug"] == "public" and public["description"] == "public body"
              and "members" not in public, public)
        denied = False
        try:
            project_resources.read("project://private", visibility="partner")
        except context_resources.ResourceNotFound:
            denied = True
        check("private Project denial matches absence", denied)

        areas = _json_text(goal_resources.read("area://index", visibility="founder"))
        check("area://index lists center-backed Areas",
              areas["count"] == 1 and areas["active_budget_sum"] == 100, areas)
        goal = _json_text(goal_resources.read("goal://ship", visibility="founder"))
        check("goal://{goal} returns center-backed Goal",
              goal["slug"] == "ship" and goal["success"] == ["works"], goal)
        focus_doc = _json_text(goal_resources.read("goal://focus", visibility="founder"))
        check("goal://focus returns center-backed Focus", focus_doc["main_thread"] == "ship")


def test_bindings_and_index():
    team_mcp = FakeMCP()
    team_resources_api.register(team_mcp, io=direct_io, principal="founder", role="cockpit",
                                resources=team_resources, cockpit_principals={"founder"})
    check("team resource API registers all team:// templates",
          {"team://surface/{project}", "team://surface/{project}/{scope}",
           "team://roster", "team://roster/{role}", "team://resources/{project}/{hand}"}
          <= set(team_mcp.resources), set(team_mcp.resources))

    board_mcp = FakeMCP()
    board_resources_api.register(board_mcp, io=direct_io, principal="founder", role="cockpit",
                                 resources=board_resources, cockpit_principals={"founder"})
    notebook_mcp = FakeMCP()
    notebook_resources_api.register(notebook_mcp, io=direct_io, principal="founder", role="cockpit",
                                    resources=notebook_resources, cockpit_principals={"founder"})
    project_mcp = FakeMCP()
    project_resources_api.register(project_mcp, io=direct_io, principal="founder", role="cockpit",
                                   resources=project_resources, cockpit_principals={"founder"})
    goal_mcp = FakeMCP()
    goal_resources_api.register(goal_mcp, io=direct_io, principal="founder", role="cockpit",
                                resources=goal_resources, cockpit_principals={"founder"})
    workitem_mcp = FakeMCP()
    workitem_resources_api.register(
      workitem_mcp, io=direct_io, principal="founder", role="cockpit",
      resources=workitem_resources, cockpit_principals={"founder"})
    check("board/notebook/project/goal/workitem APIs register their URI templates",
          "board://{project}/mine" in board_mcp.resources
          and "notebook://{path}" in notebook_mcp.resources
        and {"project://index", "project://{project}",
               "project://{project}/context"} <= set(project_mcp.resources)
          and {"area://index", "area://{area}", "goal://index", "goal://{goal}", "goal://focus"}
        <= set(goal_mcp.resources)
        and "workitem://{project}/{workitem}/context" in workitem_mcp.resources)
    workitem_handler = workitem_mcp.resources["workitem://{project}/{workitem}/context"]
    check("WorkItem context handler preserves both URI template parameters",
        list(__import__("inspect").signature(workitem_handler).parameters)
        == ["project", "workitem"])

    try:
        team_resources_api.register(NoResourceMCP(), io=direct_io, principal="founder",
                                    role="cockpit", cockpit_principals={"founder"})
    except team_resources_api.ResourceSurfaceUnavailable:
        loud = True
    else:
        loud = False
    check("resource API loudly fails when FastMCP has no resource primitive", loud)
    try:
        workitem_resources_api.register(
            NoResourceMCP(), io=direct_io, principal="founder", role="cockpit",
            cockpit_principals={"founder"})
    except workitem_resources_api.ResourceSurfaceUnavailable:
        workitem_loud = True
    else:
        workitem_loud = False
    check("WorkItem resource API loudly fails without FastMCP resource support",
          workitem_loud)

    templates = {t["uriTemplate"]
                 for t in context_resources_api._resource_templates(EXTRA_RESOURCE_MODULES)}
    check("context://index template source includes disclosure resources",
          {"team://surface/{project}", "project://{project}", "area://{area}",
             "goal://{goal}", "workitem://{project}/{workitem}/context",
             "board://{project}/mine", "notebook://{path}"}
          <= templates, sorted(templates))
    manifest_templates = set(disclosure_catalog.implemented_resource_templates())
    check("implemented domain manifest resources project into disclosure templates",
          manifest_templates <= templates, sorted(manifest_templates - templates))
    bundle = disclosure_catalog.command_bundle("project")
    check("command bundle comes from capability catalog",
          bundle and bundle["domain"] == "project"
          and "project://index" in bundle["resources"]
          and "project_upsert" in bundle["tools"], bundle)


def main():
    test_team_resources()
    test_board_resources()
    test_notebook_resources()
    test_object_project_goal_resources()
    test_bindings_and_index()
    ok, n = sum(results), len(results)
    print(f"\n== {ok}/{n} checks passed ==")
    if ok != n:
        sys.exit(1)
    print("✅ disclosure resources: stable read URIs preserve existing tool semantics.")


if __name__ == "__main__":
    main()
