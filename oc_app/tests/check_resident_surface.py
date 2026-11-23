"""Agent reports (ex Resident) are a stable, progressively disclosed surface under automation/reports."""

from __future__ import annotations

import asyncio
import os
import tempfile

from contexture.core.model.system_api import SystemAPI
from contexture.server.application import compile_application

from oc_app.app import app


ROOT = "automation/reports"
EXPECTED = {
    f"{ROOT}/manifest",
    f"{ROOT}/providers/list", f"{ROOT}/providers/get", f"{ROOT}/providers/report-observation",
    f"{ROOT}/definitions/list", f"{ROOT}/definitions/get", f"{ROOT}/definitions/report",
    f"{ROOT}/runs/list", f"{ROOT}/runs/get", f"{ROOT}/runs/get-output", f"{ROOT}/runs/report",
}


async def check() -> None:
    with tempfile.TemporaryDirectory(prefix="oc-resident-surface-") as directory:
        previous_root = os.environ.get("OC_STORAGE_ROOT")
        previous_authorization = os.environ.get("OC_AUTHORIZATION_ENFORCED")
        os.environ["OC_STORAGE_ROOT"] = directory
        os.environ["OC_AUTHORIZATION_ENFORCED"] = "1"
        try:
            from oc_app.bootstrap.storage import storage_runtime
            storage_runtime().initialize()
            compiled = compile_application(app)
            api = SystemAPI(compiled.disclosure)
            refs = {
                ref for ref, node in compiled.index.walk()
                if ref.startswith(ROOT + "/") and node.kind == "tool"
            }
            assert refs == EXPECTED
            assert not any(ref == "resident" or ref.startswith("resident/")
                           for ref, _ in compiled.index.walk())

            root = await api.open(ROOT)
            assert {item["ref"] for item in root["roles"]} == {
                f"{ROOT}/providers", f"{ROOT}/definitions", f"{ROOT}/runs",
            }
            assert {item["ref"] for item in root["tools"]} == {f"{ROOT}/manifest"}
            assert f"{ROOT}/definitions/create" not in str(root)

            providers = await api.open(f"{ROOT}/providers")
            assert {item["ref"] for item in providers["tools"]} == {
                f"{ROOT}/providers/list", f"{ROOT}/providers/get",
                f"{ROOT}/providers/report-observation",
            }
            definitions = await api.open(f"{ROOT}/definitions")
            assert {item["ref"] for item in definitions["tools"]} == {
                ref for ref in EXPECTED if ref.startswith(f"{ROOT}/definitions/")
            }

            # The Resource URI predates the move and stays; it now opens the new path.
            resources = compiled.resources
            manifest = next(item for item in resources if item.uri == "resident://manifest")
            assert manifest.opens == f"{ROOT}/manifest"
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
    print("automation/reports Contexture surface: fixed tree, disclosure, and manifest resource pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
