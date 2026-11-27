"""Actions: one declaration per module feeds the Agent's Skill and the client's button."""

from __future__ import annotations

import asyncio
import json
import os
import re
import tempfile
from importlib import import_module
from pathlib import Path

from contexture import Skill, Tool
from contexture.core.model.system_api import SystemAPI
from contexture.server.application import compile_application

from oc_app.app import app
from oc_app.capabilities.action_catalog import ACTIONS, ActionCatalog
from oc_app.capabilities import actions as actions_module
from oc_app.capabilities.actions import ENTRY, GROUPS, Action
from oc_app.http_api.routes import HUMAN_ROUTES

MODULES = ("agent", "project", "team", "work", "automation")
#: The four resources whose ribbon is generated from the catalog.
RESOURCES = ("agent", "project", "team", "work")
TARGETS = {"", "project", "task", "agent", "member", "machine", "session"}
PUBLIC = {"ref", "module", "name", "title", "sentence", "target",
          "kind", "group", "hint", "command", "order",
          "icon", "prominent", "variants", "requires", "danger"}
REPO = Path(__file__).resolve().parents[2]
#: Icon names the client draws (frontend/workspace/src/ui/enterprise/ActionIcon.tsx).
ICONS = set(re.findall(r'^  "([a-z0-9-]+)": ', (REPO / "frontend/workspace/src/ui/enterprise/ActionIcon.tsx")
                       .read_text(encoding="utf-8"), re.M))
#: The condition vocabulary (frontend/contract/actions.ts ACTION_CONDITIONS): name -> applies | prerequisite.
CONDITIONS = dict(re.findall(r'^  "([a-z]+\.[a-z-]+)": \{ kind: "(applies|prerequisite)"',
                             (REPO / "frontend/contract/actions.ts").read_text(encoding="utf-8"), re.M))
AGENT = tuple(action for action in ACTIONS if action.kind == "agent")
DIRECT = tuple(action for action in ACTIONS if action.kind == "direct")


def _declarations() -> None:
    assert {action.module for action in ACTIONS} == set(MODULES)
    assert len({action.ref for action in ACTIONS}) == len(ACTIONS)
    assert len({action.command for action in DIRECT}) == len(DIRECT)
    for action in ACTIONS:
        assert action.target in TARGETS, action.ref
        assert action.group in GROUPS and isinstance(action.order, int), action.ref
        # Mixed Chinese/English labels such as "扫描 Session" remain compact at
        # ten code points and are measured by the responsive Ribbon at runtime.
        assert action.title and len(action.title) <= 10, action.ref
        assert set(action.public()) == PUBLIC
        if action.module in RESOURCES:
            # The hover text: one or two plain Chinese sentences.
            assert action.hint and "\n" not in action.hint and len(action.hint) <= 60, action.ref
            assert action.order > 0, action.ref
    # The ribbon (resource-experience spec 9): every button has an icon the client
    # draws, conditions come from the shared vocabulary, and only a direct
    # operation is dangerous. Agent procedures may have prerequisites too: the
    # same Ribbon disables them until the person's selection is sufficient.
    assert ICONS and CONDITIONS
    for action in ACTIONS:
        assert action.icon in ICONS, (action.ref, action.icon)
        assert set(action.requires) <= set(CONDITIONS), (action.ref, set(action.requires) - set(CONDITIONS))
        assert all(name.split(".")[0] == action.target for name in action.requires), action.ref
        if action.kind == "agent":
            assert not action.danger, action.ref
        for variant in action.variants:
            assert "\n" not in variant.sentence and len(variant.sentence) <= 60, (action.ref, variant.name)
            assert len(variant.title) <= 8 and len(variant.hint) <= 40, (action.ref, variant.name)
    dangerous = {action.ref for action in ACTIONS if action.danger}
    assert dangerous == {"agent/disconnect", "project/trash", "project/archive", "work/stop", "work/archive"}, dangerous
    # The one variant set so far: its procedure names each focus (team/organize.md step 3).
    organize = next(action for action in ACTIONS if action.ref == "team/organize")
    assert [variant.name for variant in organize.variants] == ["all", "overlap", "stale"]
    # Pause and resume never show together: they need opposite states.
    by_ref = {action.ref: action for action in ACTIONS}
    assert by_ref["project/pause"].requires == ("project.active",) and by_ref["project/resume"].requires == ("project.paused",)
    # Spec 9.11: 归档这次会话 organizes, 历史版本 is something to look at.
    assert (by_ref["agent/archive-session"].group, by_ref["team/history"].group) == ("organize", "review")
    for action in AGENT:
        # One short sentence a person can read. The one batch action has a
        # bounded selection block after its instruction.
        if action.ref == "agent/archive-selected-sessions":
            assert action.sentence.count("\n") == 1 and "{selection}" in action.sentence
            assert len(action.sentence) <= 100
        elif action.ref == "agent/organize-sessions":
            assert "\n" not in action.sentence and {"{project}", "{period}"} <= set(
                re.findall(r"\{[a-z]+\}", action.sentence))
            assert len(action.sentence) <= 100
        else:
            assert "\n" not in action.sentence and len(action.sentence) <= 60, action.ref
        assert action.ref in action.sentence
        assert action.command == "" and action.available, action.ref
        # A module compiles and is tested alone, so it binds only its own nodes.
        assert all(ref.startswith(action.module + "/") for ref in action.uses), action.ref
    for action in DIRECT:
        assert action.command == f"{action.module}.{action.name}", action.ref
        assert action.sentence == "" and action.uses == (), action.ref
    # Only Agent actions become Skills under the module's Role.
    for module in MODULES:
        built = import_module(f"oc_app.capabilities.{module}.actions").action_skills()
        assert [skill.name for skill in built] == [
            action.name for action in AGENT if action.module == module], module
    # Module consolidation: discuss and review-portfolio replaced two Team members.
    assert (len(ACTIONS), len(AGENT), len(DIRECT)) == (60, 34, 26)
    assert "task.continuing" in by_ref["work/pause"].requires
    assert "task.paused" in by_ref["work/resume"].requires
    for ref, target in (("project/share-draft", "project"), ("team/share-draft", "member")):
        action = by_ref[ref]
        assert action.kind == "direct" and action.target == target
        assert (action.group, action.order, action.icon) == ("use", 35, "send")
        assert action.requires == (("member.accepted",) if target == "member" else ())
        assert action.sentence == "" and action.uses == ()
        assert ref not in {item.ref for item in AGENT}
    portfolio = next(skill for skill in import_module("oc_app.capabilities.project.actions").action_skills()
                     if skill.name == "review-portfolio")
    # It reads over MCP; it never asks an Agent to run a local command.
    assert "python" not in portfolio.instructions and "oc_app." not in portfolio.instructions
    assert "work/list-tasks" in portfolio.instructions
    # Cold-start archiving never covers all history: the person fills in a scope.
    sessions = next(action for action in ACTIONS if action.ref == "agent/organize-sessions")
    assert "项目：{project}" in sessions.sentence and "时间：{period}" in sessions.sentence
    # The one automation action predates the ribbon and keeps the defaults.
    review = next(action for action in ACTIONS if action.ref == "automation/review")
    assert (review.kind, review.group, review.hint, review.command, review.order) == ("agent", "use", "", "", 0)
    # Every resource has something to press before an object is selected.
    for module in RESOURCES:
        assert any(action.module == module and action.target == "" for action in ACTIONS), module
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
    for broken in (
        dict(kind="direct"),                                                # no command
        dict(kind="direct", command="project.y"),                           # command is not module.name
        dict(kind="direct", command="project.x", sentence="请用 OC 的 project/x 整理。"),  # an Agent sentence
        dict(kind="direct", command="project.x", uses=("project/get-project",)),        # binds an MCP node
        dict(kind="agent", command="project.x", sentence="请用 OC 的 project/x 整理。"),  # command on an Agent action
        dict(kind="other", command="project.x"),
        dict(kind="direct", command="project.x", group="look"),
        dict(kind="direct", command="project.x", target="file"),
    ):
        try:
            Action(module="project", name="x", title="x", description="x", **broken)
        except ValueError:
            continue
        raise AssertionError(f"accepted an inconsistent action: {broken}")
    Action(module="project", name="x", title="x", kind="direct", command="project.x", target="member")
    from oc_app.capabilities.actions import Variant
    one = Variant(name="a", title="甲", hint="甲", sentence="请用 OC 的 project/x 整理。")
    two = Variant(name="b", title="乙", hint="乙", sentence="请用 OC 的 project/x 只整理一半。")
    agent = dict(module="project", name="x", title="x", description="x", sentence="请用 OC 的 project/x 整理。")
    Action(**agent, variants=(one, two))
    for broken in (
        dict(agent, variants=(one,)),                                       # one variant is no choice
        dict(agent, variants=(two, one)),                                   # the default is not the sentence
        dict(agent, variants=(one, Variant(name="b", title="乙", hint="乙", sentence="请只整理一半。"))),  # names no action
        dict(agent, variants=(one, Variant(name="a", title="乙", hint="乙", sentence="请用 OC 的 project/x 再整理。"))),
        dict(agent, danger=True),                                           # an Agent action is never dangerous
        dict(agent, requires=("project.active",)),                          # a condition needs a selected object
        dict(agent, icon="Bad Icon"),
        dict(module="project", name="x", title="x", kind="direct", command="project.x", target="project",
             requires=("project.active", "project.active")),
    ):
        try:
            Action(**broken)
        except ValueError:
            continue
        raise AssertionError(f"accepted an inconsistent action: {broken}")


#: A node ref written in a procedure: `module/...` in backticks.
_REF = re.compile(r"`((?:%s)(?:/[a-z0-9-]+)+)`" % "|".join(MODULES))
_CJK = re.compile(r"[\u3400-\u9fff]+")
#: Client labels a procedure may name besides button titles: the review panel, a member
#: in training, and the page and tab that list schedules.
UI_LABELS = {"待决定", "培养中", "自动化", "定时"}


def _language() -> None:
    """An Agent reads English; a person reads the client's Chinese (action-writing.md, section 1)."""
    assert not _CJK.search(ENTRY)
    titles = {action.title for action in ACTIONS} | UI_LABELS
    for action in AGENT:
        assert not _CJK.search(action.description), action.ref
        assert _CJK.search(action.title) and _CJK.search(action.sentence), action.ref
        body = (Path(actions_module.__file__).parent / action.module / "actions" / f"{action.name}.md").read_text(
            encoding="utf-8")
        # The only Chinese in a procedure is a button or panel the person is pointed to.
        foreign = set(_CJK.findall(body)) - titles
        assert not foreign, (action.ref, foreign)


def _named_refs(action: Action, nodes: dict) -> None:
    """P11: a procedure names real nodes, binds its own module's Tools, and binds nothing it does not name."""
    body = (Path(actions_module.__file__).parent / action.module / "actions" / f"{action.name}.md").read_text(
        encoding="utf-8")
    # P10: a read-only action says so first, and its routing card says so too.
    opening = body.split("\n\n", 2)[1]
    assert opening.startswith("Read only.") == ("read only" in action.description), action.ref
    named = set(_REF.findall(body))
    assert named <= set(nodes), (action.ref, named - set(nodes))
    own_tools = {ref for ref in named
                 if ref.startswith(action.module + "/") and isinstance(nodes[ref], Tool)}
    assert own_tools <= set(action.uses), (action.ref, own_tools - set(action.uses))
    assert set(action.uses) <= named, (action.ref, set(action.uses) - named)
    for ref in named:
        module = ref.split("/", 1)[0]
        if module != action.module and isinstance(nodes[ref], Tool):
            # Another module's Tool is reached by opening that module first.
            assert f"`{module}`" in body, (action.ref, ref)


def _catalog() -> None:
    catalog = ActionCatalog()
    # A client that predates direct actions asks without ``kind`` and gets only
    # the Agent buttons it can copy a sentence from.
    everything = catalog.list_actions()
    assert everything["count"] == len(AGENT)
    assert {row["kind"] for row in everything["actions"]} == {"agent"}
    project = catalog.list_actions("project")["actions"]
    assert [row["name"] for row in project] == [
        "save", "organize", "merge", "distill", "create", "create-sub", "use", "plan", "organize-all",
        "review-portfolio"]
    assert all("instructions" not in row and "uses" not in row for row in everything["actions"])
    assert catalog.list_actions("unknown") == {"actions": [], "count": 0}
    # A ribbon asks for both kinds; declared-but-unavailable buttons stay out.
    ribbon = catalog.list_actions(kind="all")["actions"]
    assert [row["ref"] for row in ribbon] == [action.ref for action in ACTIONS if action.available]
    fixture = json.loads((REPO / "frontend/web/ui-contract/action-catalog.fixture.json").read_text(encoding="utf-8"))
    assert fixture == catalog.list_actions(kind="all"), "Refresh the human Action fixture from the real catalog"
    assert {"project/share-draft", "team/share-draft"} <= {
        row["ref"] for row in catalog.list_actions(kind="direct")["actions"]}
    assert {"agent/rename", "agent/disconnect"} <= {action.ref for action in DIRECT if action.available}
    assert all(row["command"] for row in catalog.list_actions(kind="direct")["actions"])
    # Collection buttons (target "") are listed apart from a selected object's.
    collection = catalog.list_actions("project", target="", kind="all")["actions"]
    assert [row["ref"] for row in collection] == [
        "project/create", "project/organize-all", "project/review-portfolio"]
    selected = catalog.list_actions("project", target="project", kind="all")["actions"]
    assert "project/create" not in {row["ref"] for row in selected}
    assert {"project/save", "project/create-sub", "project/use", "project/plan", "project/archive",
            "project/history"} <= {row["ref"] for row in selected}
    # One Agent's own sessions and self-description, plus renaming or disconnecting it.
    assert [row["ref"] for row in catalog.list_actions("agent", target="agent", kind="all")["actions"]] == [
        "agent/archive-session", "agent/inventory", "agent/resume", "agent/organize-sessions",
        "agent/archive-selected-sessions", "agent/rename", "agent/disconnect"]
    assert [row["ref"] for row in catalog.list_actions("agent", target="session", kind="all")["actions"]] == [
        "agent/prepare-scanned-session"]
    assert [row["ref"] for row in catalog.list_actions("agent", target="", kind="all")["actions"]] == [
        "agent/connect", "agent/overview", "agent/review-sessions"]
    assert [row["ref"] for row in catalog.list_actions("work", target="task")["actions"]] == [
        "work/take-task", "work/split", "work/explain", "work/save-results"]
    assert [row["ref"] for row in catalog.list_actions("work", target="")["actions"]] == [
        "work/plan", "work/take", "work/tidy"]
    assert [row["ref"] for row in catalog.list_actions("team", target="")["actions"]] == [
        "team/consult", "team/discuss", "team/capture", "team/hire", "team/organize", "team/gaps"]
    assert [row["ref"] for row in catalog.list_actions("team", target="member")["actions"]] == [
        "team/capture-member", "team/assign"]
    for wrong in (dict(target="file"), dict(kind="manual")):
        try:
            catalog.list_actions(**wrong)
        except ValueError:
            continue
        raise AssertionError(f"accepted {wrong}")
    route = next(route for route in HUMAN_ROUTES if route.path == "/v1/actions")
    assert (route.method, route.channel, route.operation) == ("GET", "actions_api", "list_actions")


async def _served() -> None:
    with tempfile.TemporaryDirectory(prefix="oc-actions-") as directory:
        saved = {key: os.environ.get(key) for key in ("OC_STORAGE_ROOT", "OC_AUTHORIZATION_ENFORCED")}
        os.environ.update(OC_STORAGE_ROOT=directory, OC_AUTHORIZATION_ENFORCED="1")
        try:
            from oc_app.bootstrap.storage import storage_runtime
            storage_runtime().initialize()
            compiled = compile_application(app)
            nodes = dict(compiled.index.walk())
            api = SystemAPI(compiled.disclosure)
            for action in DIRECT:
                # A page operation is never an MCP node.
                assert action.ref not in nodes, action.ref
            for action in AGENT:
                node = nodes[action.ref]
                assert isinstance(node, Skill), action.ref
                # Every step the procedure names is a real node of the served tree.
                assert set(action.uses) <= set(nodes), (action.ref, set(action.uses) - set(nodes))
                _named_refs(action, nodes)
                opened = await api.open_for_person(action.ref)
                assert action.ref in opened["instructions"]
                # The shared opening contract (ENTRY) leads every procedure.
                assert "Do not request per-file or per-version approval" in opened["instructions"]
                assert "Before any write, show the person every item" not in opened["instructions"]
                assert "owner/action-specific consent requirement" in opened["instructions"]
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
    _language()
    asyncio.run(_served())
    print(f"oc_app actions: {len(AGENT)} Agent and {len(DIRECT)} direct actions across {len(MODULES)} modules pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
