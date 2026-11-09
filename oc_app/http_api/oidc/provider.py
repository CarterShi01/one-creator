"""OpenID Connect provider that admits the OC principal into Omnigent.

Omnigent (the Workbench execution engine) trusts this Instance as its OIDC
issuer.  A signed-in OC person reaches Omnigent through an authorization code
with PKCE, so there is one perceived login and no Omnigent password.  Codes and
pending authorizations are short-lived, single-use and process-local.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

AUTH_CODE_TTL_SECONDS = 60
PENDING_TTL_SECONDS = 5 * 60
ID_TOKEN_TTL_SECONDS = 5 * 60
MAX_CODES = 1024
_URL_SAFE = re.compile(r"^[A-Za-z0-9._~-]+$")
_LOGIN_RESUME = "/?oidc_resume=1"
_LOGIN_START = "/v1/auth/start?" + urlencode({"return_to": _LOGIN_RESUME})


@dataclass(frozen=True, slots=True)
class OidcResponse:
    status: int
    body: object | None = None
    headers: tuple[tuple[str, str], ...] = ()


def _b64url(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode("ascii").rstrip("=")


def _b64url_decode(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def _digest(value: str) -> str:
    return _b64url(hashlib.sha256(value.encode("utf-8")).digest())


def _safe_equal(left: str, right: str) -> bool:
    return hmac.compare_digest(
        hashlib.sha256(left.encode("utf-8")).digest(),
        hashlib.sha256(right.encode("utf-8")).digest(),
    )


def _int_b64(value: int) -> str:
    return _b64url(value.to_bytes((value.bit_length() + 7) // 8, "big"))


def _validated_url(raw: str, label: str):
    value = urlsplit(raw)
    local = value.hostname in {"127.0.0.1", "localhost", "::1"}
    if (not local and value.scheme != "https") or (local and value.scheme not in {"http", "https"}):
        raise ValueError(f"{label} must use HTTPS outside loopback")
    if value.username or value.password or value.query or value.fragment:
        raise ValueError(f"{label} must not contain credentials, query, or fragment")
    return value


def _json(status: int, body: object) -> OidcResponse:
    return OidcResponse(status, body, (
        ("cache-control", "no-store"), ("pragma", "no-cache"), ("x-content-type-options", "nosniff"),
    ))


def _redirect(location: str, *extra: tuple[str, str]) -> OidcResponse:
    return OidcResponse(302, None, (("location", location), ("cache-control", "no-store"), *extra))


@dataclass(frozen=True, slots=True)
class OidcProviderOptions:
    issuer: str
    client_id: str
    client_secret: str
    redirect_uri: str
    signing_private_key_pem: bytes
    identity_domain: str
    cookie_secure: bool
    workbench_url: str

    @classmethod
    def from_environment(cls, environ: Mapping[str, str] | None = None) -> "OidcProviderOptions | None":
        env = os.environ if environ is None else environ
        if str(env.get("OC_OIDC_PROVIDER_ENABLED", "")).strip() != "1":
            return None

        def required(name: str) -> str:
            value = str(env.get(name, "") or "").strip()
            if not value:
                raise RuntimeError(f"{name} is required when OC_OIDC_PROVIDER_ENABLED=1")
            return value

        issuer = str(env.get("OC_OIDC_ISSUER", "") or "").strip()
        if not issuer:
            issuer = required("OC_PRIVATE_PUBLIC_ORIGIN").rstrip("/") + "/v1/oidc"
        return cls(
            issuer=issuer.rstrip("/"),
            client_id=required("OC_OMNIGENT_OIDC_CLIENT_ID"),
            client_secret=required("OC_OMNIGENT_OIDC_CLIENT_SECRET"),
            redirect_uri=required("OC_OMNIGENT_OIDC_REDIRECT_URI"),
            signing_private_key_pem=base64.b64decode(required("OC_OIDC_SIGNING_PRIVATE_KEY_B64")),
            identity_domain=str(env.get("OC_OIDC_IDENTITY_DOMAIN", "") or "accounts.one-creator.local")
            .strip().lower().removeprefix("@"),
            cookie_secure=str(env.get("OC_COOKIE_SECURE", "")).strip() != "0",
            workbench_url=required("OC_OMNIGENT_WORKBENCH_URL").rstrip("/"),
        )


@dataclass(slots=True)
class OidcProvider:
    options: OidcProviderOptions
    clock: Callable[[], float] = time.time
    issuer: str = field(init=False)
    issuer_path: str = field(init=False)
    pending_cookie_name: str = field(init=False)
    _private_key: rsa.RSAPrivateKey = field(init=False)
    _jwk: dict = field(init=False)
    _key_id: str = field(init=False)
    _pending_secret: bytes = field(init=False)
    _codes: dict[str, dict] = field(init=False, default_factory=dict)

    def __post_init__(self) -> None:
        options = self.options
        issuer = _validated_url(options.issuer, "OC_OIDC_ISSUER")
        redirect = _validated_url(options.redirect_uri, "OC_OMNIGENT_OIDC_REDIRECT_URI")
        if redirect.path != "/auth/callback":
            raise ValueError("OC_OMNIGENT_OIDC_REDIRECT_URI must end at /auth/callback")
        if not options.client_id or len(options.client_secret) < 32:
            raise ValueError("Omnigent OIDC client id and a 32+ character secret are required")
        if not re.fullmatch(r"[a-z0-9.-]+", options.identity_domain):
            raise ValueError("OC_OIDC_IDENTITY_DOMAIN must be a lowercase DNS-like name")
        try:
            key = serialization.load_pem_private_key(options.signing_private_key_pem, password=None)
        except (ValueError, TypeError) as error:
            raise ValueError("OC_OIDC_SIGNING_PRIVATE_KEY_B64 must contain a valid base64 PEM key") from error
        if not isinstance(key, rsa.RSAPrivateKey):
            raise ValueError("OC OIDC signing key must be RSA")
        self._private_key = key
        public = key.public_key()
        der = public.public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
        self._key_id = _b64url(hashlib.sha256(der).digest())[:20]
        numbers = public.public_numbers()
        self._jwk = {"kty": "RSA", "n": _int_b64(numbers.n), "e": _int_b64(numbers.e),
                     "kid": self._key_id, "use": "sig", "alg": "RS256"}
        self.issuer = urlunsplit((issuer.scheme, issuer.netloc, issuer.path.rstrip("/"), "", ""))
        self.issuer_path = issuer.path.rstrip("/")
        self.pending_cookie_name = "__Host-oc_oidc_pending" if options.cookie_secure else "oc_oidc_pending"
        self._pending_secret = secrets.token_bytes(32)
        self._codes = {}

    # Paths ----------------------------------------------------------------

    @property
    def paths(self) -> dict[str, str]:
        base = self.issuer_path
        return {
            f"{base}/.well-known/openid-configuration": "discovery",
            f"{base}/jwks": "jwks",
            f"{base}/token": "token",
            f"{base}/authorize": "authorize",
            f"{base}/resume": "resume",
        }

    # Cookies --------------------------------------------------------------

    def _cookie(self, value: str, max_age: int) -> str:
        parts = [f"{self.pending_cookie_name}={value}", "Path=/", "HttpOnly", "SameSite=Lax", f"Max-Age={max_age}"]
        if self.options.cookie_secure:
            parts.append("Secure")
        return "; ".join(parts)

    # Endpoints ------------------------------------------------------------

    def discovery(self) -> OidcResponse:
        return _json(200, {
            "issuer": self.issuer,
            "authorization_endpoint": f"{self.issuer}/authorize",
            "token_endpoint": f"{self.issuer}/token",
            "jwks_uri": f"{self.issuer}/jwks",
            "response_types_supported": ["code"],
            "subject_types_supported": ["public"],
            "id_token_signing_alg_values_supported": ["RS256"],
            "scopes_supported": ["openid", "email", "profile"],
            "grant_types_supported": ["authorization_code"],
            "code_challenge_methods_supported": ["S256"],
            "token_endpoint_auth_methods_supported": ["client_secret_post"],
            "claims_supported": ["sub", "email", "email_verified", "preferred_username", "name"],
        })

    def jwks(self) -> OidcResponse:
        return _json(200, {"keys": [dict(self._jwk)]})

    def _validate(self, query: str) -> dict | OidcResponse:
        if len(query) > 4096:
            return _json(400, {"error": "invalid_request"})
        params = dict(parse_qsl(query, keep_blank_values=True))
        client_id = params.get("client_id", "")
        redirect_uri = params.get("redirect_uri", "")
        state = params.get("state", "")
        challenge = params.get("code_challenge", "")
        nonce = params.get("nonce")
        scopes = set(params.get("scope", "").split())
        if not _safe_equal(client_id, self.options.client_id) or not _safe_equal(redirect_uri, self.options.redirect_uri):
            return _json(400, {"error": "invalid_request"})
        if (params.get("response_type") != "code" or "openid" not in scopes
                or not state or len(state) > 1024 or (nonce is not None and len(nonce) > 1024)
                or params.get("code_challenge_method") != "S256"
                or len(challenge) != 43 or not _URL_SAFE.fullmatch(challenge)):
            return _json(400, {"error": "invalid_request"})
        return {"client_id": client_id, "redirect_uri": redirect_uri, "challenge": challenge,
                "state": state, "nonce": nonce}

    def authorize(self, query: str, principal_id: str | None) -> OidcResponse:
        validated = self._validate(query)
        if isinstance(validated, OidcResponse):
            return validated
        if principal_id is None:
            pending = self._sign_pending(query)
            # Workbench can be the first surface a person opens.  Preserve its
            # signed pending authorization, then enter the ordinary OC login
            # immediately.  Returning to the Workspace shell first made its
            # bootstrap call ``resume`` while still anonymous and stranded a
            # new browser on a raw 401 response.
            return _redirect(_LOGIN_START, ("set-cookie", self._cookie(pending, PENDING_TTL_SECONDS)))
        self._prune()
        code = _b64url(secrets.token_bytes(32))
        self._codes[_digest(code)] = {
            **validated, "principal": principal_id, "expires_at": self.clock() + AUTH_CODE_TTL_SECONDS,
        }
        target = urlsplit(validated["redirect_uri"])
        existing = parse_qsl(target.query, keep_blank_values=True)
        location = urlunsplit((target.scheme, target.netloc, target.path,
                               urlencode([*existing, ("code", code), ("state", validated["state"])]), ""))
        return _redirect(location)

    def resume(self, pending_cookie: str | None, principal_id: str | None) -> OidcResponse:
        if principal_id is None:
            return _json(401, {"error": "login_required"})
        query = self._verify_pending(pending_cookie) if pending_cookie else None
        if query is None:
            return _json(400, {"error": "invalid_or_expired_authorization"})
        return _redirect(f"{self.issuer}/authorize?{query}", ("set-cookie", self._cookie("", 0)))

    def token(self, form: str) -> OidcResponse:
        params = dict(parse_qsl(form, keep_blank_values=True))
        if params.get("grant_type") != "authorization_code":
            return _json(400, {"error": "unsupported_grant_type"})
        if (not _safe_equal(params.get("client_id", ""), self.options.client_id)
                or not _safe_equal(params.get("client_secret", ""), self.options.client_secret)):
            return _json(401, {"error": "invalid_client"})
        record = self._codes.pop(_digest(params.get("code", "")), None)
        if record is None or record["expires_at"] < self.clock():
            return _json(400, {"error": "invalid_grant"})
        if (not _safe_equal(params.get("redirect_uri", ""), record["redirect_uri"])
                or not _safe_equal(params.get("client_id", ""), record["client_id"])):
            return _json(400, {"error": "invalid_grant"})
        verifier = params.get("code_verifier", "")
        if (not _URL_SAFE.fullmatch(verifier) or not 43 <= len(verifier) <= 128
                or not _safe_equal(_digest(verifier), record["challenge"])):
            return _json(400, {"error": "invalid_grant"})
        now = int(self.clock())
        principal = record["principal"]
        claims = {
            "iss": self.issuer,
            "sub": f"urn:one-creator:account:{principal}",
            "aud": self.options.client_id,
            "iat": now,
            "exp": now + ID_TOKEN_TTL_SECONDS,
            "auth_time": now,
            "email": f"{principal}@{self.options.identity_domain}",
            "email_verified": True,
            "preferred_username": principal,
            "name": principal,
        }
        if record["nonce"]:
            claims["nonce"] = record["nonce"]
        return _json(200, {
            "access_token": _b64url(secrets.token_bytes(32)),
            "token_type": "Bearer",
            "expires_in": ID_TOKEN_TTL_SECONDS,
            "id_token": self._sign_jwt(claims),
        })

    def workbench_start(self) -> OidcResponse:
        return _redirect(f"{self.options.workbench_url}/auth/login?" + urlencode({"return_to": "/auth/oc-complete"}))

    # Internals ------------------------------------------------------------

    def _sign_jwt(self, claims: dict) -> str:
        header = _b64url(json.dumps({"alg": "RS256", "typ": "JWT", "kid": self._key_id},
                                    separators=(",", ":")).encode())
        payload = _b64url(json.dumps(claims, separators=(",", ":")).encode())
        signing_input = f"{header}.{payload}".encode("ascii")
        signature = self._private_key.sign(signing_input, padding.PKCS1v15(), hashes.SHA256())
        return f"{header}.{payload}.{_b64url(signature)}"

    def _sign_pending(self, query: str) -> str:
        payload = _b64url(json.dumps({"query": query, "expiresAt": int((self.clock() + PENDING_TTL_SECONDS) * 1000)},
                                     separators=(",", ":")).encode())
        signature = _b64url(hmac.new(self._pending_secret, payload.encode("ascii"), hashlib.sha256).digest())
        return f"{payload}.{signature}"

    def _verify_pending(self, value: str) -> str | None:
        parts = value.split(".")
        if len(parts) != 2 or not all(parts):
            return None
        payload, signature = parts
        expected = _b64url(hmac.new(self._pending_secret, payload.encode("ascii"), hashlib.sha256).digest())
        if not _safe_equal(signature, expected):
            return None
        try:
            parsed = json.loads(_b64url_decode(payload).decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return None
        if (not isinstance(parsed, dict) or not isinstance(parsed.get("query"), str)
                or not isinstance(parsed.get("expiresAt"), (int, float))
                or parsed["expiresAt"] < self.clock() * 1000):
            return None
        return parsed["query"]

    def _prune(self) -> None:
        now = self.clock()
        for key in [key for key, value in self._codes.items() if value["expires_at"] < now]:
            self._codes.pop(key, None)
        if len(self._codes) >= MAX_CODES:
            self._codes.clear()


__all__ = ["OidcProvider", "OidcProviderOptions", "OidcResponse"]
