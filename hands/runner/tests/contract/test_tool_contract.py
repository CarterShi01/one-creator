#!/usr/bin/env python3
"""Gate-0 contract freeze for the 0119 execution-backend migration."""

from __future__ import annotations

import asyncio
import hashlib
import inspect
import json
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from contexture.core.model.tool import Tool
from contexture.core.model.system_api import SystemAPI
from contexture.server.application import compile_parts

from oc_app.bootstrap.services import OneCreatorChannels
from oc_app.capabilities.execution import WorkExecutionRole
from oc_app.capabilities.workitem import WorkItemRole
from oc_app.modules.work_plan.adapters import cards
from oc_app.modules.execution.adapters import run


GOLDEN = Path(__file__).with_name("golden")


def _digest(value: dict) -> str:
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


def check_contexture_surface() -> None:
    expected = json.loads((GOLDEN / "contexture-tools.json").read_text())
    parts = compile_parts(
        name="0119-contract",
        roots=(WorkExecutionRole, WorkItemRole),
        channels=OneCreatorChannels(),
    )
    actual = {}
    for ref, node in parts.index.walk():
        if isinstance(node, Tool) and (
            ref.startswith("work-execution/") or ref == "workitem/create-workitem"
        ):
            actual[ref] = {
                "read_only": node.read_only,
                "schema_sha256": _digest(parts.index.schema_of(node)),
            }
    assert actual == expected


def check_kanban_compatibility_surface() -> None:
    expected = json.loads((GOLDEN / "kanban-functions.json").read_text())
    for module, key in ((cards, "cards"), (run, "run")):
        actual = {
            name: str(inspect.signature(getattr(module, name)))
            for name in expected[key]
        }
        assert actual == expected[key]


async def check_golden_responses() -> None:
    empty = json.loads((GOLDEN / "empty-flow.json").read_text())
    hitl = json.loads((GOLDEN / "hitl.json").read_text())
    with tempfile.TemporaryDirectory(prefix="oc-0119-contract-") as directory:
        with patch.dict("os.environ", {"OC_STORAGE_ROOT": directory}):
            channels = OneCreatorChannels(
                storage_root=directory,
                principal="runner",
                allowed_projects=("demo",),
            )
            api = SystemAPI(
                compile_parts(
                    name="0119-responses",
                    roots=(WorkExecutionRole,),
                    channels=channels,
                ).disclosure
            )
            for ref, sample in empty.items():
                call = api.invoke if ref == "work-execution/next-work" else api.invoke_read_only
                assert await call(ref, sample["request"]) == sample["response"]
            assert await api.invoke_read_only(
                "work-execution/parse-pending", {"notes": hitl["request"]}
            ) == hitl["response"]


def main() -> int:
    check_contexture_surface()
    check_kanban_compatibility_surface()
    asyncio.run(check_golden_responses())
    print("0119 Gate-0 tool contract: Contexture schemas and Kanban signatures frozen")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
