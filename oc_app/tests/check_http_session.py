"""Browser and desktop-application sessions on the one human ``/v1`` API.

Covers the cookie fallback of bearer authentication, the cross-site guard, the
official identity handoff login, the desktop application device login, the
public session probe, server facts and the published role map.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import secrets
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

from contexture import Principal
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from oc_app.http_api.server_info import ServerInfoHttpApplication, server_info
from oc_app.http_api.session import SessionConfig, SessionHttpApplication, safe_return_to
from oc_app.http_api.session.config import HandoffIdentityConfig
from oc_app.http_api.session.handoff import canonical_json, key_id
from oc_app.platform.http import BearerAuthenticator
from oc_app.platform.http.browser import cross_site_rejection

OFFICIAL = "https://contextoctopus.example"
PUBLIC = "https://oc.private.example"
INSTANCE = "inst-alpha"
THUMBPRINT = "a" * 64
NOW = 1_800_000_000.0


def b64url(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode("ascii").rstrip("=")


class Verifier:
    def __init__(self) -> None:
        self.tokens: dict[str, Principal] = {}

    async def verify(self, token: str):
        return self.tokens.get(token)


def auth_with(verifier: Verifier) -> BearerAuthenticator:
    return BearerAuthenticator(SimpleNamespace(verifier=verifier, required_scopes=()))


class Accounts:
    def __init__(self) -> None:
        self.linked = {("https://api.workos.com", "user_1"): {"id": "alice", "session_epoch": 3}}
        self.sessions: list[str] = []
        self.credentials: list[dict] = []
        self.revoked: list[tuple[str, str, str]] = []
        self.signed_out: list[str] = []

    def authenticate_identity(self, *, issuer, subject, email, display_name=""):
        account = self.linked.get((issuer, subject))
        if account is None:
            return {"ok": False, "error": "identity_not_linked"}
        return {"ok": True, "account": account}

    def issue_session(self, account, *, secret, ttl_seconds):
        token = f"oc1.{account['id']}.{len(self.sessions)}"
        self.sessions.append(token)
        return token

    def issue_credential(self, label, **facts):
        token = f"oc_app_session_{secrets.token_hex(4)}"
        self.credentials.append({"label": label, "token": token, **facts})
        return {"ok": True, "label": label, "token": token, "expires_in": 7776000, "kind": facts["kind"]}

    def revoke_credential(self, label, *, owner, kind=None):
        self.revoked.append((label, owner, kind))
        return True

    def revoke_session(self, token, *, secret):
        self.signed_out.append(token)
        return True


class Signer:
    def __init__(self) -> None:
        self.key = Ed25519PrivateKey.generate()

    @property
    def public_pem(self) -> str:
        return self.key.public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo,
        ).decode()

    def token(self, nonce: str, *, issued: float = NOW, ttl_ms: int = 90_000, **overrides) -> str:
        start = datetime.fromtimestamp(issued, timezone.utc)
        payload = {
            "schema": "contextoctopus.identity-handoff/1",
            "audience": "contextoctopus.instance.identity-handoff",
            "issuer": OFFICIAL,
            "key_id": key_id(self.key.public_key()),
            "account_id": "home_acc_1",
            # Official Home normalizes the AuthKit issuer to an origin without
            # a trailing slash. The native configuration below deliberately
            # retains the older slash spelling to pin compatibility.
            "identity_issuer": "https://api.workos.com",
            "identity_subject": "user_1",
            "email": "alice@example.com",
            "display_name": "Alice",
            "instance_id": INSTANCE,
            "instance_public_key_thumbprint": THUMBPRINT,
            "callback_origin": PUBLIC,
            "nonce": nonce,
            "issued_at": start.isoformat().replace("+00:00", "Z"),
            "expires_at": (start + timedelta(milliseconds=ttl_ms)).isoformat().replace("+00:00", "Z"),
        }
        payload.update(overrides)
        encoded = b64url(canonical_json(payload).encode())
        signature = self.key.sign(encoded.encode("ascii"))
        return f"ih1.{encoded}.{b64url(signature)}"


async def call(app, method: str, path: str, *, query: str = "", headers=None, body: bytes = b""):
    raw_headers = [(key.encode(), value.encode()) for key, value in (headers or {}).items()]
    scope = {"type": "http", "method": method, "path": path, "query_string": query.encode(),
             "headers": raw_headers}
    sent = False

    async def receive():
        nonlocal sent
        if sent:
            return {"type": "http.disconnect"}
        sent = True
        return {"type": "http.request", "body": body, "more_body": False}

    response = {"status": None, "headers": [], "body": b""}

    async def send(message):
        if message["type"] == "http.response.start":
            response["status"] = message["status"]
            response["headers"] = [(k.decode(), v.decode()) for k, v in message["headers"]]
        else:
            response["body"] += message.get("body") or b""

    handled = await app.try_handle(scope, receive, send)
    assert handled, path
    response["header"] = {}
    for key, value in response["headers"]:
        response["header"].setdefault(key, []).append(value)
    return response


def location(response) -> str:
    return response["header"]["location"][0]


def build(signer: Signer, verifier: Verifier, accounts: Accounts, *, bypass=None):
    config = SessionConfig(
        cookie_secure=True,
        handoff=HandoffIdentityConfig(
            official_origin=OFFICIAL, public_origin=PUBLIC, instance_id=INSTANCE,
            instance_public_key_thumbprint=THUMBPRINT,
            verification_public_key_pem=signer.public_pem,
            identity_issuer="https://api.workos.com/",
        ),
        bypass_token=bypass,
        public_origin=PUBLIC, official_origin=OFFICIAL, allowed_browser_origins=(PUBLIC,),
    )
    app = SessionHttpApplication(
        authenticate=auth_with(verifier), account_api=accounts,
        session_secret="s" * 40, session_ttl=43200, config=config, clock=lambda: NOW,
    )

    async def handle(scope, receive, send):
        assert scope["path"] == "/v1/account/self"
        token = dict(scope["headers"]).get(b"authorization", b"").decode().removeprefix("Bearer ")
        principal = verifier.tokens.get(token)
        if principal is None:
            body, status = b'{"error":"unauthorized"}', 401
        else:
            body, status = json.dumps({
                "ok": True,
                "account": {"id": principal.subject, "role": "owner", "effective_permissions": ["runtime.workbench"],
                            "permission_revision": 4, "access_revision": 2},
                "identity": {"email": "alice@example.com", "display_name": "Alice"},
                "projects": ["demo"],
            }).encode(), 200
        await send({"type": "http.response.start", "status": status, "headers": []})
        await send({"type": "http.response.body", "body": body})
        return True

    app.handle = handle
    return app


async def check_bearer_cookie_fallback() -> None:
    verifier = Verifier()
    verifier.tokens["oc1.cookie"] = Principal(subject="alice", claims={"credential_kind": "account_session"})
    verifier.tokens["oc1.hand"] = Principal(subject="alice", claims={"credential_kind": "hand"})
    verifier.tokens["oc_app_session_x"] = Principal(subject="alice", claims={"credential_kind": "app_session"})
    authenticate = auth_with(verifier)
    request = lambda **headers: SimpleNamespace(headers=headers)  # noqa: E731
    assert (await authenticate(request(cookie="theme=dark; oc_session=oc1.cookie"))).subject == "alice"
    # A cookie never carries a non-session credential, nor a non-oc1 value.
    assert await authenticate(request(cookie="oc_session=oc1.hand")) is None
    assert await authenticate(request(cookie="oc_session=oc_app_session_x")) is None
    # The explicit header wins, and a malformed header never falls back to the cookie.
    assert (await authenticate(request(authorization="Bearer oc_app_session_x",
                                       cookie="oc_session=oc1.hand"))).claims["credential_kind"] == "app_session"
    assert await authenticate(request(authorization="Basic abc", cookie="oc_session=oc1.cookie")) is None


def check_cross_site_guard() -> None:
    def scope(method, **headers):
        return {"method": method, "headers": [(k.replace("_", "-").encode(), v.encode()) for k, v in headers.items()]}

    cookie = "oc_session=oc1.token"
    assert cross_site_rejection(scope("GET", cookie=cookie), [PUBLIC]) is None
    assert cross_site_rejection(scope("POST", cookie=cookie), [PUBLIC]) == "cross_site_request"
    assert cross_site_rejection(scope("POST", cookie=cookie, origin="https://evil.example"), [PUBLIC]) == "cross_site_request"
    assert cross_site_rejection(scope("POST", cookie=cookie, origin=PUBLIC + "/"), [PUBLIC]) is None
    assert cross_site_rejection(scope("DELETE", cookie=cookie, sec_fetch_site="same-origin"), [PUBLIC]) is None
    assert cross_site_rejection(scope("POST", cookie=cookie, authorization="Bearer x"), [PUBLIC]) is None
    assert cross_site_rejection(scope("POST", origin="https://evil.example"), [PUBLIC]) is None
    # Same-origin by Host, even with no configured origins.
    assert cross_site_rejection(scope("POST", cookie=cookie, origin="http://127.0.0.1:8932", host="127.0.0.1:8932"), []) is None
    assert cross_site_rejection(scope("POST", cookie=cookie, origin="https://evil.example", host="oc.private.example"), []) == "cross_site_request"
    assert cross_site_rejection(scope("POST", cookie=cookie, origin="https://oc.private.example.evil", host="oc.private.example"), []) == "cross_site_request"


def binder_of(response) -> str:
    """The browser-binding cookie /v1/auth/start sets, as a Cookie header value."""
    cookie = next(item for item in response["header"]["set-cookie"] if item.startswith("__Host-oc_login="))
    assert "HttpOnly" in cookie and "SameSite=Lax" in cookie and "Secure" in cookie
    return cookie.split(";", 1)[0]


async def check_browser_login() -> None:
    signer, verifier, accounts = Signer(), Verifier(), Accounts()
    app = build(signer, verifier, accounts)
    started = await call(app, "GET", "/v1/auth/start", query="return_to=%2Fcockpit%3Fv%3Dagent")
    assert started["status"] == 302
    target = urlsplit(location(started))
    assert f"{target.scheme}://{target.netloc}{target.path}" == f"{OFFICIAL}/api/home/identity-handoff"
    params = {key: values[0] for key, values in parse_qs(target.query).items()}
    assert params["instance_id"] == INSTANCE
    token = signer.token(params["nonce"])
    binder = binder_of(started)
    # Login CSRF: the callback of a flow this browser did not start is refused.
    stolen = await call(app, "GET", "/v1/auth/callback", query=f"handoff={token}&state={params['state']}")
    assert location(stolen) == "/cockpit?v=agent&auth_error=sign_in_failed"
    assert not any(item.startswith("oc_session=oc1") for item in stolen["header"]["set-cookie"])
    started = await call(app, "GET", "/v1/auth/start", query="return_to=%2Fcockpit%3Fv%3Dagent")
    params = {key: values[0] for key, values in parse_qs(urlsplit(location(started)).query).items()}
    token = signer.token(params["nonce"])
    binder = binder_of(started)
    done = await call(app, "GET", "/v1/auth/callback", query=f"handoff={token}&state={params['state']}",
                      headers={"cookie": binder})
    assert done["status"] == 303 and location(done) == "/cockpit?v=agent", done
    cookie = done["header"]["set-cookie"][0]
    assert cookie.startswith("oc_session=oc1.alice.0;") and "HttpOnly" in cookie
    assert "SameSite=Lax" in cookie and "Secure" in cookie and "Max-Age=43200" in cookie
    assert any(item.startswith("__Host-oc_login=;") and "Max-Age=0" in item for item in done["header"]["set-cookie"])
    # The flow is single use.
    replay = await call(app, "GET", "/v1/auth/callback", query=f"handoff={token}&state={params['state']}",
                        headers={"cookie": binder})
    assert location(replay) == "/cockpit?auth_error=sign_in_failed"

    async def failing(**token_overrides):
        started = await call(app, "GET", "/v1/auth/start", query="return_to=%2Fcockpit")
        params = {key: values[0] for key, values in parse_qs(urlsplit(location(started)).query).items()}
        nonce = token_overrides.pop("nonce", params["nonce"])
        signed = signer.token(nonce, **token_overrides)
        if token_overrides.pop("_tamper", False):
            signed = signed[:-4] + "AAAA"
        response = await call(app, "GET", "/v1/auth/callback", query=f"handoff={signed}&state={params['state']}",
                              headers={"cookie": binder_of(started)})
        assert not any(item.startswith("oc_session=oc1") for item in response["header"].get("set-cookie", []))
        return location(response)

    assert await failing(nonce="n" * 43) == "/cockpit?auth_error=sign_in_failed"
    assert await failing(instance_id="inst-other") == "/cockpit?auth_error=sign_in_failed"
    assert await failing(callback_origin="https://evil.example") == "/cockpit?auth_error=sign_in_failed"
    assert await failing(issued=NOW - 200) == "/cockpit?auth_error=sign_in_failed"
    assert await failing(ttl_ms=120_000) == "/cockpit?auth_error=sign_in_failed"
    assert await failing(identity_subject="user_unlinked") == "/cockpit?auth_error=identity_not_linked"
    assert await failing(identity_issuer="https://other-issuer.example/") == "/cockpit?auth_error=sign_in_failed"
    # A token from another signer is rejected even with a matching key id.
    other = Signer()
    started = await call(app, "GET", "/v1/auth/start")
    params = {key: values[0] for key, values in parse_qs(urlsplit(location(started)).query).items()}
    forged = other.token(params["nonce"], key_id=key_id(signer.key.public_key()))
    response = await call(app, "GET", "/v1/auth/callback", query=f"handoff={forged}&state={params['state']}",
                          headers={"cookie": binder_of(started)})
    assert location(response) == "/cockpit?auth_error=sign_in_failed"

    logout = await call(app, "GET", "/v1/auth/logout")
    assert location(logout) == f"{OFFICIAL}/api/auth/logout"
    assert logout["header"]["set-cookie"][0].startswith("oc_session=;") and "Max-Age=0" in logout["header"]["set-cookie"][0]
    assert accounts.signed_out == []
    # Signing out records this browser session (not the Account epoch).
    await call(app, "GET", "/v1/auth/logout", headers={"cookie": "oc_session=oc1.alice.0"})
    assert accounts.signed_out == ["oc1.alice.0"]

    assert safe_return_to("//evil.example/x") == "/cockpit"
    assert safe_return_to("https://evil.example") == "/cockpit"
    assert safe_return_to("/cockpit\\x") == "/cockpit"
    assert safe_return_to("/v1/auth/client/approve?flow=abc") == "/v1/auth/client/approve?flow=abc"


async def check_session_probe() -> None:
    signer, verifier, accounts = Signer(), Verifier(), Accounts()
    verifier.tokens["oc1.cookie"] = Principal(subject="alice", claims={"credential_kind": "account_session"})
    app = build(signer, verifier, accounts)
    anonymous = json.loads((await call(app, "GET", "/v1/me"))["body"])
    assert anonymous == {"login_required": True, "authed": False, "user": None, "principal": None,
                         "bypass": False, "login_url": "/v1/auth/start"}
    signed = json.loads((await call(app, "GET", "/v1/me", headers={"cookie": "oc_session=oc1.cookie"}))["body"])
    assert signed["authed"] is True and signed["user"] == "alice"
    assert signed["principal"]["kind"] == "founder"
    assert signed["principal"]["permissions"] == ["runtime.workbench"]
    assert signed["principal"]["identity"] == {"email": "alice@example.com", "display_name": "Alice"}
    bypassed = build(signer, verifier, accounts, bypass="oc1.cookie")
    probe = json.loads((await call(bypassed, "GET", "/v1/me"))["body"])
    assert probe["bypass"] is True and probe["authed"] is True and probe["user"] == "alice"


async def check_desktop_login() -> None:
    signer, verifier, accounts = Signer(), Verifier(), Accounts()
    verifier.tokens["oc1.cookie"] = Principal(subject="alice", claims={"credential_kind": "account_session"})
    app = build(signer, verifier, accounts)
    code_verifier = b64url(secrets.token_bytes(48))
    challenge = b64url(hashlib.sha256(code_verifier.encode()).digest())
    redirect = "http://127.0.0.1:53111/oc-client/callback"
    state = b64url(secrets.token_bytes(24))
    query = (f"redirect_uri={redirect}&state={state}&code_challenge={challenge}"
             f"&code_challenge_method=S256&device_label=alice-laptop")
    # Without a browser session the flow goes through the normal login first.
    anonymous = await call(app, "GET", "/v1/auth/client/start", query=query)
    target = urlsplit(location(anonymous))
    assert target.path == "/v1/auth/start"
    approve_path = parse_qs(target.query)["return_to"][0]
    assert approve_path.startswith("/v1/auth/client/approve?flow=")
    flow = parse_qs(urlsplit(approve_path).query)["flow"][0]
    page = await call(app, "GET", "/v1/auth/client/approve", query=f"flow={flow}",
                      headers={"cookie": "oc_session=oc1.cookie"})
    assert page["status"] == 200 and b"alice-laptop" in page["body"]
    # The person sees where, which computer, as whom and for what; the account is an e-mail, not an id.
    text = page["body"].decode("utf-8")
    assert f'<dd id="target">{PUBLIC}</dd>' in text and '<dd id="account">alice@example.com</dd>' in text
    assert "不会授权任何 Agent" in text and 'value="deny"' in text and 'value="allow"' in text
    assert "frame-ancestors 'none'" in page["header"]["content-security-policy"][0]
    # Chromium otherwise submits this form with ``Origin: null``.  Keep the
    # one-time flow path out of Referer while preserving the concrete origin
    # required by the outer DNS-rebinding and CSRF guards.
    assert page["header"]["referrer-policy"] == ["origin"]
    # The approval POST redirects to the loopback callback, so the form may target exactly that origin.
    assert "form-action 'self' http://127.0.0.1:53111;" in page["header"]["content-security-policy"][0]
    denied = await call(app, "POST", "/v1/auth/client/approve", body=f"flow={flow}".encode())
    assert denied["status"] == 401
    approved = await call(app, "POST", "/v1/auth/client/approve", body=f"flow={flow}".encode(),
                          headers={"cookie": "oc_session=oc1.cookie", "origin": PUBLIC})
    callback = urlsplit(location(approved))
    assert f"{callback.scheme}://{callback.netloc}{callback.path}" == redirect
    returned = {key: values[0] for key, values in parse_qs(callback.query).items()}
    assert returned["state"] == state
    wrong = await call(app, "POST", "/v1/auth/client/exchange",
                       body=json.dumps({"code": returned["code"], "code_verifier": "x" * 43}).encode())
    assert wrong["status"] == 400
    # A failed exchange consumes the code; a fresh approval is required.
    again = await call(app, "POST", "/v1/auth/client/exchange",
                       body=json.dumps({"code": returned["code"], "code_verifier": code_verifier}).encode())
    assert again["status"] == 400

    started = await call(app, "GET", "/v1/auth/client/start", query=query, headers={"cookie": "oc_session=oc1.cookie"})
    flow = parse_qs(urlsplit(location(started)).query)["flow"][0]
    approved = await call(app, "POST", "/v1/auth/client/approve", body=f"flow={flow}".encode(),
                          headers={"cookie": "oc_session=oc1.cookie", "origin": PUBLIC})
    code = parse_qs(urlsplit(location(approved)).query)["code"][0]
    exchanged = await call(app, "POST", "/v1/auth/client/exchange",
                           body=json.dumps({"code": code, "code_verifier": code_verifier}).encode())
    issued = json.loads(exchanged["body"])
    assert exchanged["status"] == 200 and issued["ok"] is True and issued["account_id"] == "alice"
    assert accounts.credentials[-1]["kind"] == "app_session" and accounts.credentials[-1]["engine"] == "client"
    assert accounts.credentials[-1]["label"] == "alice-laptop"

    verifier.tokens[issued["token"]] = Principal(
        subject="alice", claims={"credential_kind": "app_session", "hand": "alice-laptop"},
    )
    probe = json.loads((await call(app, "GET", "/v1/me", headers={"authorization": f"Bearer {issued['token']}"}))["body"])
    assert probe["authed"] is True
    revoked = await call(app, "POST", "/v1/auth/client/revoke", headers={"authorization": f"Bearer {issued['token']}"})
    assert revoked["status"] == 200 and accounts.revoked == [("alice-laptop", "alice", "app_session")]
    # Only a desktop application session may revoke itself through this route.
    browser = await call(app, "POST", "/v1/auth/client/revoke", headers={"cookie": "oc_session=oc1.cookie"})
    assert browser["status"] == 401

    # Refusing returns to the waiting application at once, with the flow spent and no code.
    started = await call(app, "GET", "/v1/auth/client/start", query=query, headers={"cookie": "oc_session=oc1.cookie"})
    flow = parse_qs(urlsplit(location(started)).query)["flow"][0]
    refused = await call(app, "POST", "/v1/auth/client/approve", body=f"flow={flow}&decision=deny".encode(),
                         headers={"cookie": "oc_session=oc1.cookie", "origin": PUBLIC})
    returned = {key: values[0] for key, values in parse_qs(urlsplit(location(refused)).query).items()}
    assert location(refused).startswith(redirect + "?") and returned == {"error": "access_denied", "state": state}
    spent = await call(app, "POST", "/v1/auth/client/approve", body=f"flow={flow}".encode(),
                       headers={"cookie": "oc_session=oc1.cookie", "origin": PUBLIC})
    assert spent["status"] == 404
    invalid = await call(app, "POST", "/v1/auth/client/approve", body=f"flow={flow}&decision=maybe".encode(),
                         headers={"cookie": "oc_session=oc1.cookie", "origin": PUBLIC})
    assert invalid["status"] == 400

    # A browser sign-in that failed must not restart itself forever: the flow
    # ends and the application is told why, without a code.
    for reason, expected in (("identity_not_linked", "identity_not_linked"), ("sign_in_failed", "sign_in_failed"),
                             ("<script>", "sign_in_failed")):
        started = await call(app, "GET", "/v1/auth/client/start", query=query)
        approve_path = parse_qs(urlsplit(location(started)).query)["return_to"][0]
        flow = parse_qs(urlsplit(approve_path).query)["flow"][0]
        failed = await call(app, "GET", "/v1/auth/client/approve", query=f"flow={flow}&auth_error={reason}")
        returned = {key: values[0] for key, values in parse_qs(urlsplit(location(failed)).query).items()}
        assert location(failed).startswith(redirect + "?") and returned == {"error": expected, "state": state}, reason
        assert (await call(app, "GET", "/v1/auth/client/approve", query=f"flow={flow}"))["status"] == 404

    for bad in ("redirect_uri=http://evil.example/oc-client/callback", "redirect_uri=http://127.0.0.1:80/oc-client/callback",
                "redirect_uri=http://127.0.0.1:53111/other"):
        rejected = await call(app, "GET", "/v1/auth/client/start", query=query.replace(f"redirect_uri={redirect}", bad))
        assert rejected["status"] == 400, bad


async def check_stage_log() -> None:
    """One bounded event per outcome; nothing a log reader could replay or identify a person by."""

    import logging

    records: list[str] = []

    class Capture(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            records.append(record.getMessage())

    logger = logging.getLogger("oc.auth")
    handler, previous = Capture(), logger.level
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    try:
        signer, verifier, accounts = Signer(), Verifier(), Accounts()
        verifier.tokens["oc1.cookie"] = Principal(subject="alice", claims={"credential_kind": "account_session"})
        app = build(signer, verifier, accounts)
        code_verifier = b64url(secrets.token_bytes(48))
        challenge = b64url(hashlib.sha256(code_verifier.encode()).digest())
        state = b64url(secrets.token_bytes(24))
        query = (f"redirect_uri=http://127.0.0.1:53111/oc-client/callback&state={state}"
                 f"&code_challenge={challenge}&code_challenge_method=S256&device_label=alice-laptop")
        started = await call(app, "GET", "/v1/auth/client/start", query=query, headers={"cookie": "oc_session=oc1.cookie"})
        flow = parse_qs(urlsplit(location(started)).query)["flow"][0]
        approved = await call(app, "POST", "/v1/auth/client/approve", body=f"flow={flow}".encode(),
                              headers={"cookie": "oc_session=oc1.cookie", "origin": PUBLIC})
        code = parse_qs(urlsplit(location(approved)).query)["code"][0]
        exchanged = await call(app, "POST", "/v1/auth/client/exchange",
                               body=json.dumps({"code": code, "code_verifier": code_verifier}).encode())
        token = json.loads(exchanged["body"])["token"]
        await call(app, "POST", "/v1/auth/client/exchange",
                   body=json.dumps({"code": code, "code_verifier": code_verifier}).encode())
        await call(app, "GET", "/v1/auth/callback", query="state=unknown&handoff=x")
    finally:
        logger.removeHandler(handler)
        logger.setLevel(previous)
    events = [json.loads(item) for item in records]
    assert [(item["event"], item["stage"], item["result"], item["public_error_code"]) for item in events] == [
        ("device_authorization", "request_validation", "ok", None),
        ("device_authorization", "human_approval", "ok", None),
        ("device_authorization", "credential_issue", "ok", None),
        ("device_authorization", "code_exchange", "failed", "invalid_grant"),
        ("browser_sign_in", "handoff_state", "failed", "sign_in_failed"),
    ], events
    # The three steps of one device sign-in share a flow id that is not the flow value itself.
    assert events[0]["flow_id"] == events[1]["flow_id"] == events[2]["flow_id"] and events[0]["flow_id"] != flow
    assert set(events[0]) == {"event", "flow_id", "stage", "result", "public_error_code"}
    joined = "\n".join(records)
    for secret in (flow, state, code, code_verifier, challenge, token, "alice@example.com", "oc1.cookie"):
        assert secret not in joined, secret


async def check_server_info_and_role_map() -> None:
    facts = server_info({"OC_OFFICIAL_HOME_ORIGIN": OFFICIAL + "/", "OC_PRIVATE_PUBLIC_ORIGIN": PUBLIC,
                         "CONTEXTOCTOPUS_RELEASE_VERSION": "0.5.0",
                         # An older deployment may still set the retired Workbench address.
                         "OC_OMNIGENT_WORKBENCH_URL": "https://wb.example"})
    assert facts == {"schema": "oc.server-info/1", "product": "oc", "product_version": "0.5.0", "api_contract": 1,
                     "official_origin": OFFICIAL, "public_origin": PUBLIC,
                     "sign_in": None, "device_authorization": "/v1/auth/client/start"}
    assert server_info({"OC_IDENTITY_PROVIDER": "home_handoff"})["sign_in"] == "official_account"
    verifier = Verifier()
    verifier.tokens["oc1.cookie"] = Principal(subject="alice", claims={"credential_kind": "account_session"})
    app = ServerInfoHttpApplication(auth_with(verifier))
    assert (await call(app, "GET", "/v1/server-info"))["status"] == 200
    assert (await call(app, "GET", "/v1/system/role-map"))["status"] == 401
    first = await call(app, "GET", "/v1/system/role-map", headers={"cookie": "oc_session=oc1.cookie"})
    document = json.loads(first["body"])
    assert first["status"] == 200 and document["schema"] == "oc.mcp-role-map/2"
    etag = first["header"]["etag"][0]
    assert etag == f'"{document["content_digest"]}"'
    cached = await call(app, "GET", "/v1/system/role-map",
                        headers={"cookie": "oc_session=oc1.cookie", "if-none-match": etag})
    assert cached["status"] == 304 and cached["body"] == b""
    assert first["header"]["x-oc-role-map-source"] == ["static"]

    # A managed graph serves its own Runtime surface; Architecture stays static.
    served_surface = {"id": "runtime", "title": "Runtime", "nodes": [], "edges": []}

    async def graph(scope, receive, send):
        assert scope["path"] == "/v1/graph/role-map-surface"
        body = json.dumps({"schema": "oc.mcp-role-map-surface/1", "surface": served_surface}).encode()
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": body})
        return True

    app.handle = graph
    served = await call(app, "GET", "/v1/system/role-map", headers={"cookie": "oc_session=oc1.cookie"})
    merged = json.loads(served["body"])
    assert served["header"]["x-oc-role-map-source"] == ["served"]
    assert served["header"]["cache-control"] == ["private, no-store"]
    assert [item["id"] for item in merged["surfaces"]] == ["runtime", "architecture"]
    assert merged["surfaces"][0] == served_surface
    assert merged["content_digest"] != document["content_digest"]

    async def static_only(scope, receive, send):
        await send({"type": "http.response.start", "status": 404, "headers": []})
        await send({"type": "http.response.body", "body": b'{"error":"not_found"}'})
        return True

    app.handle = static_only
    fallback = await call(app, "GET", "/v1/system/role-map", headers={"cookie": "oc_session=oc1.cookie"})
    assert fallback["header"]["x-oc-role-map-source"] == ["static"]


async def main() -> None:
    await check_bearer_cookie_fallback()
    check_cross_site_guard()
    await check_browser_login()
    await check_session_probe()
    await check_desktop_login()
    await check_stage_log()
    await check_server_info_and_role_map()
    print("OC App sessions: cookie auth, cross-site guard, handoff login, desktop login, probe and server facts pass")


if __name__ == "__main__":
    asyncio.run(main())
