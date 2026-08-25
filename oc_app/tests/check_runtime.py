"""OC App's native Contexture runtime must be explicit and safe by default."""

from __future__ import annotations

import os
import asyncio
from unittest.mock import patch

from contexture import Principal
from contexture.server import ServeError

from oc_app.bootstrap.authentication import EnvironmentTokenVerifier
from oc_app.hosts.service.main import options_from_environment


class Verifier:
    async def verify(self, token: str) -> Principal | None:
        return Principal(subject="runtime-test") if token == "ok" else None


def check() -> None:
    with patch.dict(os.environ, {"OC_APP_HOST": "127.0.0.1", "OC_APP_PORT": "8932"}, clear=True):
        options = options_from_environment()
        assert options.auth is None and not options.allow_anonymous

    with patch.dict(os.environ, {"OC_APP_HOST": "0.0.0.0"}, clear=True):
        try:
            options_from_environment()
        except ServeError:
            pass
        else:
            raise AssertionError("public OC App listener started without explicit authentication")

    with patch.dict(os.environ, {
        "OC_APP_HOST": "0.0.0.0",
        "OC_APP_TOKEN_VERIFIER": "oc_app.tests.check_runtime:Verifier",
        "OC_APP_AUTH_ISSUER": "https://issuer.example.test",
        "OC_APP_AUTH_RESOURCE": "https://oc.example.test/mcp",
        "OC_APP_ALLOWED_ORIGINS": "https://oc.example.test",
    }, clear=True):
        options = options_from_environment()
        assert options.auth is not None

    with patch.dict(os.environ, {"OC_APP_TOKENS_JSON": '{"good":{"subject":"founder","scopes":["founder"],"claims":{"projects":["alpha"]}}}'}, clear=True):
        verifier = EnvironmentTokenVerifier()
        principal = asyncio.run(verifier.verify("good"))
        assert principal is not None and principal.subject == "founder"
        assert "founder" in principal.scopes and principal.claims["projects"] == ["alpha"]
        assert asyncio.run(verifier.verify("unknown")) is None


def main() -> int:
    check()
    print("oc_app runtime: Contexture transport and authentication are explicit")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
