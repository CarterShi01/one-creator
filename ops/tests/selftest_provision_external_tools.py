#!/usr/bin/env python3
"""External-tool credential provisioning keeps values private and idempotent."""

from __future__ import annotations

from pathlib import Path
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ops.deploy.provision_external_tools import provision  # noqa: E402


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="oc-external-tools-env-") as raw:
        env_file = Path(raw) / ".env"
        env_file.write_text("OC_STORAGE_ROOT=/srv/oc\n", encoding="utf-8")
        env_file.chmod(0o600)

        first = provision(
            env_file,
            cointent_token="cointent-token-0123456789",
            secret_factory=lambda: "gateway-token-0123456789",
        )
        assert first["gateway_token_created"] is True
        assert env_file.stat().st_mode & 0o777 == 0o600
        payload = env_file.read_text(encoding="utf-8")
        assert payload.count("OC_GATEWAY_TOKEN=") == 1
        assert payload.count("COINTENT_MCP_TOKEN=") == 1

        second = provision(
            env_file,
            cointent_token="rotated-cointent-token-0123456789",
            secret_factory=lambda: "must-not-replace-existing-token",
        )
        assert second["gateway_token_created"] is False
        payload = env_file.read_text(encoding="utf-8")
        assert "gateway-token-0123456789" in payload
        assert "must-not-replace-existing-token" not in payload
        assert "rotated-cointent-token-0123456789" in payload

    print("external tool credential provisioning: private, idempotent, rotation-safe")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
