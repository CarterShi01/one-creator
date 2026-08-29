"""Architecture admission requires its own credential kind and scope."""

from __future__ import annotations

import asyncio

from contexture import Principal
from contexture.server import Auth, ContextureOptions

from oc_app.hosts.architecture.service import build_architecture_host


class Verifier:
    def __init__(self, values):
        self.values = values

    async def verify(self, token: str):
        return self.values.get(token)


def _scope(token: str | None = None) -> dict:
    return {
        "headers": [] if token is None else [
            (b"authorization", ("Bearer " + token).encode())
        ]
    }


async def check() -> None:
    values = {
        "architecture": Principal(
            subject="owner", scopes=frozenset({"oc:architecture"}),
            claims={"credential_kind": "architecture"},
        ),
        "hand": Principal(
            subject="owner", scopes=frozenset({"oc:mcp"}),
            claims={"credential_kind": "hand"},
        ),
        "wrong-scope": Principal(
            subject="owner", scopes=frozenset(),
            claims={"credential_kind": "architecture"},
        ),
    }
    for kind in ("runner", "activity", "client", "bootstrap", "account_session"):
        values[kind] = Principal(subject="owner", claims={"credential_kind": kind})
    auth = Auth(
        verifier=Verifier(values), issuer="https://issuer.example",
        resource="https://oc.example/architecture/mcp",
    )
    host = build_architecture_host(ContextureOptions(
        transport="streamable-http", host="127.0.0.1", port=8933,
        path="/architecture/mcp", auth=auth,
    ))
    assert await host._admit(_scope("architecture")) is None
    for token in ("hand", "wrong-scope", "runner", "activity", "client",
                  "bootstrap", "account_session"):
        status, _ = await host._admit(_scope(token))
        assert status == 403, token
    for token in (None, "invalid"):
        status, _ = await host._admit(_scope(token))
        assert status == 401


def main() -> int:
    asyncio.run(check())
    print("oc_app Architecture auth: dedicated kind/scope and cross-token denials pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
