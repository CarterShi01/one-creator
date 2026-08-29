"""Native Architecture/Infra contracts after the legacy roots were retired.

The former differential oracle was the top-level ``architecture/`` and
``infra/`` packages.  Those roots have been removed, so this test pins the
public output invariants directly instead of keeping a dead implementation
alive merely to compare it.
"""

import asyncio

from contexture.core.model.system_api import SystemAPI
from contexture.server.application import compile_parts

from oc_app.bootstrap.services import OneCreatorChannels
from oc_app.capabilities.architecture import ArchitectureRole
from oc_app.capabilities.infra import InfraRole
from oc_app.modules.infra.adapters import MachineDeclarationRepository
from oc_app.modules.infra.application import InfraApplication


async def check() -> None:
    compiled = compile_parts(
        name="architecture-infra",
        roots=(ArchitectureRole, InfraRole),
        channels=OneCreatorChannels(),
    )
    api = SystemAPI(compiled.disclosure)
    found = await api.invoke_read_only("architecture/search", {"query": "infra", "kind": "role"})
    assert found["count"] == 1 and found["results"][0]["ref"] == "infra"
    inspected = await api.invoke_read_only("architecture/inspect", {"ref": "infra"})
    assert {row["ref"] for row in inspected["members"]} == {
        "infra/machines", "infra/host-substrate", "infra/connectivity", "infra/assurance",
    }

    repository = MachineDeclarationRepository()
    infra = InfraApplication(repository)
    machines = infra.machines()
    assert machines["count"] == 5
    assert all(row["ref"].startswith("machine://") for row in machines["machines"])


def main() -> int:
    asyncio.run(check())
    print("oc_app Architecture/Infra: native read contracts pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
