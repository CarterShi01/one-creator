"""Environment configuration for the browser and application session surface."""

from __future__ import annotations

import base64
import os
from collections.abc import Mapping
from dataclasses import dataclass

from .handoff import load_verification_key, origin_of


def _env(environ: Mapping[str, str], name: str) -> str:
    return str(environ.get(name, "") or "").strip()


@dataclass(frozen=True, slots=True)
class HandoffIdentityConfig:
    """This Instance's binding to the official identity handoff."""

    official_origin: str
    public_origin: str
    instance_id: str
    instance_public_key_thumbprint: str
    verification_public_key_pem: str
    identity_issuer: str | None = None


@dataclass(frozen=True, slots=True)
class SessionConfig:
    cookie_secure: bool = True
    handoff: HandoffIdentityConfig | None = None
    bypass_token: str | None = None
    public_origin: str | None = None
    official_origin: str | None = None
    allowed_browser_origins: tuple[str, ...] = ()

    @property
    def login_enabled(self) -> bool:
        return self.handoff is not None

    @classmethod
    def from_environment(cls, environ: Mapping[str, str] | None = None) -> "SessionConfig":
        env = os.environ if environ is None else environ
        provider = _env(env, "OC_IDENTITY_PROVIDER")
        if provider not in {"", "home_handoff"}:
            raise RuntimeError("OC_IDENTITY_PROVIDER must be home_handoff or unset")
        public = _env(env, "OC_PRIVATE_PUBLIC_ORIGIN")
        official = _env(env, "OC_OFFICIAL_HOME_ORIGIN")
        handoff = None
        if provider == "home_handoff":
            missing = [name for name in (
                "OC_OFFICIAL_HOME_ORIGIN", "OC_PRIVATE_PUBLIC_ORIGIN", "CONTEXTOCTOPUS_INSTANCE_ID",
                "CONTEXTOCTOPUS_INSTANCE_KEY_THUMBPRINT", "OC_HOME_HANDOFF_VERIFY_PUBLIC_KEY_B64",
            ) if not _env(env, name)]
            if missing:
                raise RuntimeError(
                    "OC_IDENTITY_PROVIDER=home_handoff requires " + ", ".join(missing)
                )
            instance_id = _env(env, "CONTEXTOCTOPUS_INSTANCE_ID")
            thumbprint = _env(env, "CONTEXTOCTOPUS_INSTANCE_KEY_THUMBPRINT")
            import re
            if (not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._~-]{2,95}", instance_id)
                    or not re.fullmatch(r"[a-f0-9]{64}", thumbprint)):
                raise RuntimeError("private identity handoff binding is invalid")
            pem = base64.b64decode(_env(env, "OC_HOME_HANDOFF_VERIFY_PUBLIC_KEY_B64")).decode("utf-8")
            load_verification_key(pem)
            handoff = HandoffIdentityConfig(
                official_origin=origin_of(official),
                public_origin=origin_of(public, allow_loopback_http=True),
                instance_id=instance_id,
                instance_public_key_thumbprint=thumbprint,
                verification_public_key_pem=pem,
                identity_issuer=_env(env, "OC_IDENTITY_ISSUER") or None,
            )
        bypass = None
        if _env(env, "OC_LOGIN_BYPASS") == "1" and _env(env, "OC_LOGIN_BYPASS_PRINCIPAL_TOKEN"):
            host = _env(env, "OC_APP_HOST") or "127.0.0.1"
            if host in {"127.0.0.1", "localhost", "::1"}:
                bypass = _env(env, "OC_LOGIN_BYPASS_PRINCIPAL_TOKEN")
        allowed = tuple(
            item.strip().rstrip("/")
            for item in _env(env, "OC_APP_ALLOWED_ORIGINS").split(",") if item.strip()
        )
        if public:
            allowed = (public.rstrip("/"), *allowed)
        return cls(
            cookie_secure=_env(env, "OC_COOKIE_SECURE") != "0",
            handoff=handoff,
            bypass_token=bypass,
            public_origin=public.rstrip("/") or None,
            official_origin=official.rstrip("/") or None,
            allowed_browser_origins=allowed,
        )


__all__ = ["HandoffIdentityConfig", "SessionConfig"]
