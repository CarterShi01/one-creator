"""Signed outbound sharing transport. It never follows redirects or uploads drafts."""

from __future__ import annotations

import base64
from collections.abc import Callable, Mapping
import hashlib
import ipaddress
import json
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request

from oc_app.platform.resource_package import MAX_PACKAGE_BYTES

from ..api.sharing import SharingTransportError


_RESPONSE_BYTES = 12 * 1024 * 1024


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def signing_message(method: str, path: str, timestamp: str, nonce: str, body: bytes) -> bytes:
    return "\n".join((
        "oc.sharing-request/1", method, path, timestamp, nonce,
        hashlib.sha256(body).hexdigest(),
    )).encode("utf-8")


def _origin(value: str, *, allow_loopback: bool = False) -> str:
    parsed = urllib.parse.urlsplit(value)
    if (parsed.username or parsed.password or parsed.path not in {"", "/"}
            or parsed.query or parsed.fragment or not parsed.hostname
            or (parsed.scheme != "https" and not (
                allow_loopback and parsed.scheme == "http"
                and parsed.hostname in {"localhost", "127.0.0.1", "::1"}))):
        raise ValueError("official_sharing_origin_must_be_https")
    host = parsed.hostname.lower()
    try:
        host.encode("ascii")
    except UnicodeEncodeError as error:
        raise ValueError("official_sharing_origin_requires_ascii_idna_hostname") from error
    if ":" in host:
        host = f"[{ipaddress.IPv6Address(host).compressed}]"
    port = parsed.port
    suffix = f":{port}" if port is not None and port != (443 if parsed.scheme == "https" else 80) else ""
    return f"{parsed.scheme}://{host}{suffix}"


class SignedSharingClient:
    def __init__(
        self, *, origin: str, instance_id: str, account: Mapping[str, str],
        signer: Callable[[bytes], bytes], allow_loopback: bool = False,
        clock: Callable[[], float] = time.time, timeout_seconds: int = 120,
    ):
        if type(timeout_seconds) is not int or not 1 <= timeout_seconds <= 300:
            raise ValueError("official_sharing_timeout_must_be_1_to_300_seconds")
        self.origin = _origin(origin, allow_loopback=allow_loopback)
        self.instance_id = instance_id
        self.account = dict(account)
        self.signer = signer
        self.clock = clock
        self.timeout_seconds = timeout_seconds
        self._opener = urllib.request.build_opener(_NoRedirect())

    def request(self, method: str, endpoint: str, *, query: Mapping[str, str] | None = None,
                payload: dict | None = None) -> dict:
        if method not in {"GET", "POST"} or not endpoint.startswith("/api/sharing/"):
            raise ValueError("official_sharing_endpoint_invalid")
        path = endpoint + ("?" + urllib.parse.urlencode(sorted(query.items())) if query else "")
        raw = (b"" if payload is None else json.dumps(
            payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False,
        ).encode("utf-8"))
        if len(raw) > _RESPONSE_BYTES:
            raise ValueError("official_sharing_request_too_large")
        timestamp = str(int(self.clock()))
        nonce = secrets.token_urlsafe(24)
        signature = base64.urlsafe_b64encode(
            self.signer(signing_message(method, path, timestamp, nonce, raw)),
        ).decode("ascii").rstrip("=")
        request = urllib.request.Request(
            self.origin + path, data=raw if method == "POST" else None, method=method,
            headers={
                "accept": "application/json", "content-type": "application/json",
                "x-oc-instance-id": self.instance_id, "x-oc-timestamp": timestamp,
                "x-oc-nonce": nonce, "x-oc-signature": signature,
            },
        )
        try:
            with self._opener.open(request, timeout=self.timeout_seconds) as response:
                body = response.read(_RESPONSE_BYTES + 1)
        except urllib.error.HTTPError as error:
            body = error.read(4096)
            try:
                detail = json.loads(body).get("error", "request_refused")
            except (UnicodeDecodeError, json.JSONDecodeError, AttributeError):
                detail = "request_refused"
            raise SharingTransportError(
                f"official_sharing_{error.code}: {str(detail)[:200]}",
                uncertain=method == "POST" and (error.code >= 500 or 300 <= error.code < 400),
                status_code=error.code,
            ) from error
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            raise SharingTransportError(
                f"official_sharing_unreachable: {type(error).__name__}",
                uncertain=method == "POST",
            ) from error
        if len(body) > _RESPONSE_BYTES:
            raise SharingTransportError("official_sharing_response_too_large", uncertain=method == "POST")
        try:
            value = json.loads(body)
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise SharingTransportError("official_sharing_response_invalid", uncertain=method == "POST") from error
        if not isinstance(value, dict):
            raise SharingTransportError("official_sharing_response_invalid", uncertain=method == "POST")
        return value

    def status(self) -> dict:
        value = self.request("GET", "/api/sharing/status")
        if value.get("enabled") is False:
            return value
        account = value.get("account")
        if (value.get("enabled") is not True or not isinstance(account, dict)
                or account.get("id") != self.account["owner_id"]
                or value.get("instance_id") != self.instance_id):
            raise SharingTransportError("official_sharing_binding_mismatch_or_disabled")
        return value

    def send(self, payload: dict) -> dict:
        result = self.request("POST", "/api/sharing/send", payload=payload)
        item = result.get("item")
        if (not isinstance(item, dict) or not isinstance(item.get("id"), str)
                or item.get("sender_account_id") != self.account["owner_id"]
                or item.get("intent_id") != payload["intent_id"]
                or item.get("package_digest") != payload["package_digest"]
                or item.get("recipients") != payload["recipients"]):
            raise SharingTransportError("official_sharing_send_result_invalid", uncertain=True)
        self._check_share_url(item, uncertain=True)
        return result

    def send_status(self, intent_id: str) -> dict:
        value = self.request("GET", "/api/sharing/send-status", query={"intent_id": intent_id})
        if value.get("state") not in {"accepted", "not_found"}:
            raise SharingTransportError("official_sharing_send_status_invalid")
        if value["state"] == "accepted":
            self._check_share_url(value.get("item"), uncertain=True)
        return value

    def mailbox(self, folder: str, cursor: str | None = None) -> dict:
        query = {"folder": folder}
        if cursor:
            query["cursor"] = cursor
        value = self.request("GET", "/api/sharing/mailbox", query=query)
        if (value.get("schema") != "oc.share-mailbox/1" or value.get("folder") != folder
                or not isinstance(value.get("items"), list) or len(value["items"]) > 100
                or value.get("next_cursor") is not None
                and not isinstance(value.get("next_cursor"), str)):
            raise SharingTransportError("official_sharing_mailbox_invalid")
        for item in value["items"]:
            self._check_share_url(item)
        return value

    def item(self, share_id: str) -> dict:
        value = self.request("GET", "/api/sharing/item", query={"share_id": share_id})
        if not isinstance(value.get("item"), dict) or value["item"].get("id") != share_id:
            raise SharingTransportError("official_sharing_item_invalid")
        self._check_share_url(value["item"])
        return value

    def _check_share_url(self, item: object, *, uncertain: bool = False) -> None:
        if not isinstance(item, dict):
            raise SharingTransportError("official_sharing_item_invalid", uncertain=uncertain)
        if "share_url" not in item:
            return
        share_id = item.get("id")
        if (not isinstance(share_id, str)
                or item["share_url"] != self.origin + "/share/" + urllib.parse.quote(share_id, safe="")):
            raise SharingTransportError("official_sharing_link_origin_mismatch", uncertain=uncertain)

    def package(self, share_id: str) -> bytes:
        value = self.request("GET", "/api/sharing/package", query={"share_id": share_id})
        try:
            raw = base64.b64decode(value["package_base64"], validate=True)
        except (KeyError, ValueError, TypeError) as error:
            raise SharingTransportError("official_sharing_package_invalid") from error
        if (len(raw) > MAX_PACKAGE_BYTES or value.get("size") != len(raw)
                or value.get("digest") != hashlib.sha256(raw).hexdigest()):
            raise SharingTransportError("official_sharing_package_integrity_failed")
        return raw

    def revoke(self, share_id: str) -> dict:
        return self.request("POST", "/api/sharing/revoke", payload={"share_id": share_id})


__all__ = ["SharingTransportError", "SignedSharingClient", "signing_message"]
