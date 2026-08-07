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
import notebook_resources  # noqa: E402
import notebook_resources_api  # noqa: E402
import team_resources  # noqa: E402
import team_resources_api  # noqa: E402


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
        _patch(board_resources.TEAM, "roles_for_executor", lambda executor: ["dev"], undo)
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
    check("board/notebook resource APIs register their URI templates",
          "board://{project}/mine" in board_mcp.resources
          and "notebook://{path}" in notebook_mcp.resources)

    try:
        team_resources_api.register(NoResourceMCP(), io=direct_io, principal="founder",
                                    role="cockpit", cockpit_principals={"founder"})
    except team_resources_api.ResourceSurfaceUnavailable:
        loud = True
    else:
        loud = False
    check("resource API loudly fails when FastMCP has no resource primitive", loud)

    templates = {t["uriTemplate"] for t in context_resources_api._resource_templates()}
    check("context://index template source includes disclosure resources",
          {"team://surface/{project}", "board://{project}/mine", "notebook://{path}"}
          <= templates, sorted(templates))


def main():
    test_team_resources()
    test_board_resources()
    test_notebook_resources()
    test_bindings_and_index()
    ok, n = sum(results), len(results)
    print(f"\n== {ok}/{n} checks passed ==")
    if ok != n:
        sys.exit(1)
    print("✅ disclosure resources: stable read URIs preserve existing tool semantics.")


if __name__ == "__main__":
    main()
