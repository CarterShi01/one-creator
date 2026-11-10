"""Connect this machine's Sprite to a central OC with a one-time code.

The same device authorization OC already uses for ``oc enroll`` (PKCE, the
person approves in OC, the page shows a code to paste back), with the request
kind ``sprite``.  The machine's client credential then issues one MCP
credential per Agent kind the Sprite will drive.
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
        "invalid_agent": "这个 OC 版本还不认识 OC 小精灵，请先升级 OC",
        "invalid_authorization_code": "授权码不对或已用过，请重新运行 oc-sprite connect",
        "expired": "授权已过期，请重新运行 oc-sprite connect",
    }
    return RuntimeError(f"{action}失败：{hints.get(detail, detail or str(error))}")


def start(config: Config, paths: Paths) -> PendingLink:
    """Ask OC for a one-time code that the person approves in OC."""

    verifier, challenge = pkce_pair()
    try:
        value = json_request("POST", config.oc_url + "/v1/account/device-authorizations", body={
            "agent": "sprite", "machine_ref": config.machine_ref,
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


def finish(link: PendingLink, authorization_code: str, config: Config, paths: Paths,
           agents: list[str]) -> dict:
    """Exchange the approved code and issue one MCP credential per Agent kind."""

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
    issued = {}
    for agent in agents:
        issued[agent] = issue_hand(link.oc_url, client, link.machine_ref, agent, credentials)
    config.oc_url = link.oc_url
    config.machine_ref = link.machine_ref
    config.machine_label = link.machine_label
    config.principal_ref = str(value.get("principal_ref") or "")
    config.agents = list(agents)
    config.save(paths)
    paths.pending_link.unlink(missing_ok=True)
    return {"principal_ref": config.principal_ref, "agents": sorted(issued)}


def issue_hand(oc_url: str, client_token: str, machine_ref: str, agent: str,
               credentials: Credentials) -> str:
    """Issue the MCP credential one Agent kind's sessions and this Sprite share."""

    label = f"{machine_slug(machine_ref.removeprefix('machine://'))[:30]}-sprite-{agent}"
    try:
        value = json_request("POST", oc_url + "/v1/account/hands",
                             headers={"Authorization": "Bearer " + client_token},
                             body={"label": label, "engine": "mcp"})
    except HttpError as error:
        raise _fail(error, f"为 {agent} 签发凭据") from None
    token = str((value or {}).get("token") or "") if isinstance(value, dict) else ""
    if not token:
        raise RuntimeError(f"OC 没有返回 {agent} 的凭据")
    credentials.put("hand-" + agent, token)
    return label


__all__ = ["PendingLink", "finish", "issue_hand", "pkce_pair", "start"]
