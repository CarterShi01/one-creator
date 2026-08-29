"""The old Infra Procedure model is replaced by an owner-local Contexture Skill."""

import asyncio

from contexture.core.model.system_api import SystemAPI
from contexture.server import compile_application

from oc_app.bootstrap.application import app


async def check() -> None:
    api = SystemAPI(compile_application(app).disclosure)
    gateway = await api.open("external/gateway")
    assert "external/gateway/onboard-http-mcp" in {
        card["ref"] for card in gateway["skills"]
    }
    procedure = await api.open("external/gateway/onboard-http-mcp")
    assert "owner-local" in procedure["instructions"]
    assert procedure["uses"][0]["ref"] == "external/gateway/agentgateway/status"


def main() -> int:
    asyncio.run(check())
    print("external gateway: onboard HTTP MCP procedure is a Contexture Skill")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
