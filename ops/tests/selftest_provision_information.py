#!/usr/bin/env python3
"""Offline contract for idempotent, redacted Information provisioning."""

from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import tempfile

import yaml


ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ops.deploy.provision_information import SELECTORS, provision  # noqa: E402
from ops.deploy.provision_notebook import _values  # noqa: E402


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="oc-information-provision-") as raw:
        base = Path(raw)
        env_file = base / ".env"
        env_file.write_text(
            f"OC_STORAGE_ROOT={base / 'storage'}\n"
            "OC_CRON_MODEL_API_KEY=shared-model-key\n"
            "OC_CRON_MODEL=tc-code\n"
            "UID=1001\nGID=1002\n"
            "OC_APP_TOKENS_JSON={}\n",
            encoding="utf-8",
        )
        generated = iter(("hermes-key", "information-token"))
        result = provision(env_file, secret_factory=lambda: next(generated))
        values = _values(env_file.read_text(encoding="utf-8").splitlines())
        assert result["model_key_reused"]
        assert values["OC_INFORMATION_STATE_ROOT"] == os.fspath(base / "storage/providers/hermes-information")
        entry = json.loads(values["OC_APP_TOKENS_JSON"])["information-token"]
        assert entry["claims"]["permissions"] == ["information.manage"]
        assert entry["claims"]["contexture_select"] == SELECTORS
        home = Path(values["OC_INFORMATION_STATE_ROOT"]) / "home"
        config = yaml.safe_load((home / "config.yaml").read_text(encoding="utf-8"))
        assert config["model"]["default"] == "tc-code"
        assert (home / ".env").stat().st_mode & 0o777 == 0o600
        feeds = base / "storage/providers/rsshub-poller/feeds.yaml"
        assert feeds.read_text(encoding="utf-8") == "feeds: []\n"
        provision(env_file, secret_factory=lambda: "must-not-rotate")
        repeated = _values(env_file.read_text(encoding="utf-8").splitlines())
        assert repeated["OC_INFORMATION_HERMES_KEY"] == "hermes-key"
        assert repeated["OC_INFORMATION_TOKEN"] == "information-token"
    print("Information deployment provisioning: isolated Home and scoped token PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
