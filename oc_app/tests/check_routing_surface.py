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
    "goal", "project", "project-intent", "project-adoption", "work", "hands",
    "infrastructure", "team", "information", "message", "notebook", "desk", "memory",
    "account", "schedule", "audit",
)

ROUTING_DESCRIPTIONS = {
    "goal": "Set Areas, finite outcomes, and current Focus; not Projects or Tasks.",
    "project": "Manage Project identity, owners, lifecycle and features; not outcomes or Tasks.",
    "project-intent": "Manage a Project's normative decisions, constraints, links and review states.",
    "work": "Manage Tasks, status, dependencies, plans and attempts; not goals or Project identity.",
    "infrastructure": "Read Machine identity, platform, trust and recovery; live Hosts are hands.",
    "information": "Ingest, enrich, triage and deliver connector events; not document storage.",
    "message": "Read and disposition this principal's durable Inbox.",
    "desk": "Manage the principal's Central Desk files; Obsidian Vault is notebook.",
    "notebook": "Manage Obsidian Vault notes; not Desk or OC Memory.",
    "memory": "Manage durable Memory; not Goal Context or Project knowledge.",
}

EXPECTED_COUNTS = {"role": 73, "skill": 47, "tool": 344}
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
            assert counts == EXPECTED_COUNTS
            assert compiled.index.find("desk/search").kind == "tool"
            assert compiled.index.find("memory/search").kind == "tool"

            instructions = compiled.server().build().instructions
            assert len(instructions) <= INSTRUCTIONS_LIMIT
            roster = build(compiled.disclosure, budget=ROSTER_BUDGET)
            assert "more root role(s)" not in roster
            for ref in ROOT_REFS:
                assert f"- {ref}: {descriptions[ref]}" in roster

            candidates = await api.inspect(["goal", "project", "work"])
            assert [item["node"]["ref"] for item in candidates["items"]] == [
                "goal", "project", "work",
            ]
            rendered = json.dumps(candidates)
            assert '"instructions":' not in rendered
            assert "input_schema" not in rendered
            assert "read_only" not in rendered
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
