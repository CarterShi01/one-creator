#!/usr/bin/env python3
"""Offline contract for idempotent, redacted Notebook deployment provisioning."""

from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ops.deploy.provision_notebook import SELECTORS, _values, provision  # noqa: E402


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="oc-notebook-provision-") as raw:
        env_file = Path(raw) / ".env"
        env_file.write_text(
            "OC_STORAGE_ROOT=/srv/oc/storage\n"
            "OC_CRON_MODEL_API_KEY=shared-model-key\n"
            "OC_CRON_MODEL=tc-code\n"
            "OC_TEAM_UID=1001\nOC_TEAM_GID=1002\n"
            "OC_APP_TOKENS_JSON={}\n",
            encoding="utf-8",
        )
        generated = iter(("hermes-key", "notebook-token"))
        result = provision(env_file, secret_factory=lambda: next(generated))
        values = _values(env_file.read_text(encoding="utf-8").splitlines())
        assert result["model_key_reused"]
        assert values["OC_NOTEBOOK_MODEL_API_KEY"] == "shared-model-key"
        assert values["OC_NOTEBOOK_HERMES_STATE_ROOT"] == "/srv/oc/storage/providers/hermes-notebook"
        assert values["OC_NOTEBOOK_HERMES_UID"] == "1001"
        assert values["OC_NOTEBOOK_HERMES_GID"] == "1002"
        entry = json.loads(values["OC_APP_TOKENS_JSON"])["notebook-token"]
        assert entry["claims"]["contexture_select"] == SELECTORS
        provision(env_file, secret_factory=lambda: "must-not-rotate")
        repeated = _values(env_file.read_text(encoding="utf-8").splitlines())
        assert repeated["OC_NOTEBOOK_HERMES_KEY"] == "hermes-key"
        assert repeated["OC_NOTEBOOK_TOKEN"] == "notebook-token"
    print("Notebook deployment provisioning: idempotent model reuse and token ceiling PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
