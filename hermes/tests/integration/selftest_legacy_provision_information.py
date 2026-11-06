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

from hermes.compat.ops.provision_information import provision  # noqa: E402
from unittest import mock
from hermes.compat.ops.provision_notebook import _values  # noqa: E402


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
        before = env_file.read_bytes()
        for target in (env_file, base / "missing.env"):
            secret = mock.Mock(side_effect=AssertionError("must not mint credentials"))
            with mock.patch.object(Path, "read_text", side_effect=AssertionError("must not read env")):
                try:
                    provision(target, secret_factory=secret)
                except RuntimeError as error:
                    assert "Legacy provisioning disabled" in str(error)
                else:
                    raise AssertionError("legacy provisioning accepted")
            secret.assert_not_called()
        assert env_file.read_bytes() == before
        assert list(base.iterdir()) == [env_file]
    print("Information deployment provisioning: fail-closed, no reads/writes/secrets PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
