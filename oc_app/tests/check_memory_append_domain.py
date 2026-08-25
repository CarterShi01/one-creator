"""Public controller binding for host-authorized durable Markdown Memory append."""

from __future__ import annotations

import asyncio
import tempfile
from pathlib import Path

from contexture import Channels
from contexture.core.model.system_api import Refused, SystemAPI
from contexture.server.application import compile_parts
from storage.api import StorageCatalog

from oc_app.capabilities.memory import ProjectMemoryRole
from oc_app.modules.memory.adapters import MarkdownMemoryRepository
from oc_app.modules.memory.api import MemoryActor
from oc_app.modules.memory.application import MemoryApplication, MemoryUnauthorized
from oc_app.modules.workspace.adapters import DeskFactory, StorageWorkUnitRepository
from oc_app.modules.workspace.api import WorkspaceActor
from oc_app.modules.workspace.application import WorkspaceApplication


class MemoryChannels(Channels):
    root: Path

    def __init__(self) -> None:
        catalog = StorageCatalog(storage_root=self.root)
        workspace = WorkspaceApplication(
            DeskFactory(catalog), StorageWorkUnitRepository(catalog),
            actor=lambda: WorkspaceActor("runner", ("alpha",), False),
        )
        self.memory_api = MemoryApplication(
            MarkdownMemoryRepository(catalog), workspace,
            actor=lambda: MemoryActor("runner", ("alpha",), False, "alpha"),
        )


async def check() -> None:
    with tempfile.TemporaryDirectory(prefix="oc-app-memory-append-domain-") as directory:
        MemoryChannels.root = Path(directory)
        api = SystemAPI(compile_parts(name="memory-append-domain", roots=(ProjectMemoryRole,), channels=MemoryChannels()).disclosure)
        appended = await api.invoke("memory/append", {"uri": "memory://project/alpha", "body": "durable", "title": "Fact"})
        assert appended["ref"] == "memory://project/alpha"
        read_back = await api.invoke_read_only(
            "memory/read", {"uri": "memory://project/alpha", "byte_budget": 4096}
        )
        assert "durable" in read_back["body"] and read_back["ref"] == "memory://project/alpha"
        adr = """---
id: ADR-7
title: Durable Memory
status: accepted
---
> **Y-statement**: Store decisions outside an individual machine.
"""
        ingested = await api.invoke("memory/ingest-adr", {"markdown": adr})
        repeated = await api.invoke("memory/ingest-adr", {"markdown": adr})
        assert ingested["adr"] == "ADR-7" and not ingested["deduped"] and repeated["deduped"]
        memory = (MemoryChannels.root / "durable/git/projects/alpha/memory/memory.md").read_text(encoding="utf-8")
        assert memory.count("ADR ADR-7") == 1 and "## ADRs(从 repo 吸收)" in memory
        try:
            await api.invoke("memory/append", {"uri": "memory://global/global-notes.md", "body": "forbidden"})
        except Exception as error:
            assert isinstance(error.__cause__, MemoryUnauthorized)
        else:
            raise AssertionError("non-founder controller wrote global memory")
        try:
            await api.invoke_read_only("memory/append", {"uri": "memory://project/alpha", "body": "no"})
        except Refused:
            pass
        else:
            raise AssertionError("read-only gateway accepted Memory append")


def main() -> int:
    asyncio.run(check())
    print("oc_app Memory: read/append controllers keep host-derived scope")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
