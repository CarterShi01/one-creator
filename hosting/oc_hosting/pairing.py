"""Connect hosting on this computer to the person's OC with a one-time code.

The usual path spends a one-time install code the OC application (or the OC
page) got for this computer. The fallback is the device authorization OC uses
for ``oc enroll`` (PKCE, the person approves in OC, the page shows a code to
paste back) with the request kind ``hosting``; the computer's client
credential then issues its one MCP credential.
"""

from __future__ import annotations

import base64
import hashlib
import json
import secrets
import time
from dataclasses import dataclass

from .config import Config, Credentials, Paths, machine_slug, write_private
from .http import HttpError, json_request

_VERIFIER_ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~"


def pkce_pair() -> tuple[str, str]:
    verifier = "".join(secrets.choice(_VERIFIER_ALPHABET) for _ in range(64))
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")
    return verifier, challenge


@dataclass
class PendingLink:
    oc_url: str
    user_code: str
    verification_url: str
    verifier: str
    machine_ref: str
    machine_label: str
    expires_at: float

    def save(self, paths: Paths) -> None:
        write_private(paths.pending_link, json.dumps(self.__dict__, indent=2) + "\n")

    @classmethod
    def load(cls, paths: Paths) -> "PendingLink | None":
        if not paths.pending_link.is_file():
            return None
        try:
            value = cls(**json.loads(paths.pending_link.read_text(encoding="utf-8")))
        except (TypeError, ValueError):
            return None
        return value if value.expires_at > time.time() else None


def _fail(error: HttpError, action: str) -> RuntimeError:
    detail = error.detail()
    hints = {
        "rate_limited": "请求太频繁，请稍后再试",
        "invalid_agent": "这个 OC 版本还不支持托管，请先升级 OC",
        "unsupported_agent": "这个 OC 版本还不支持托管，请先升级 OC",
        "invalid_authorization_code": "授权码不对或已用过，请重新运行 oc-hosting connect",
        "expired": "授权已过期，请重新运行 oc-hosting connect",
    }
    return RuntimeError(f"{action}失败：{hints.get(detail, detail or str(error))}")


def start(config: Config, paths: Paths) -> PendingLink:
    """Ask OC for a one-time code that the person approves in OC."""

    verifier, challenge = pkce_pair()
    try:
        value = json_request("POST", config.oc_url + "/v1/account/device-authorizations", body={
            "agent": "hosting", "machine_ref": config.machine_ref,
            "machine_label": config.machine_label, "code_challenge": challenge,
        })
    except HttpError as error:
        raise _fail(error, "申请接入码") from None
    if not isinstance(value, dict) or not value.get("user_code"):
        raise RuntimeError("OC 没有返回接入码")
    link = PendingLink(
        oc_url=config.oc_url, user_code=str(value["user_code"]),
        verification_url=str(value.get("verification_uri_complete")
                             or value.get("verification_uri") or config.oc_url + "/link"),
        verifier=verifier, machine_ref=str(value.get("machine_ref") or config.machine_ref),
        machine_label=str(value.get("machine_label") or config.machine_label),
        expires_at=time.time() + int(value.get("expires_in") or 600),
    )
    link.save(paths)
    return link


def _connected(config: Config, paths: Paths, *, oc_url: str, machine_ref: str,
               machine_label: str, principal_ref: str, token: str) -> dict:
    Credentials(paths).put("machine", token)
    config.oc_url, config.machine_ref, config.machine_label = oc_url, machine_ref, machine_label
    config.principal_ref = principal_ref
    config.save(paths)
    paths.pending_link.unlink(missing_ok=True)
    return {"principal_ref": principal_ref, "machine_ref": machine_ref}


def register(oc_url: str, code: str, config: Config, paths: Paths) -> dict:
    """Spend the one-time install code a signed-in person got in OC (the usual path)."""

    try:
        value = json_request(
            "POST", oc_url + "/v1/account/hosting/register",
            headers={"Authorization": "Bearer " + code.strip()},
            body={"machine_ref": config.machine_ref, "machine_label": config.machine_label},
        )
    except HttpError as error:
        if error.status == 401:
            raise RuntimeError("安装码无效、已过期或已经用过；请在 OC 里重新「添加机器」") from None
        raise _fail(error, "注册这台机器") from None
    token = str((value or {}).get("token") or "") if isinstance(value, dict) else ""
    if not token:
        raise RuntimeError("OC 没有返回这台机器的凭据")
    return _connected(config, paths, oc_url=oc_url, machine_ref=str(value.get("machine_ref")),
                      machine_label=config.machine_label,
                      principal_ref=str(value.get("principal_ref") or ""), token=token)


def finish(link: PendingLink, authorization_code: str, config: Config, paths: Paths) -> dict:
    """Device-code fallback: exchange the approved code, then issue the machine credential."""

    code = authorization_code.strip().upper()
    try:
        value = json_request(
            "POST", link.oc_url + "/v1/account/device-authorizations/exchange",
            body={"authorization_code": code, "code_verifier": link.verifier},
        )
    except HttpError as error:
        raise _fail(error, "换取凭据") from None
    client = str((value or {}).get("client_credential") or "") if isinstance(value, dict) else ""
    if not client:
        raise RuntimeError("OC 没有返回这台机器的凭据")
    credentials = Credentials(paths)
    credentials.put("client", client)
    label = f"{machine_slug(link.machine_ref.removeprefix('machine://'))[:37]}-hosting"
    try:
        issued = json_request("POST", link.oc_url + "/v1/account/hands",
                              headers={"Authorization": "Bearer " + client},
                              body={"label": label, "engine": "mcp"})
    except HttpError as error:
        raise _fail(error, "签发本机凭据") from None
    token = str((issued or {}).get("token") or "") if isinstance(issued, dict) else ""
    if not token:
        raise RuntimeError("OC 没有返回这台机器的凭据")
    return _connected(config, paths, oc_url=link.oc_url, machine_ref=link.machine_ref,
                      machine_label=link.machine_label,
                      principal_ref=str(value.get("principal_ref") or ""), token=token)


__all__ = ["PendingLink", "finish", "pkce_pair", "register", "start"]
