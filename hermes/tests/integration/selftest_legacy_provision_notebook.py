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

from hermes.compat.ops.provision_notebook import provision  # noqa: E402
from unittest import mock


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
        before = env_file.read_bytes()
        for target in (env_file, env_file.parent / "missing.env"):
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
        assert list(env_file.parent.iterdir()) == [env_file]
    print("Notebook deployment provisioning: fail-closed, no reads/writes/secrets PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
