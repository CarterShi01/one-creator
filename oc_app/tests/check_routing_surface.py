"""Keep OC's routing surface precise without changing Contexture's protocol."""

from __future__ import annotations

import asyncio
import json
import os
import tempfile
from pathlib import Path

from contexture.core.model.system_api import GATEWAY_TOOLS, SystemAPI
from contexture.server import compile_application
from contexture.server.instructions import INSTRUCTIONS_LIMIT, ROSTER_BUDGET, build

from oc_app.app import app

ROOT_REFS = (
    "project", "project-intent", "project-adoption", "work", "hands",
    "infrastructure", "team", "information", "message", "notebook",
    "account", "resident", "schedule", "audit", "oc",
)

ROUTING_DESCRIPTIONS = {
    "project": "管理项目树、生命周期、资源和工作区绑定；不管理任务。",
    "project-intent": "管理项目内的规范性决策、约束、关系和评审状态。",
    "work": "管理任务、状态、依赖、计划和执行尝试；不管理项目方向或身份。",
    "infrastructure": "读取机器身份、平台、信任和恢复声明；实时主机属于执行端。",
    "information": "接收、丰富、分流和投递连接器事件；不存储文档。",
    "message": "读取并处理当前主体的持久收件箱。",
    "notebook": "管理与项目资源相互独立的 Obsidian Vault 笔记。",
    "resident": "管理持久 Agent 提供的无人值守工作和外部服务连接。",
}

EXPECTED_COUNTS = {"role": 82, "skill": 63, "tool": 365}
RETIRED_PASSWORD_TOOLS = frozenset({
    "account/authenticate-account",
    "account/invite-account",
    "account/issue-password-reset",
    "account/pending-password-resets",
})
ROOT_TITLES_ZH = (
    "项目", "项目意图", "项目接入", "工作", "执行端", "基础设施",
    "团队", "信息", "消息", "笔记", "账户", "常驻能力", "计划任务",
    "审计", "OC 命令",
)
FIXTURE = Path(__file__).with_name("fixtures") / "routing_cases.v1.json"
REPO = Path(__file__).resolve().parents[2]
HAND_INSTRUCTIONS = REPO / "hands/providers/omnigent/instructions/OC-HAND-BASE.md"


def _fixture() -> list[dict]:
    document = json.loads(FIXTURE.read_text(encoding="utf-8"))
    assert document["schema"] == "oc.routing-cases/1"
    cases = document["cases"]
    assert isinstance(cases, list) and cases
    assert len({case["id"] for case in cases}) == len(cases)
    return cases


async def check() -> None:
    hand_instructions = HAND_INSTRUCTIONS.read_text(encoding="utf-8")
    for phrase in (
        "Enter OC only when the current user explicitly asks",
        "Do not infer activation from generic words such as",
        "`contexture_inspect` before opening one",
        "If a write target remains ambiguous after inspection",
        "before invoking it.",
    ):
        assert phrase in hand_instructions

    with tempfile.TemporaryDirectory(prefix="oc-routing-surface-") as directory:
        previous = os.environ.get("OC_STORAGE_ROOT")
        os.environ["OC_STORAGE_ROOT"] = directory
        try:
            from oc_app.bootstrap.storage import storage_runtime
            storage_runtime().initialize()
            compiled = compile_application(app)
            api = SystemAPI(compiled.disclosure)

            discovered = await api.discover()
            cards = discovered["roles"]
            assert tuple(card["ref"] for card in cards) == ROOT_REFS
            assert tuple(card["title"] for card in cards) == ROOT_TITLES_ZH
            descriptions = {card["ref"]: card["description"] for card in cards}
            assert {ref: descriptions[ref] for ref in ROUTING_DESCRIPTIONS} == ROUTING_DESCRIPTIONS

            counts = {
                kind: sum(
                    1
                    for ref, node in compiled.index.walk()
                    if node.kind == kind and compiled.disclosure.model_can_see(ref)
                )
                for kind in EXPECTED_COUNTS
            }
            assert counts == EXPECTED_COUNTS, {
                "expected": EXPECTED_COUNTS,
                "actual": counts,
            }
            visible_tools = {
                ref
                for ref, node in compiled.index.walk()
                if node.kind == "tool" and compiled.disclosure.model_can_see(ref)
            }
            assert "account/invite-identity-account" in visible_tools
            assert visible_tools.isdisjoint(RETIRED_PASSWORD_TOOLS)

            wire = compiled.server().build()
            instructions = wire.instructions
            assert len(instructions) <= INSTRUCTIONS_LIMIT
            roster = build(compiled.disclosure, budget=ROSTER_BUDGET)
            assert "more root role(s)" not in roster
            for ref in ROOT_REFS:
                card = next(card for card in cards if card["ref"] == ref)
                assert f"- {card['title']} ({ref}): {descriptions[ref]}" in roster

            candidates = await api.inspect(["project", "work"])
            assert [item["node"]["ref"] for item in candidates["items"]] == [
                "project", "work",
            ]
            rendered = json.dumps(candidates)
            assert '"instructions":' not in rendered
            assert "input_schema" not in rendered
            assert "read_only" not in rendered

            listed = await wire.list_tools()
            assert tuple(tool.title for tool in listed) == (
                "浏览 One Creator 能力",
                "比较 One Creator 能力",
                "打开 One Creator 能力",
                "读取 One Creator 数据",
                "执行 One Creator 变更",
            )
            assert tuple(tool.annotations.title for tool in listed) == tuple(
                tool.title for tool in listed
            )
            assert wire._lowlevel_server.title == "One Creator"

            english = compiled.server(locale="en-US")
            english_cards = (await english.surface.api.discover())["roles"]
            assert english.locale == "en"
            assert english_cards[0] == {
                "kind": "role",
                "name": "project",
                "title": "Projects",
                "description": (
                    "Manage the Project tree, lifecycle, resources, and workspace "
                    "bindings; not Tasks."
                ),
                "ref": "project",
            }
            assert tuple(tool.title for tool in await english.build().list_tools()) == (
                "Browse One Creator capabilities",
                "Compare One Creator capabilities",
                "Open a One Creator capability",
                "Read One Creator data",
                "Make a One Creator change",
            )
        finally:
            if previous is None:
                os.environ.pop("OC_STORAGE_ROOT", None)
            else:
                os.environ["OC_STORAGE_ROOT"] = previous

    assert GATEWAY_TOOLS == (
        "contexture_discover", "contexture_inspect", "contexture_open",
        "contexture_invoke_read_only", "contexture_invoke",
    )

    cases = _fixture()
    known = set(ROOT_REFS)
    kinds = {case["kind"] for case in cases}
    assert {"activation", "non-activation", "near-neighbor", "cross-domain", "write-clarification"} <= kinds
    for case in cases:
        expected = case["expected_refs"]
        assert all(ref in known for ref in expected), case["id"]
        if case["activation"] == "none":
            assert not expected, case["id"]
        if case["kind"] == "cross-domain":
            assert len(expected) > 1, case["id"]
        if case["kind"] == "write-clarification":
            assert case.get("requires_clarification_before_write") is True

def main() -> int:
    asyncio.run(check())
    print("OC routing surface: root cards, Contexture boundary, and evaluation fixture pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
