"""Infra declaration query through Contexture binding."""

import asyncio

from contexture.core.model.system_api import SystemAPI
from contexture.server.application import compile_parts

from oc_app.bootstrap.services import OneCreatorChannels
from oc_app.capabilities.infra import InfraRole


async def check() -> None:
    api = SystemAPI(compile_parts(name="infra-domain", roots=(InfraRole,), channels=OneCreatorChannels()).disclosure)
    overview = await api.invoke_read_only("infra/query", {})
    assert overview["types"] and "findings" in overview
    procedure = overview["procedures"][0]
    diff = await api.invoke_read_only("infra/query", {"goal": procedure["name"], "subject": "selftest"})
    assert diff["procedure"] == procedure["name"]


def main() -> int:
    asyncio.run(check())
    print("oc_app Infra: declaration overview and procedure query controllers pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
