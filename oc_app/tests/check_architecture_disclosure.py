"""Offline gates for independent Architecture data and unbound compilation."""

from __future__ import annotations

import asyncio
import json
import tempfile
from pathlib import Path

from contexture.core.errors import ModelValidationError
from contexture.core.model.runtime import ApplicationRuntime
from contexture.server import compile_application

from oc_app.architecture import compile_architecture
from oc_app.architecture.validation import (
    FORBIDDEN_ROOTS,
    architecture_digest,
    validate_architecture,
)
from oc_app.bootstrap.application import app as runtime_app


async def check() -> None:
    first = compile_architecture()
    second = compile_architecture()
    assert first.index is not second.index
    assert architecture_digest(first) == architecture_digest(second)
    assert not first.index.is_bound
    assert not hasattr(first, "resources")
    try:
        ApplicationRuntime(first.index)
    except ModelValidationError:
        pass
    else:
        raise AssertionError("Architecture unbound Index constructed ApplicationRuntime")

    runtime = compile_application(runtime_app)
    assert runtime.index is not first.index and runtime.index.is_bound
    architecture_refs = {ref for ref, _ in first.index.walk()}
    runtime_refs = {ref for ref, _ in runtime.index.walk()}
    assert "one-creator-system" in architecture_refs
    assert "one-creator-system" not in runtime_refs
    assert not (FORBIDDEN_ROOTS & {ref.split("/", 1)[0] for ref in architecture_refs})

    roots = await first.server().surface.api.discover()
    assert [card["ref"] for card in roots["roles"]] == ["one-creator-system"]
    root = await first.server().surface.api.open("one-creator-system")
    cold = json.dumps(root, ensure_ascii=False).lower()
    for provider in ("omnigent", "prefect", "kanboard", "silverbullet", "hermes"):
        assert provider not in cold
    lifecycle = await first.server().surface.api.open(
        "one-creator-system/work-lifecycle"
    )
    warm = json.dumps(lifecycle, ensure_ascii=False).lower()
    for provider in ("omnigent", "prefect", "kanboard"):
        assert provider not in warm

    # A realistic Brain reading journey keeps the OC-facing Hand abstraction,
    # Hands execution custody and business work control distinct, then opens a
    # provider only when the decision actually depends on it.
    work = await first.server().surface.api.open(
        "one-creator-system/work-lifecycle/work-execution"
    )
    session = await first.server().surface.api.open(
        "one-creator-system/hand-management/hands-control"
    )
    assert {card["name"] for card in work["tools"]} == {
        "authority-kanboard", "provider-prefect",
    }
    assert [card["name"] for card in session["tools"]] == ["provider-omnigent"]
    assert "business" in work["instructions"]
    assert "Hands owns execution-resource" in session["instructions"]
    opened = await first.server().surface.api.open(
        "one-creator-system/hand-management/hands-control"
    )
    omnigent = opened["tools"][0]
    assert omnigent["ref"].endswith("provider-omnigent")
    assert "input_schema" not in omnigent and "read_only" not in omnigent
    brain = await first.server().surface.api.open("one-creator-system/brain")
    for section in (
        "facts", "inferences", "options", "trade-offs", "risks",
        "verification", "decision-needed",
    ):
        assert section in brain["instructions"]
    assert "status quo" in brain["instructions"]
    assert "inference" in brain["instructions"]

    # Removing one declared Runtime overlap must make the differential gate red.
    manifest_path = Path(".gen/oc-app-capability-manifest.v2.json")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["operations"] = [
        item for item in manifest["operations"]
        if item.get("contexture_ref") != "hands/session-get"
    ]
    with tempfile.TemporaryDirectory(prefix="oc-architecture-drift-") as directory:
        changed = Path(directory) / "manifest.json"
        changed.write_text(json.dumps(manifest), encoding="utf-8")
        try:
            validate_architecture(first, runtime_manifest=changed)
        except ValueError as error:
            assert "hands/session-get" in str(error)
        else:
            raise AssertionError("Architecture differential drift was accepted")


def main() -> int:
    asyncio.run(check())
    print("oc_app Architecture: independent data, source contracts, and unbound Index pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
