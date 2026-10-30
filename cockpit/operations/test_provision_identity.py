from __future__ import annotations

import tempfile
from pathlib import Path

from provision_identity import provision


SECRET = "assertion-secret-with-at-least-thirty-two-bytes"


def check() -> None:
    with tempfile.TemporaryDirectory() as directory:
        env_file = Path(directory) / ".env"
        env_file.write_text("EXISTING=kept\nWORKOS_API_KEY=old\n", encoding="utf-8")
        env_file.chmod(0o600)
        payload = {
            "OC_IDENTITY_PROVIDER": "workos",
            "OC_IDENTITY_ISSUER": "https://api.workos.com/",
            "OC_IDENTITY_ASSERTION_SECRET": SECRET,
            "WORKOS_CLIENT_ID": "client_fixture",
            "WORKOS_API_KEY": "sk_fixture",
            "WORKOS_REDIRECT_URI": "https://oc.example/api/auth/callback",
            "WORKOS_LOGOUT_RETURN_URI": "https://oc.example/",
        }
        result = provision(env_file, payload)
        content = env_file.read_text(encoding="utf-8")
        assert result["secret_values_returned"] is False
        assert "EXISTING=kept" in content and "WORKOS_API_KEY=sk_fixture" in content
        assert env_file.stat().st_mode & 0o777 == 0o600

        account = Path(directory) / "account.env"
        account.write_text("EXISTING=kept\n", encoding="utf-8")
        provision(account, {
            "OC_IDENTITY_ISSUER": "https://api.workos.com/",
            "OC_IDENTITY_ASSERTION_SECRET": SECRET,
        }, account_only=True)
        assert "WORKOS_API_KEY" not in account.read_text(encoding="utf-8")


if __name__ == "__main__":
    check()
    print("identity provisioning: atomic secret-safe update passes")
