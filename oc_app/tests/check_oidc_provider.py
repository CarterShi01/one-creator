"""The Omnigent OIDC provider admits the signed-in OC principal with PKCE."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import secrets
from types import SimpleNamespace
from urllib.parse import parse_qs, urlencode, urlsplit

from contexture import Principal
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from oc_app.http_api.oidc import OidcHttpApplication
from oc_app.http_api.oidc.provider import OidcProvider, OidcProviderOptions
from oc_app.platform.http import BearerAuthenticator

ORIGIN = "https://oc.private.example"
REDIRECT = "https://workbench.private.example/auth/callback"
SECRET = "c" * 40


def b64url(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode().rstrip("=")


def unb64(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


class Clock:
    def __init__(self) -> None:
        self.now = 1_800_000_000.0

    def __call__(self) -> float:
        return self.now


def provider(clock: Clock) -> tuple[OidcProvider, rsa.RSAPrivateKey]:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                            serialization.NoEncryption())
    options = OidcProviderOptions.from_environment({
        "OC_OIDC_PROVIDER_ENABLED": "1", "OC_PRIVATE_PUBLIC_ORIGIN": ORIGIN,
        "OC_OMNIGENT_OIDC_CLIENT_ID": "omnigent", "OC_OMNIGENT_OIDC_CLIENT_SECRET": SECRET,
        "OC_OMNIGENT_OIDC_REDIRECT_URI": REDIRECT,
        "OC_OIDC_SIGNING_PRIVATE_KEY_B64": base64.b64encode(pem).decode(),
        "OC_OMNIGENT_WORKBENCH_URL": "https://workbench.private.example/",
    })
    assert options is not None and options.issuer == f"{ORIGIN}/v1/oidc"
    return OidcProvider(options, clock=clock), key


async def call(app, method, path, *, query="", headers=None, body=b""):
    scope = {"type": "http", "method": method, "path": path, "query_string": query.encode(),
             "headers": [(k.encode(), v.encode()) for k, v in (headers or {}).items()]}
    done = False

    async def receive():
        nonlocal done
        if done:
            return {"type": "http.disconnect"}
        done = True
        return {"type": "http.request", "body": body, "more_body": False}

    out = {"status": 0, "headers": {}, "body": b""}

    async def send(message):
        if message["type"] == "http.response.start":
            out["status"] = message["status"]
            for key, value in message["headers"]:
                out["headers"].setdefault(key.decode(), []).append(value.decode())
        else:
            out["body"] += message.get("body") or b""

    assert await app.try_handle(scope, receive, send)
    return out


async def main() -> None:
    clock = Clock()
    oidc, key = provider(clock)
    verifier_store = {"oc1.alice": Principal(subject="alice", claims={"credential_kind": "account_session"})}

    class Verifier:
        async def verify(self, token):
            return verifier_store.get(token)

    authenticate = BearerAuthenticator(SimpleNamespace(verifier=Verifier(), required_scopes=()))
    app = OidcHttpApplication(authenticate, oidc)
    permissions = {"value": ["runtime.workbench"]}

    async def handle(scope, receive, send):
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": json.dumps(
            {"ok": True, "account": {"id": "alice", "effective_permissions": permissions["value"]}}).encode()})
        return True

    app.handle = handle

    discovery = json.loads((await call(app, "GET", "/v1/oidc/.well-known/openid-configuration"))["body"])
    assert discovery["issuer"] == f"{ORIGIN}/v1/oidc"
    assert discovery["token_endpoint"] == f"{ORIGIN}/v1/oidc/token"
    jwks = json.loads((await call(app, "GET", "/v1/oidc/jwks"))["body"])
    jwk = jwks["keys"][0]
    assert jwk["kty"] == "RSA" and jwk["alg"] == "RS256" and len(jwk["kid"]) == 20

    code_verifier = b64url(secrets.token_bytes(48))
    challenge = b64url(hashlib.sha256(code_verifier.encode()).digest())
    params = {"client_id": "omnigent", "redirect_uri": REDIRECT, "response_type": "code",
              "scope": "openid email", "state": "st1", "nonce": "nn1",
              "code_challenge": challenge, "code_challenge_method": "S256"}
    query = urlencode(params)
    login_start = "/v1/auth/start?return_to=%2F%3Foidc_resume%3D1"

    # Anonymous: preserve the pending authorization and enter the ordinary OC
    # login immediately; after its callback the Workspace shell resumes it.
    pending = await call(app, "GET", "/v1/oidc/authorize", query=query)
    assert pending["status"] == 302 and pending["headers"]["location"] == [login_start]
    cookie = pending["headers"]["set-cookie"][0]
    assert cookie.startswith("__Host-oc_oidc_pending=") and "SameSite=Lax" in cookie
    pending_value = cookie.split(";", 1)[0].split("=", 1)[1]
    assert (await call(app, "GET", "/v1/oidc/resume",
                       headers={"cookie": f"__Host-oc_oidc_pending={pending_value}"}))["status"] == 401
    resumed = await call(app, "GET", "/v1/oidc/resume", headers={
        "cookie": f"oc_session=oc1.alice; __Host-oc_oidc_pending={pending_value}"})
    assert resumed["headers"]["location"][0] == f"{ORIGIN}/v1/oidc/authorize?{query}"

    authorized = await call(app, "GET", "/v1/oidc/authorize", query=query, headers={"cookie": "oc_session=oc1.alice"})
    target = urlsplit(authorized["headers"]["location"][0])
    assert f"{target.scheme}://{target.netloc}{target.path}" == REDIRECT
    returned = {k: v[0] for k, v in parse_qs(target.query).items()}
    assert returned["state"] == "st1"

    form = {"grant_type": "authorization_code", "client_id": "omnigent", "client_secret": SECRET,
            "redirect_uri": REDIRECT, "code": returned["code"], "code_verifier": code_verifier}
    wrong_type = await call(app, "POST", "/v1/oidc/token", body=urlencode(form).encode(),
                            headers={"content-type": "application/json"})
    assert wrong_type["status"] == 415
    bad_secret = await call(app, "POST", "/v1/oidc/token",
                            body=urlencode({**form, "client_secret": "x" * 40}).encode(),
                            headers={"content-type": "application/x-www-form-urlencoded"})
    assert bad_secret["status"] == 401
    issued = await call(app, "POST", "/v1/oidc/token", body=urlencode(form).encode(),
                        headers={"content-type": "application/x-www-form-urlencoded"})
    tokens = json.loads(issued["body"])
    assert issued["status"] == 200 and tokens["token_type"] == "Bearer"
    header, payload, signature = tokens["id_token"].split(".")
    assert json.loads(unb64(header)) == {"alg": "RS256", "typ": "JWT", "kid": jwk["kid"]}
    key.public_key().verify(unb64(signature), f"{header}.{payload}".encode(),
                            padding.PKCS1v15(), hashes.SHA256())
    claims = json.loads(unb64(payload))
    assert claims["sub"] == "urn:one-creator:account:alice" and claims["aud"] == "omnigent"
    assert claims["nonce"] == "nn1" and claims["exp"] - claims["iat"] == 300
    # Codes are single use.
    replay = await call(app, "POST", "/v1/oidc/token", body=urlencode(form).encode(),
                        headers={"content-type": "application/x-www-form-urlencoded"})
    assert replay["status"] == 400

    # Expired codes and wrong verifiers are rejected.
    authorized = await call(app, "GET", "/v1/oidc/authorize", query=query, headers={"cookie": "oc_session=oc1.alice"})
    code = parse_qs(urlsplit(authorized["headers"]["location"][0]).query)["code"][0]
    clock.now += 61
    expired = await call(app, "POST", "/v1/oidc/token", body=urlencode({**form, "code": code}).encode(),
                         headers={"content-type": "application/x-www-form-urlencoded"})
    assert expired["status"] == 400
    authorized = await call(app, "GET", "/v1/oidc/authorize", query=query, headers={"cookie": "oc_session=oc1.alice"})
    code = parse_qs(urlsplit(authorized["headers"]["location"][0]).query)["code"][0]
    wrong = await call(app, "POST", "/v1/oidc/token",
                       body=urlencode({**form, "code": code, "code_verifier": "v" * 43}).encode(),
                       headers={"content-type": "application/x-www-form-urlencoded"})
    assert wrong["status"] == 400

    # Foreign clients, redirects and missing PKCE are rejected before login.
    for change in ({"client_id": "other"}, {"redirect_uri": "https://evil.example/auth/callback"},
                   {"code_challenge_method": "plain"}, {"scope": "email"}):
        rejected = await call(app, "GET", "/v1/oidc/authorize", query=urlencode({**params, **change}),
                              headers={"cookie": "oc_session=oc1.alice"})
        assert rejected["status"] == 400, change

    # Only a browser Account session can be turned into a Workbench login: an
    # explicit bearer (machine, agent, MCP or desktop credential) is treated as
    # anonymous, so no code is ever issued to it.
    verifier_store["oc_hand_machine"] = Principal(subject="alice", claims={"credential_kind": "hand"})
    verifier_store["oc_app_session_x"] = Principal(subject="alice", claims={"credential_kind": "app_session"})
    for bearer in ("oc_hand_machine", "oc_app_session_x", "oc1.alice"):
        attempt = await call(app, "GET", "/v1/oidc/authorize", query=query,
                             headers={"authorization": f"Bearer {bearer}"})
        assert attempt["headers"]["location"] == [login_start], (bearer, attempt["headers"])
    machine_cookie = await call(app, "GET", "/v1/oidc/authorize", query=query,
                                headers={"cookie": "oc_session=oc_hand_machine"})
    assert machine_cookie["headers"]["location"] == [login_start]
    # A member without runtime.workbench gets no code either.
    permissions["value"] = []
    unauthorized = await call(app, "GET", "/v1/oidc/authorize", query=query, headers={"cookie": "oc_session=oc1.alice"})
    assert unauthorized["headers"]["location"] == [login_start]
    permissions["value"] = ["runtime.workbench"]

    # Workbench entry requires a session and runtime.workbench.
    assert (await call(app, "GET", "/v1/workbench/auth/start"))["status"] == 401
    started = await call(app, "GET", "/v1/workbench/auth/start", headers={"cookie": "oc_session=oc1.alice"})
    assert started["headers"]["location"][0] == (
        "https://workbench.private.example/auth/login?return_to=%2Fauth%2Foc-complete")
    permissions["value"] = []
    denied = await call(app, "GET", "/v1/workbench/auth/start", headers={"cookie": "oc_session=oc1.alice"})
    assert denied["status"] == 403
    disabled = OidcHttpApplication(authenticate, None)
    assert (await call(disabled, "GET", "/v1/workbench/auth/start"))["status"] == 404
    print("OC App OIDC provider: discovery, PKCE code flow, RS256 id_token and Workbench entry pass")


if __name__ == "__main__":
    asyncio.run(main())
