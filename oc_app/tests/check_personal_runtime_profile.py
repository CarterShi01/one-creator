"""Personal starts the core product without importing optional Agent runtimes."""

from __future__ import annotations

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
            # Machine and deployed-unit declarations were retired: OC tracks no
            # infrastructure of its own.
            assert not hasattr(services, "infrastructure_api")
            # The retired machine-operations declarations are gone; the name now
            # belongs to the change-report owner and nothing else.
            assert type(services.operations_api).__name__ == "ChangeOperations"
            assert not hasattr(services, "hands_provider")
            assert not hasattr(services, "runtime_center_api")
            assert not hasattr(services, "team_ops_api")
            assert services.resident_api.registrations == ()
            assert not hasattr(services, "assistant_api")
            assert not hasattr(services, "notebook_assistant_api")
            assert not hasattr(services, "notebook_api")
            # OC schedules nothing: there is no Schedule service at all.
            assert not hasattr(services, "schedule_api")

        # Composition—not only container selection—must keep these SDKs out of
        # Personal startup. This remains meaningful even when a developer has
        # the optional packages installed for operator tests.
        assert not _loaded("hermes"), _loaded("hermes")
        assert not _loaded("prefect"), _loaded("prefect")

    print("Personal runtime: core composition excludes optional Agent and orchestrator SDKs")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
