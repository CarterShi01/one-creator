"""Production compositions admit owner-enrolled Machines for any declared Agent."""
from __future__ import annotations

import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

from automation.runtime import build_automation_control_application
from hands.control.domain import RuntimeHostLink
from oc_app.bootstrap.services import ApplicationServices


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="oc-adapter-admission-") as tmp:
        services = ApplicationServices(storage_root=Path(tmp), principal="owner", founder=True)
        services.storage_runtime.initialize()
        rows = {"owner": [{"kind": "client", "machine_ref": "machine://sdk-test"}]}
        with patch.object(services.account_api.credentials, "list_for_owner",
                          side_effect=lambda owner: rows.get(owner, [])):
            control = services.automation_control_api
            assert control.machine_exists("machine://sdk-test")
            assert not control.machine_exists("machine://unknown")
            runner = control.create_runner(
                runner_ref="sdk-test", name="SDK test", machine_ref="machine://sdk-test",
                hand="copilot", agent_ref="agent://copilot-test", status="disabled",
            )["runner"]
            assert runner["hand"] == "copilot" and runner["status"] == "disabled"
            rows["owner"][0]["revoked"] = True
            assert not control.machine_exists("machine://sdk-test")
            rows["owner"][0].pop("revoked")
            rows["owner"][0]["expires_at"] = "2000-01-01T00:00:00Z"
            assert not control.machine_exists("machine://sdk-test")
            rows["owner"] = []
            rows["other"] = [{"kind": "client", "machine_ref": "machine://sdk-test"}]
            assert not control.machine_exists("machine://sdk-test")

        worker = build_automation_control_application(
            storage_root=Path(tmp), provider=SimpleNamespace(list_agents=lambda: []),
        )
        with patch.dict(os.environ, {"OC_AUTOMATION_RUNTIME_OWNER": "owner"}):
            assert not worker.machine_exists("machine://sdk-worker")
            # The worker has no human credential. An explicit, unambiguous
            # owner Host link is the existing delegation boundary.
            from hands.control.adapters import ObjectDbHandsRepository
            links = ObjectDbHandsRepository(factory=services.relational)
            links.put_host_link(RuntimeHostLink(
                owner_ref="principal://owner", provider_host_ref="host-sdk-test",
                machine_ref="machine://sdk-worker", paired_by="principal://owner",
                created_at="2026-10-22T00:00:00Z",
            ))
            assert worker.machine_exists("machine://sdk-worker")
            assert worker.project_workspaces.machine_exists("machine://sdk-worker")
        with patch.dict(os.environ, {"OC_AUTOMATION_RUNTIME_OWNER": "other"}):
            assert not worker.machine_exists("machine://sdk-worker")
    print("Agent adapter admission: owner enrollment, revocation, expiry and worker delegation pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())