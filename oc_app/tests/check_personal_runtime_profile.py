"""Personal starts the core product without importing optional Agent runtimes."""

from __future__ import annotations

import asyncio
import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch


def _loaded(prefix: str) -> list[str]:
    return sorted(name for name in sys.modules if name == prefix or name.startswith(prefix + "."))


def main() -> int:
    environment = {
        "OC_RUNTIME_PROFILE": "personal",
        "OC_ACCOUNT_SESSION_SECRET": "personal-test-session-secret-32-bytes",
        "OC_TENANT_ID": "personal-test",
    }
    with patch.dict(os.environ, environment, clear=False):
        from oc_app.bootstrap import service as service_module
        from oc_app.bootstrap.optional_providers import OptionalProviderUnavailable
        from oc_app.bootstrap.runtime_profile import selected_runtime_profile
        from oc_app.bootstrap.services import ApplicationServices

        assert callable(service_module.build_service_host)

        assert selected_runtime_profile({}) == "operator"
        assert selected_runtime_profile({"OC_RUNTIME_PROFILE": "personal"}) == "personal"
        try:
            selected_runtime_profile({"OC_RUNTIME_PROFILE": "unknown"})
        except ValueError:
            pass
        else:
            raise AssertionError("unknown runtime profile was accepted")

        assert not _loaded("hermes")
        assert not _loaded("prefect")

        with tempfile.TemporaryDirectory(prefix="oc-personal-profile-") as directory:
            services = ApplicationServices(
                storage_root=Path(directory), principal="owner", founder=True,
            )
            assert services.runtime_profile == "personal"
            machines = services.infrastructure_api.machines()
            assert machines["count"] == 1
            assert machines["machines"][0]["ref"] == "machine://personal-instance"
            assert {
                row["name"] for row in services.operations_declarations.deployed_units()
            } == {
                "product-edge", "panel", "oc-app", "kanboard",
                "omnigent-postgres", "omnigent-server",
                "prefect-postgres", "prefect-server", "work-automation",
            }
            assert services.operations_declarations.validation_errors() == []
            assert services.operations_declarations.findings() == []
            assert services.hands_provider.capabilities().availability == "disabled"
            assert services.runtime_center_api.prefect_probe()["availability"] == "unavailable"
            assert not hasattr(services.team_ops_api, "collaborator")
            assert services.team_ops_api.executions.descriptors() == []
            assert "skill-hub" not in {
                row["id"] for row in services.team_ops_api.acquisition.sources.descriptors()
            }
            assert services.resident_api.registrations == ()
            assert not hasattr(services, "assistant_api")
            assert not hasattr(services, "notebook_assistant_api")
            result = asyncio.run(services.schedule_api.list_schedules())
            assert result["ok"] is False
            assert result["error"]["code"] == OptionalProviderUnavailable.code

        # Composition—not only container selection—must keep these SDKs out of
        # Personal startup. This remains meaningful even when a developer has
        # the optional packages installed for operator tests.
        assert not _loaded("hermes"), _loaded("hermes")
        assert not _loaded("prefect"), _loaded("prefect")

    print("Personal runtime: core composition excludes optional Agent and orchestrator SDKs")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
