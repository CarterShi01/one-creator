#!/usr/bin/env python3
"""Runtime Host linking has a narrow founder/client HTTP management surface."""

from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace

from contexture import Principal

from hands.control.application.service import HandsActor, HandsApplication
from hands.control.domain import RuntimeBindingConflict, RuntimeProviderUnavailable
from oc_app.http_api.routes import HANDS_CONTROL_ROUTES
from oc_app.http_api.routing import ModuleRouteHttpApplication
from oc_app.modules.account.application.service import AccountApplication, client_credential_label
from oc_app.platform.http import CredentialKindAuthenticator
from oc_app.platform.invocation import caller_from_current_principal


class TokenAuth:
    async def __call__(self, request):
        token = request.headers.get("authorization", "").removeprefix("Bearer ")
        values = {
            "client-owner": Principal(
                subject="owner", scopes={"oc:founder"},
                claims={"credential_kind": "client", "founder": True,
                        "permissions": ["runtime.infrastructure"]},
            ),
            "client-member": Principal(
                subject="member", claims={"credential_kind": "client",
                                           "permissions": ["runtime.infrastructure"]},
            ),
            "client-no-permission": Principal(
                subject="member", claims={"credential_kind": "client", "permissions": []},
            ),
            "bootstrap-owner": Principal(
                subject="owner", scopes={"oc:founder"},
                claims={"credential_kind": "bootstrap", "founder": True},
            ),
        }
        return values.get(token)


class HandsApi:
    def link_host(self, provider_host_ref: str, machine_ref: str,
                  expected_revision: int | None = None):
        actor = caller_from_current_principal()
        if "runtime.infrastructure" not in actor.permissions:
            raise PermissionError("permission_required:runtime.infrastructure")
        return {"created": True, "link": {
            "provider_host_ref": provider_host_ref,
            "machine_ref": machine_ref,
            "paired_by": actor.ref,
            "revision": expected_revision or 1,
        }}


async def request(token: str, *, hands_api=None, machine_ref="machine://core-host",
                  expected_revision=None, catalog=False) -> tuple[int, dict]:
    app = ModuleRouteHttpApplication(
        CredentialKindAuthenticator(
            TokenAuth(), denied=frozenset({"bootstrap"}),
        ),
        SimpleNamespace(hands_api=hands_api if hands_api is not None else HandsApi()),
        HANDS_CONTROL_ROUTES,
    )
    body = json.dumps({
        "provider_host_ref": "host_explicit_1",
        "machine_ref": machine_ref,
        **({"expected_revision": expected_revision} if expected_revision is not None else {}),
    }).encode()
    messages = iter(({"type": "http.request", "body": body, "more_body": False},))
    sent: list[dict] = []
    scope = {
        "type": "http", "method": "GET" if catalog else "POST",
        "path": "/v1/hands/agent-adapters" if catalog else "/v1/hands/host-links",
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


def check_enrolled_machine_links() -> None:
    """Exercise the real Hands boundary with Account's live owner-enrollment policy."""
    rows = {
        "owner": [
            {"kind": "client", "machine_ref": "machine://desktop"},
            {"kind": "client", "machine_ref": "machine://revoked", "revoked": True},
            {"kind": "client", "machine_ref": "machine://expired",
             "expires_at": "2000-01-01T00:00:00Z"},
            {"kind": "hand", "machine_ref": "machine://hand-only"},
            {"kind": "client", "label": client_credential_label("machine://legacy")},
        ],
        "member": [{"kind": "client", "machine_ref": "machine://member-desktop"}],
    }
    account = AccountApplication(
        accounts=None, project_api=None, actor=None, session_tokens=None,
        device_authorizations=None,
        credentials=SimpleNamespace(list_for_owner=lambda owner: rows.get(owner, [])),
    )

    class Repository:
        def __init__(self):
            self.links = {}

        def host_link(self, owner, provider, host):
            return self.links.get((owner, provider, host))

        def put_host_link(self, link):
            self.links[(link.owner_ref, link.provider, link.provider_host_ref)] = link

        def update_host_link(self, link, *, expected_revision):
            current = self.host_link(link.owner_ref, link.provider, link.provider_host_ref)
            if current.revision != expected_revision:
                raise RuntimeBindingConflict("revision mismatch")
            self.put_host_link(link)

    class Provider:
        name = "omnigent"

        def __init__(self):
            self.calls = 0
            self.unavailable = False

        def get_host(self, ref):
            self.calls += 1
            if self.unavailable:
                raise RuntimeProviderUnavailable("fixture provider unavailable")
            return SimpleNamespace(ref=ref)

    def actor():
        caller = caller_from_current_principal()
        return HandsActor(principal_id=caller.principal_id, permissions=caller.permissions)

    provider, repository = Provider(), Repository()
    api = HandsApplication(
        provider, actor=actor, repository=repository,
        machine_exists=lambda ref: ref == "machine://core-host",
        machine_enrolled=account.machine_enrolled,
    )
    status, body = asyncio.run(request("client-owner", hands_api=api, machine_ref="machine://desktop"))
    assert status == 200 and body["created"] and body["link"]["owner_ref"] == "principal://owner"
    status, body = asyncio.run(request("client-owner", hands_api=api, machine_ref="machine://desktop"))
    assert status == 200 and not body["created"] and body["link"]["revision"] == 1

    for machine in ("member-desktop", "revoked", "expired", "hand-only", "unknown"):
        calls = provider.calls
        status, body = asyncio.run(request("client-owner", hands_api=api, machine_ref=f"machine://{machine}"))
        assert status == 422 and "owner-enrolled" in body["error"], (machine, status, body)
        assert provider.calls == calls, "inadmissible machines reached the provider"
    calls = provider.calls
    status, _ = asyncio.run(request("client-member", hands_api=api, machine_ref="machine://desktop"))
    assert status == 422 and provider.calls == calls, "cross-owner Machine was accepted"

    status, body = asyncio.run(request("client-member", hands_api=api, machine_ref="machine://member-desktop"))
    assert status == 200 and body["link"]["owner_ref"] == "principal://member"
    # Existing declaration-based infrastructure remains supported; changing
    # the Machine still requires the current link revision.
    status, _ = asyncio.run(request("client-owner", hands_api=api, machine_ref="machine://core-host"))
    assert status != 200
    status, body = asyncio.run(request("client-owner", hands_api=api,
                                     machine_ref="machine://core-host", expected_revision=1))
    assert status == 200 and body["repaired"] and body["link"]["revision"] == 2
    status, body = asyncio.run(request("client-owner", hands_api=api,
                                     machine_ref="machine://legacy", expected_revision=2))
    assert status == 200 and body["link"]["revision"] == 3

    provider.unavailable = True
    calls = provider.calls
    status, catalog = asyncio.run(request("client-owner", hands_api=api, catalog=True))
    assert status == 200 and catalog["schema"] == "oc.agent-adapters/1"
    assert any(row["agent"] == "copilot" for row in catalog["adapters"])
    assert provider.calls == calls, "static catalog depends on live Provider availability"
    for token, expected in (("client-no-permission", 403), ("bootstrap-owner", 401)):
        status, _ = asyncio.run(request(token, hands_api=api, catalog=True))
        assert status == expected, (token, status)
    status, _ = asyncio.run(request("client-owner", hands_api=api, machine_ref="machine://legacy"))
    assert status == 503, "enrollment bypassed provider verification"
    status, _ = asyncio.run(request("bootstrap-owner", hands_api=api, machine_ref="machine://desktop"))
    assert status == 401
    assert repository.host_link("principal://owner", "omnigent", "host_explicit_1").revision == 3


def main() -> int:
    status, body = asyncio.run(request("client-owner"))
    assert status == 200 and body["link"]["paired_by"] == "principal://owner"
    status, body = asyncio.run(request("client-member"))
    assert status == 200 and body["link"]["paired_by"] == "principal://member"
    for token in ("bootstrap-owner",):
        status, body = asyncio.run(request(token))
        assert status == 401 and body["error"] == "unauthorized"
    check_enrolled_machine_links()
    print("runtime Host HTTP: owner enrollment, declaration, revocation, expiry, CAS and provider gates pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
