"""Substrate runbooks stay owner-local; OC exposes no External product bucket."""

import asyncio
import os
import tempfile
from unittest.mock import patch

from contexture.core.model.system_api import SystemAPI
from contexture.server import compile_application

from oc_app.bootstrap.application import app
from pathlib import Path


async def check() -> None:
    with tempfile.TemporaryDirectory(prefix="oc-infra-procedures-") as directory, \
            patch.dict(os.environ, {"OC_STORAGE_ROOT": directory}):
        api = SystemAPI(compile_application(app).disclosure)
    discovered = await api.discover()
    assert "external" not in {card["ref"] for card in discovered["roles"]}
    infrastructure = await api.open("infrastructure")
    assert "infrastructure/machines" in {card["ref"] for card in infrastructure["roles"]}
    runbook = Path("substrate/tool_access/gateway/README.md").read_text(encoding="utf-8")
    assert "gateway" in runbook.lower()


def main() -> int:
    asyncio.run(check())
    print("Substrate procedures: owner-local gateway runbook and no External facade pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
