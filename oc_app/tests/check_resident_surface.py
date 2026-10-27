"""Resident is a stable, progressively disclosed Contexture surface."""

from __future__ import annotations

import asyncio
import os
import tempfile

from contexture.core.model.system_api import SystemAPI
from contexture.server.application import compile_application

from oc_app.app import app


EXPECTED = {
    "resident/manifest",
    "resident/providers/list", "resident/providers/get", "resident/providers/report-observation",
    "resident/automations/definitions/list", "resident/automations/definitions/get",
    "resident/automations/definitions/validate", "resident/automations/definitions/create",
    "resident/automations/definitions/update", "resident/automations/definitions/pause",
    "resident/automations/definitions/resume", "resident/automations/definitions/delete",
    "resident/automations/definitions/report",
    "resident/automations/runs/list", "resident/automations/runs/get",
    "resident/automations/runs/get-output", "resident/automations/runs/start",
    "resident/automations/runs/report",
    "resident/connections/list", "resident/connections/get",
    "resident/connections/report-observation",
}


async def check() -> None:
    with tempfile.TemporaryDirectory(prefix="oc-resident-surface-") as directory:
        previous_root = os.environ.get("OC_STORAGE_ROOT")
        previous_authorization = os.environ.get("OC_AUTHORIZATION_ENFORCED")
        os.environ["OC_STORAGE_ROOT"] = directory
        os.environ["OC_AUTHORIZATION_ENFORCED"] = "0"
        try:
            from oc_app.bootstrap.storage import storage_runtime
            storage_runtime().initialize()
            compiled = compile_application(app)
            api = SystemAPI(compiled.disclosure)
            refs = {
                ref for ref, node in compiled.index.walk()
                if ref.startswith("resident/") and node.kind == "tool"
            }
            assert refs == EXPECTED

            root = await api.open("resident")
            assert {item["ref"] for item in root["roles"]} == {
                "resident/providers", "resident/automations", "resident/connections",
            }
            assert {item["ref"] for item in root["tools"]} == {"resident/manifest"}
            assert "resident/automations/definitions/create" not in str(root)

            providers = await api.open("resident/providers")
            assert {item["ref"] for item in providers["tools"]} == {
                "resident/providers/list", "resident/providers/get",
                "resident/providers/report-observation",
            }
            definitions = await api.open("resident/automations/definitions")
            assert {item["ref"] for item in definitions["tools"]} == {
                ref for ref in EXPECTED if ref.startswith("resident/automations/definitions/")
            }

            resources = compiled.resources
            manifest = next(item for item in resources if item.uri == "resident://manifest")
            assert manifest.opens == "resident/manifest"
        finally:
            if previous_root is None:
                os.environ.pop("OC_STORAGE_ROOT", None)
            else:
                os.environ["OC_STORAGE_ROOT"] = previous_root
            if previous_authorization is None:
                os.environ.pop("OC_AUTHORIZATION_ENFORCED", None)
            else:
                os.environ["OC_AUTHORIZATION_ENFORCED"] = previous_authorization


def main() -> int:
    asyncio.run(check())
    print("Resident Contexture surface: fixed tree, disclosure, and manifest resource pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
