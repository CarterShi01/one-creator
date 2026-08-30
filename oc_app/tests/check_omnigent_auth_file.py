"""Contract checks for the owner-only Omnigent OAuth auth-file seam."""

from __future__ import annotations

import os
from pathlib import Path
import sys
import tempfile
from types import ModuleType, SimpleNamespace

from hands.control.domain import RuntimeProviderUnavailable
from hands.providers.omnigent.provider import _token_from_environment


def check() -> None:
    original = {key: os.environ.get(key) for key in (
        "OC_OMNIGENT_API_TOKEN", "OC_OMNIGENT_API_TOKEN_FILE",
        "OC_OMNIGENT_AUTH_FILE",
    )}
    prior_module = sys.modules.get("omnigent")
    with tempfile.TemporaryDirectory(prefix="oc-omnigent-auth-") as directory:
        auth_file = Path(directory) / "auth_tokens.json"
        auth_file.write_text("{}", encoding="utf-8")
        auth_file.chmod(0o600)
        fake = SimpleNamespace(
            REFRESH_MIN_REMAINING_SECONDS=90,
            _token_file_path=lambda: Path("invalid"),
            load_token=lambda server, min_remaining_seconds: (
                "scoped-token" if server == "https://runtime.example.test"
                and min_remaining_seconds == 90 else None
            ),
            refresh_stored_token=lambda server: None,
        )
        package = ModuleType("omnigent")
        package.cli_auth = fake
        sys.modules["omnigent"] = package
        try:
            os.environ.pop("OC_OMNIGENT_API_TOKEN", None)
            os.environ.pop("OC_OMNIGENT_API_TOKEN_FILE", None)
            os.environ["OC_OMNIGENT_AUTH_FILE"] = str(auth_file)
            assert _token_from_environment("https://runtime.example.test") == "scoped-token"
            assert fake._token_file_path() == auth_file.resolve()

            auth_file.chmod(0o644)
            try:
                _token_from_environment("https://runtime.example.test")
            except RuntimeProviderUnavailable as error:
                assert "mode 600" in str(error)
            else:
                raise AssertionError("world-readable Omnigent auth file was accepted")

            auth_file.chmod(0o600)
            os.environ["OC_OMNIGENT_API_TOKEN"] = "second-source"
            try:
                _token_from_environment("https://runtime.example.test")
            except RuntimeProviderUnavailable as error:
                assert "only one" in str(error)
            else:
                raise AssertionError("multiple Omnigent credential sources were accepted")
        finally:
            if prior_module is None:
                sys.modules.pop("omnigent", None)
            else:
                sys.modules["omnigent"] = prior_module
            for key, value in original.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value


def main() -> int:
    check()
    print("Omnigent auth file: owner-only source selection and official path pinning pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
