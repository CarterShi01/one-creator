"""Public Contexture binding for host-provisioned WorkUnit Memory writes."""

from __future__ import annotations

import asyncio
import tempfile
from pathlib import Path

from contexture.core.model.system_api import Refused, SystemAPI
from contexture.server.application import compile_parts

from oc_app.bootstrap.services import OneCreatorChannels
from oc_app.capabilities.memory import ProjectMemoryRole


async def check() -> None:
    with tempfile.TemporaryDirectory(prefix="oc-app-memory-unit-domain-") as directory:
        api = SystemAPI(compile_parts(name="memory-unit-domain", roots=(ProjectMemoryRole,),
            channels=OneCreatorChannels(storage_root=Path(directory), principal="runner-a",
                                       allowed_projects=("alpha",))).disclosure)
        opened = await api.invoke("memory/unit-open", {"project": "alpha", "unit": "wi_123-demo"})
        assert opened["ref"] == "work://alpha/wi_123-demo"
        written = await api.invoke("memory/doc-write", {"ref": "work://alpha/wi_123-demo/context/plan.md", "body": "# Plan"})
        assert written["owner"] == "runner-a" and written["tier"] == 1
        try:
            await api.invoke_read_only("memory/doc-write", {"ref": "work://alpha/wi_123-demo/context/plan.md", "body": "no"})
        except Refused:
            pass
        else:
            raise AssertionError("read-only gateway accepted work-unit memory write")


def main() -> int:
    asyncio.run(check())
    print("oc_app Memory work units: Contexture controllers use host-derived identity")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
