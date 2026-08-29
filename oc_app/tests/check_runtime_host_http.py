#!/usr/bin/env python3
"""Runtime Host linking has a narrow founder/client HTTP management surface."""

from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace

from contexture import Principal

from oc_app.http_api.routes import RUNTIME_CONTROL_ROUTES
from oc_app.http_api.routing import ModuleRouteHttpApplication
from oc_app.platform.http import CredentialKindAuthenticator
from oc_app.platform.invocation import caller_from_current_principal


class TokenAuth:
    async def __call__(self, request):
        token = request.headers.get("authorization", "").removeprefix("Bearer ")
        values = {
            "client-owner": Principal(
                subject="owner", scopes={"oc:founder"},
                claims={"credential_kind": "client", "founder": True},
            ),
            "client-member": Principal(
                subject="member", claims={"credential_kind": "client"},
            ),
            "activity-owner": Principal(
                subject="owner", scopes={"oc:founder"},
                claims={"credential_kind": "activity", "founder": True},
            ),
            "runner-owner": Principal(
                subject="owner", scopes={"oc:founder"},
                claims={"credential_kind": "runner", "founder": True},
            ),
        }
        return values.get(token)


class RuntimeApi:
    def link_host(self, provider_host_ref: str, machine_ref: str,
                  expected_revision: int | None = None):
        actor = caller_from_current_principal()
        if not actor.founder:
            raise PermissionError("runtime Host links require founder scope")
        return {"created": True, "link": {
            "provider_host_ref": provider_host_ref,
            "machine_ref": machine_ref,
            "paired_by": actor.ref,
            "revision": expected_revision or 1,
        }}


async def request(token: str) -> tuple[int, dict]:
    app = ModuleRouteHttpApplication(
        CredentialKindAuthenticator(
            TokenAuth(), denied=frozenset({"activity", "runner", "bootstrap"}),
        ),
        SimpleNamespace(runtime_api=RuntimeApi()),
        RUNTIME_CONTROL_ROUTES,
    )
    body = json.dumps({
        "provider_host_ref": "host_explicit_1",
        "machine_ref": "machine://core-host",
    }).encode()
    messages = iter(({"type": "http.request", "body": body, "more_body": False},))
    sent: list[dict] = []
    scope = {
        "type": "http", "method": "POST", "path": "/v1/runtime/host-links",
        "headers": [(b"authorization", f"Bearer {token}".encode())],
        "query_string": b"",
    }
    handled = await app.try_handle(
        scope,
        lambda: asyncio.sleep(0, result=next(messages)),
        lambda message: asyncio.sleep(0, result=sent.append(message)),
    )
    assert handled
    status = next(item["status"] for item in sent if item["type"] == "http.response.start")
    payload = json.loads(next(item["body"] for item in sent if item["type"] == "http.response.body"))
    return status, payload


def main() -> int:
    status, body = asyncio.run(request("client-owner"))
    assert status == 200 and body["link"]["paired_by"] == "principal://owner"
    status, body = asyncio.run(request("client-member"))
    assert status == 403 and body["error"] == "forbidden"
    for token in ("activity-owner", "runner-owner"):
        status, body = asyncio.run(request(token))
        assert status == 401 and body["error"] == "unauthorized"
    print("runtime Host HTTP: founder client accepted; member and machine credentials denied")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
