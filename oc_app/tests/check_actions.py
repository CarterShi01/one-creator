"""Actions: one declaration per module feeds the Agent's Skill and the client's button."""

from __future__ import annotations

import asyncio
import os
import tempfile

from contexture import Skill
from contexture.core.model.system_api import SystemAPI
from contexture.server.application import compile_application

from oc_app.app import app
from oc_app.capabilities.action_catalog import ACTIONS, ActionCatalog
from oc_app.capabilities.actions import Action
from oc_app.http_api.routes import HUMAN_ROUTES

MODULES = ("agent", "project", "team", "work", "automation")
TARGETS = {"", "project", "task"}


def _declarations() -> None:
    assert {action.module for action in ACTIONS} == set(MODULES)
    assert len({action.ref for action in ACTIONS}) == len(ACTIONS)
    for action in ACTIONS:
        assert action.target in TARGETS, action.ref
        assert action.title and len(action.title) <= 8, action.ref
        # One line a person can read: short, names the action, no line breaks.
        assert "\n" not in action.sentence and len(action.sentence) <= 60, action.ref
        assert action.ref in action.sentence
        # A module compiles and is tested alone, so it binds only its own nodes.
        assert all(ref.startswith(action.module + "/") for ref in action.uses), action.ref
        assert set(action.public()) == {"ref", "module", "name", "title", "sentence", "target"}
    for broken in (
        dict(sentence="请整理项目「{target}」。", target="project"),      # does not name the action
        dict(sentence="请用 OC 的 project/x 整理。", target="project"),   # target without placeholder
        dict(sentence="请用 OC 的 project/x 整理「{target}」。"),          # placeholder without target
        dict(sentence="请用 OC 的 project/x 整理。", uses=("work/list-tasks",)),  # binds another module
    ):
        try:
            Action(module="project", name="x", title="x", description="x", **broken)
        except ValueError:
            continue
        raise AssertionError(f"accepted an inconsistent action: {broken}")


def _catalog() -> None:
    catalog = ActionCatalog()
    everything = catalog.list_actions()
    assert everything["count"] == len(ACTIONS)
    project = catalog.list_actions("project")["actions"]
    assert [row["name"] for row in project] == ["save", "organize", "merge", "distill", "create"]
    assert all("instructions" not in row and "uses" not in row for row in everything["actions"])
    assert catalog.list_actions("unknown") == {"actions": [], "count": 0}
    route = next(route for route in HUMAN_ROUTES if route.path == "/v1/actions")
    assert (route.method, route.channel, route.operation) == ("GET", "actions_api", "list_actions")


async def _served() -> None:
    with tempfile.TemporaryDirectory(prefix="oc-actions-") as directory:
        saved = {key: os.environ.get(key) for key in ("OC_STORAGE_ROOT", "OC_AUTHORIZATION_ENFORCED")}
        os.environ.update(OC_STORAGE_ROOT=directory, OC_AUTHORIZATION_ENFORCED="0")
        try:
            from oc_app.bootstrap.storage import storage_runtime
            storage_runtime().initialize()
            compiled = compile_application(app)
            nodes = dict(compiled.index.walk())
            api = SystemAPI(compiled.disclosure)
            for action in ACTIONS:
                node = nodes[action.ref]
                assert isinstance(node, Skill), action.ref
                # Every step the procedure names is a real node of the served tree.
                assert set(action.uses) <= set(nodes), (action.ref, set(action.uses) - set(nodes))
                opened = await api.open_for_person(action.ref)
                assert action.ref in opened["instructions"]
                assert "得到明确同意后才写" in opened["instructions"]
                assert {item["ref"] for item in opened.get("uses", ())} == set(action.uses)
            # A module's actions are visible as soon as the module is opened.
            members = await api.open("project")
            assert "organize" in str(members)
            assert "agent" in {card["ref"] for card in (await api.discover())["roles"]}
        finally:
            for key, value in saved.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value


def main() -> int:
    _declarations()
    _catalog()
    asyncio.run(_served())
    print(f"oc_app actions: {len(ACTIONS)} actions across {len(MODULES)} modules pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
