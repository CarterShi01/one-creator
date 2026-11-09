"""HTTP adapter for the Omnigent OIDC provider."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from oc_app.platform.http import BearerAuthenticator, web_request
from oc_app.platform.http.authentication import cookie_value, request_credential
from oc_app.platform.http.internal import Handler, internal_request

from .provider import OidcProvider, OidcProviderOptions, OidcResponse

WORKBENCH_START = "/v1/workbench/auth/start"
_MAX_FORM = 16 * 1024


@dataclass(slots=True)
class OidcHttpApplication:
    authenticate: BearerAuthenticator
    provider: OidcProvider | None
    handle: Handler | None = None

    def owns(self, path: str) -> bool:
        if path == WORKBENCH_START:
            return True
        return self.provider is not None and path in self.provider.paths

    async def _send(self, send: Any, response: OidcResponse) -> None:
        payload = b"" if response.body is None else json.dumps(
            response.body, ensure_ascii=False, separators=(",", ":"),
        ).encode()
        headers = [(name.encode(), value.encode()) for name, value in response.headers]
        if payload:
            headers.append((b"content-type", b"application/json; charset=utf-8"))
        headers.append((b"content-length", str(len(payload)).encode()))
        await send({"type": "http.response.start", "status": response.status, "headers": headers})
        await send({"type": "http.response.body", "body": payload})

    async def _principal_id(self, scope: dict) -> str | None:
        principal = await self.authenticate(web_request(scope))
        return principal.subject if principal is not None else None

    async def _workbench_person(self, scope: dict) -> str | None:
        """The signed-in person a Workbench code may be issued for.

        Only a browser Account session (the ``oc_session`` cookie) qualifies:
        an explicit bearer (machine, agent, MCP or desktop credential) must
        never turn into a human Workbench login, and the person must hold
        ``runtime.workbench``.
        """

        credential, from_cookie = request_credential(web_request(scope))
        if not credential or not from_cookie:
            return None
        principal = await self.authenticate.verify_token(credential, from_cookie=True)
        if principal is None or not await self._has_permission(scope, "runtime.workbench"):
            return None
        return principal.subject

    async def _has_permission(self, scope: dict, permission: str) -> bool:
        credential, _ = request_credential(web_request(scope))
        if not credential or self.handle is None:
            return False
        status, value = await internal_request(self.handle, "GET", "/v1/account/self", bearer=credential)
        account = value.get("account") if status == 200 and isinstance(value, dict) else None
        return isinstance(account, dict) and permission in (account.get("effective_permissions") or ())

    async def try_handle(self, scope: dict, receive: Any, send: Any) -> bool:
        path = str(scope.get("path") or "/")
        if not self.owns(path):
            return False
        method = str(scope.get("method") or "GET").upper()
        provider = self.provider
        if provider is None:
            await self._send(send, OidcResponse(404, {"error": "workbench_sso_not_configured"}))
            return True
        if path == WORKBENCH_START:
            if method != "GET":
                await self._send(send, OidcResponse(405, {"error": "method_not_allowed"}))
            elif await self._principal_id(scope) is None:
                await self._send(send, OidcResponse(401, {"error": "unauthorized", "login_required": True}))
            elif not await self._has_permission(scope, "runtime.workbench"):
                await self._send(send, OidcResponse(403, {"error": "permission_required",
                                                          "permission": "runtime.workbench"}))
            else:
                await self._send(send, provider.workbench_start())
            return True
        kind = provider.paths[path]
        query = bytes(scope.get("query_string") or b"").decode("utf-8", "replace")
        if kind == "token":
            if method != "POST":
                await self._send(send, OidcResponse(405, {"error": "method_not_allowed"}))
                return True
            content_type = ""
            for key, value in scope.get("headers") or ():
                if bytes(key).lower() == b"content-type":
                    content_type = bytes(value).decode("latin-1").split(";", 1)[0].strip().lower()
            if content_type != "application/x-www-form-urlencoded":
                await self._send(send, OidcResponse(415, {"error": "invalid_request"}))
                return True
            raw = bytearray()
            while True:
                message = await receive()
                if message.get("type") != "http.request":
                    continue
                raw.extend(message.get("body") or b"")
                if len(raw) > _MAX_FORM:
                    await self._send(send, OidcResponse(413, {"error": "invalid_request"}))
                    return True
                if not message.get("more_body"):
                    break
            await self._send(send, provider.token(raw.decode("utf-8", "replace")))
            return True
        if method != "GET":
            await self._send(send, OidcResponse(405, {"error": "method_not_allowed"}))
            return True
        if kind == "discovery":
            await self._send(send, provider.discovery())
        elif kind == "jwks":
            await self._send(send, provider.jwks())
        elif kind == "authorize":
            await self._send(send, provider.authorize(query, await self._workbench_person(scope)))
        else:
            cookie_header = ""
            for key, value in scope.get("headers") or ():
                if bytes(key).lower() == b"cookie":
                    cookie_header = bytes(value).decode("latin-1")
            await self._send(send, provider.resume(
                cookie_value(cookie_header, provider.pending_cookie_name),
                await self._workbench_person(scope),
            ))
        return True


def build_oidc_application(authenticate: BearerAuthenticator) -> OidcHttpApplication:
    options = OidcProviderOptions.from_environment()
    return OidcHttpApplication(authenticate, OidcProvider(options) if options else None)


__all__ = ["OidcHttpApplication", "OidcProvider", "OidcProviderOptions", "build_oidc_application"]
