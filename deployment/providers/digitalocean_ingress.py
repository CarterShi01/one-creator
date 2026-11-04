"""Verify the managed DigitalOcean ingress without owning cloud credentials."""

from __future__ import annotations

import datetime
import hashlib
import http.client
import ipaddress
import json
import os
import ssl
import stat
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any, Protocol

from cryptography import x509
from cryptography.hazmat.primitives import hashes

from deployment.timestamps import validate_utc_timestamp

METADATA_IPV4_URL = (
    "http://169.254.169.254/metadata/v1/interfaces/public/0/ipv4/address"
)
INGRESS_PLAN_SCHEMA = "contextoctopus.digitalocean-ingress-plan/1"
INGRESS_PREPARED_SCHEMA = "contextoctopus.managed-ingress-prepared/1"
INGRESS_READY_SCHEMA = "contextoctopus.managed-ingress-ready/1"
INGRESS_TLS_ROOT = "/var/lib/contextoctopus-ingress/tls"
INGRESS_CADDY_ADMIN = "unix//run/contextoctopus-caddy/admin.sock"
_MAX_METADATA_BYTES = 64
_MAX_CERTIFICATE_BYTES = 64 * 1024
_MAX_PROBE_BYTES = 4 * 1024
_MAX_RECEIPT_BYTES = 64 * 1024
_HASH_LENGTH = 64


class DigitalOceanIngressError(RuntimeError):
    """The provider ingress cannot establish the reviewed trust boundary."""


class Response(Protocol):
    status: int

    def read(self, size: int = -1) -> bytes: ...

    def close(self) -> None: ...

    def geturl(self) -> str: ...


class Opener(Protocol):
    def __call__(self, request: urllib.request.Request, *, timeout: int) -> Response: ...


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _default_open(request: urllib.request.Request, *, timeout: int) -> Response:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect)
    return opener.open(request, timeout=timeout)


def _public_ipv4(value: Any) -> str:
    if not isinstance(value, str) or not value or value != value.strip():
        raise DigitalOceanIngressError("DigitalOcean public IPv4 is invalid")
    try:
        address = ipaddress.ip_address(value)
    except ValueError as error:
        raise DigitalOceanIngressError("DigitalOcean public IPv4 is invalid") from error
    if not isinstance(address, ipaddress.IPv4Address) or not address.is_global:
        raise DigitalOceanIngressError("DigitalOcean public IPv4 must be globally routable")
    return str(address)


def discover_public_ipv4(*, opener: Opener = _default_open) -> str:
    """Read only the exact link-local metadata field with no proxy or redirect."""
    request = urllib.request.Request(
        METADATA_IPV4_URL,
        headers={"accept": "text/plain", "user-agent": "ContextOctopus-FirstBoot/1"},
        method="GET",
    )
    try:
        response = opener(request, timeout=3)
    except (OSError, TimeoutError, urllib.error.URLError) as error:
        raise DigitalOceanIngressError("DigitalOcean metadata is unreachable") from error
    try:
        if response.status != 200 or response.geturl() != METADATA_IPV4_URL:
            raise DigitalOceanIngressError("DigitalOcean metadata response was rejected")
        raw = response.read(_MAX_METADATA_BYTES + 1)
    finally:
        response.close()
    if len(raw) > _MAX_METADATA_BYTES:
        raise DigitalOceanIngressError("DigitalOcean metadata response is too large")
    try:
        value = raw.decode("ascii").strip()
    except UnicodeDecodeError as error:
        raise DigitalOceanIngressError("DigitalOcean metadata response is invalid") from error
    return _public_ipv4(value)


def render_caddy_config(public_ipv4: str) -> str:
    """Render the only accepted host ingress: explicit IP TLS to loopback edge."""
    address = _public_ipv4(public_ipv4)
    return f"""{{
	admin {INGRESS_CADDY_ADMIN}
	auto_https off
	persist_config off
	servers :443 {{
		protocols h1 h2
	}}
}}

https://{address} {{
	tls {INGRESS_TLS_ROOT}/fullchain.pem {INGRESS_TLS_ROOT}/privkey.pem
	reverse_proxy 127.0.0.1:8787
	header {{
		Strict-Transport-Security \"max-age=31536000\"
		X-Content-Type-Options \"nosniff\"
		Referrer-Policy \"no-referrer\"
	}}
}}
"""


def managed_ingress_plan(public_ipv4: str) -> dict[str, Any]:
    """Describe fixed certificate and edge preparation; perform no mutation."""
    address = _public_ipv4(public_ipv4)
    return {
        "schema": INGRESS_PLAN_SCHEMA,
        "provider": "digitalocean",
        "target": "recommended-cloud",
        "public_ipv4": address,
        "public_origin": f"https://{address}",
        "upstream": "http://127.0.0.1:8787",
        "certificate": {
            "client": "certbot>=5.4",
            "profile": "shortlived",
            "renewal_required": True,
            "argv": [
                "certbot", "certonly", "--non-interactive", "--agree-tos",
                "--register-unsafely-without-email", "--preferred-profile",
                "shortlived", "--standalone", "--http-01-port", "80",
                "--ip-address", address,
            ],
        },
        "caddy_config": render_caddy_config(address),
        "actions_applied": False,
    }


def _certificate_observation(
    certificate_pem: bytes,
    public_ipv4: str,
    *,
    now: datetime.datetime,
) -> dict[str, str]:
    address = ipaddress.ip_address(_public_ipv4(public_ipv4))
    if (
        not isinstance(certificate_pem, bytes)
        or not certificate_pem
        or len(certificate_pem) > _MAX_CERTIFICATE_BYTES
        or certificate_pem.count(b"-----BEGIN CERTIFICATE-----") != 1
    ):
        raise DigitalOceanIngressError("managed ingress leaf certificate is invalid")
    if now.tzinfo is None or now.utcoffset() is None:
        raise DigitalOceanIngressError("certificate observation time must be timezone-aware")
    try:
        certificate = x509.load_pem_x509_certificate(certificate_pem)
        alternative_names = certificate.extensions.get_extension_for_class(
            x509.SubjectAlternativeName,
        ).value
    except (ValueError, x509.ExtensionNotFound) as error:
        raise DigitalOceanIngressError("managed ingress leaf certificate is invalid") from error
    ips = set(alternative_names.get_values_for_type(x509.IPAddress))
    dns_names = alternative_names.get_values_for_type(x509.DNSName)
    not_before_value = getattr(certificate, "not_valid_before_utc", None)
    not_after_value = getattr(certificate, "not_valid_after_utc", None)
    not_before = (
        not_before_value
        if isinstance(not_before_value, datetime.datetime)
        else certificate.not_valid_before.replace(tzinfo=datetime.UTC)
    )
    not_after = (
        not_after_value
        if isinstance(not_after_value, datetime.datetime)
        else certificate.not_valid_after.replace(tzinfo=datetime.UTC)
    )
    remaining = not_after - now.astimezone(datetime.UTC)
    if (
        ips != {address}
        or dns_names
        or certificate.issuer == certificate.subject
        or now.astimezone(datetime.UTC) < not_before
        or remaining <= datetime.timedelta(hours=24)
        or remaining > datetime.timedelta(days=8)
    ):
        raise DigitalOceanIngressError("managed ingress certificate does not match the public IP")
    return {
        "sha256": certificate.fingerprint(hashes.SHA256()).hex(),
        "not_before": not_before.isoformat().replace("+00:00", "Z"),
        "not_after": not_after.isoformat().replace("+00:00", "Z"),
    }


def prepared_ingress_receipt(
    *,
    public_ipv4: str,
    certificate_pem: bytes,
    caddy_config: str,
    renewal_timer_active: bool,
    observed_at: str,
    now: datetime.datetime,
) -> dict[str, Any]:
    """Prove TLS files and exact proxy configuration before runtime install."""
    address = _public_ipv4(public_ipv4)
    try:
        validate_utc_timestamp(observed_at, "observed_at")
    except ValueError as error:
        raise DigitalOceanIngressError("managed ingress observation time is invalid") from error
    expected = render_caddy_config(address)
    if caddy_config != expected:
        raise DigitalOceanIngressError("managed ingress Caddy configuration is not reviewed")
    if renewal_timer_active is not True:
        raise DigitalOceanIngressError("managed ingress certificate renewal is inactive")
    certificate = _certificate_observation(certificate_pem, address, now=now)
    document = {
        "schema": INGRESS_PREPARED_SCHEMA,
        "provider": "digitalocean",
        "target": "recommended-cloud",
        "phase": "prepared",
        "public_ipv4": address,
        "public_origin": f"https://{address}",
        "upstream": "http://127.0.0.1:8787",
        "certificate": certificate,
        "caddy_config_sha256": hashlib.sha256(caddy_config.encode()).hexdigest(),
        "renewal_timer_active": True,
        "observed_at": observed_at,
    }
    return validate_prepared_ingress_receipt(document, now=now)


def _utc(value: Any, label: str) -> datetime.datetime:
    try:
        validated = validate_utc_timestamp(value, label)
        return datetime.datetime.fromisoformat(validated.removesuffix("Z") + "+00:00")
    except ValueError as error:
        raise DigitalOceanIngressError(f"managed ingress {label} is invalid") from error


def validate_prepared_ingress_receipt(
    document: Any,
    *,
    now: datetime.datetime | None = None,
    require_fresh: bool = True,
) -> dict[str, Any]:
    """Validate one secret-free prepared receipt at a process boundary."""
    required = {
        "schema", "provider", "target", "phase", "public_ipv4", "public_origin",
        "upstream", "certificate", "caddy_config_sha256", "renewal_timer_active",
        "observed_at",
    }
    if not isinstance(document, dict) or set(document) != required:
        raise DigitalOceanIngressError("managed ingress prepared receipt is invalid")
    address = _public_ipv4(document.get("public_ipv4"))
    certificate = document.get("certificate")
    if (
        document.get("schema") != INGRESS_PREPARED_SCHEMA
        or document.get("provider") != "digitalocean"
        or document.get("target") != "recommended-cloud"
        or document.get("phase") != "prepared"
        or document.get("public_origin") != f"https://{address}"
        or document.get("upstream") != "http://127.0.0.1:8787"
        or document.get("renewal_timer_active") is not True
        or not isinstance(document.get("caddy_config_sha256"), str)
        or len(document["caddy_config_sha256"]) != _HASH_LENGTH
        or any(character not in "0123456789abcdef" for character in document["caddy_config_sha256"])
        or not isinstance(certificate, dict)
        or set(certificate) != {"sha256", "not_before", "not_after"}
        or not isinstance(certificate.get("sha256"), str)
        or len(certificate["sha256"]) != _HASH_LENGTH
        or any(character not in "0123456789abcdef" for character in certificate["sha256"])
    ):
        raise DigitalOceanIngressError("managed ingress prepared receipt is invalid")
    observed = _utc(document.get("observed_at"), "observed_at")
    not_before = _utc(certificate.get("not_before"), "certificate not_before")
    not_after = _utc(certificate.get("not_after"), "certificate not_after")
    reference = now or datetime.datetime.now(datetime.UTC)
    if reference.tzinfo is None or reference.utcoffset() is None:
        raise DigitalOceanIngressError("managed ingress validation time must be timezone-aware")
    reference = reference.astimezone(datetime.UTC)
    if (
        not_before > observed
        or observed > not_after
        or not_after - observed > datetime.timedelta(days=8)
        or (require_fresh and (
            observed > reference + datetime.timedelta(minutes=1)
            or reference - observed > datetime.timedelta(minutes=30)
            or not_after - reference <= datetime.timedelta(hours=24)
        ))
    ):
        raise DigitalOceanIngressError("managed ingress prepared receipt is stale")
    return dict(document)


def prepared_receipt_digest(document: Any) -> str:
    """Return the canonical receipt digest used to bind doctor to install."""
    validated = validate_prepared_ingress_receipt(document, require_fresh=False)
    payload = json.dumps(validated, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(payload).hexdigest()


def write_prepared_ingress_receipt(
    path: Path,
    document: Any,
    *,
    now: datetime.datetime | None = None,
) -> None:
    """Write one owner-private prepared receipt without overwrite or symlink use."""
    destination = path
    validated = validate_prepared_ingress_receipt(document, now=now)
    if not destination.is_absolute() or destination == Path("/"):
        raise DigitalOceanIngressError("managed ingress receipt path must be absolute")
    try:
        parent = destination.parent.lstat()
    except OSError as error:
        raise DigitalOceanIngressError("managed ingress receipt parent is unavailable") from error
    if (
        not stat.S_ISDIR(parent.st_mode)
        or parent.st_uid != os.geteuid()
        or stat.S_IMODE(parent.st_mode) != 0o700
        or destination.exists()
        or destination.is_symlink()
    ):
        raise DigitalOceanIngressError("managed ingress receipt destination is unsafe")
    payload = (json.dumps(validated, sort_keys=True, indent=2) + "\n").encode()
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        descriptor = os.open(destination, flags, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(destination, 0o600, follow_symlinks=False)
        parent_descriptor = os.open(destination.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(parent_descriptor)
        finally:
            os.close(parent_descriptor)
    except OSError as error:
        raise DigitalOceanIngressError("managed ingress receipt cannot be written") from error


def load_prepared_ingress_receipt(
    path: Path,
    *,
    now: datetime.datetime | None = None,
) -> dict[str, Any]:
    """Load one fresh owner-private receipt supplied to doctor and installer."""
    source = path
    if not source.is_absolute():
        raise DigitalOceanIngressError("managed ingress receipt path must be absolute")
    flags = os.O_RDONLY
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        descriptor = os.open(source, flags)
        with os.fdopen(descriptor, "rb") as stream:
            info = os.fstat(stream.fileno())
            if not (
                stat.S_ISREG(info.st_mode)
                and info.st_uid == os.geteuid()
                and info.st_nlink == 1
                and stat.S_IMODE(info.st_mode) == 0o600
                and info.st_size <= _MAX_RECEIPT_BYTES
            ):
                raise DigitalOceanIngressError(
                    "managed ingress receipt must be owner-only",
                )
            payload = stream.read(_MAX_RECEIPT_BYTES + 1)
            if len(payload) > _MAX_RECEIPT_BYTES:
                raise DigitalOceanIngressError(
                    "managed ingress receipt must be owner-only",
                )
            document = json.loads(payload)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise DigitalOceanIngressError("managed ingress receipt is unreadable") from error
    return validate_prepared_ingress_receipt(document, now=now)


def _ready_ingress_receipt(
    prepared: dict[str, Any],
    *,
    status: int,
    final_url: str,
    peer_certificate_sha256: str,
    probed_at: str,
) -> dict[str, Any]:
    """Bind a public trusted HTTPS observation to the prepared ingress bytes."""
    probe_time = _utc(probed_at, "probed_at")
    prepared = validate_prepared_ingress_receipt(prepared, now=probe_time)
    expected_url = prepared["public_origin"] + "/healthz"
    fingerprint = prepared["certificate"].get("sha256")
    if (
        status != 200
        or final_url != expected_url
        or not isinstance(fingerprint, str)
        or peer_certificate_sha256 != fingerprint
    ):
        raise DigitalOceanIngressError("managed ingress public HTTPS probe failed")
    return {
        "schema": INGRESS_READY_SCHEMA,
        "provider": "digitalocean",
        "target": "recommended-cloud",
        "phase": "ready",
        "public_ipv4": prepared["public_ipv4"],
        "public_origin": prepared["public_origin"],
        "upstream": prepared["upstream"],
        "certificate_sha256": fingerprint,
        "caddy_config_sha256": prepared["caddy_config_sha256"],
        "renewal_timer_active": True,
        "prepared_at": prepared["observed_at"],
        "probed_at": probed_at,
    }


def probe_public_https(
    public_ipv4: str,
    *,
    connection_factory: Callable[..., Any] = http.client.HTTPSConnection,
) -> dict[str, Any]:
    """Perform one direct, CA-verified IP HTTPS probe without redirect handling."""
    address = _public_ipv4(public_ipv4)
    context = ssl.create_default_context()
    connection = connection_factory(address, 443, timeout=10, context=context)
    try:
        connection.request(
            "GET",
            "/healthz",
            headers={"accept": "text/plain", "user-agent": "ContextOctopus-FirstBoot/1"},
        )
        response = connection.getresponse()
        try:
            body = response.read(_MAX_PROBE_BYTES + 1)
            socket = connection.sock
            peer_der = None if socket is None else socket.getpeercert(binary_form=True)
        finally:
            response.close()
    except (OSError, TimeoutError, ssl.SSLError, http.client.HTTPException) as error:
        raise DigitalOceanIngressError("managed ingress public HTTPS probe failed") from error
    finally:
        connection.close()
    if (
        response.status != 200
        or len(body) > _MAX_PROBE_BYTES
        or not isinstance(peer_der, bytes)
        or not peer_der
    ):
        raise DigitalOceanIngressError("managed ingress public HTTPS probe failed")
    return {
        "status": response.status,
        "final_url": f"https://{address}/healthz",
        "peer_certificate_sha256": hashlib.sha256(peer_der).hexdigest(),
    }


def observe_ready_ingress(
    prepared: dict[str, Any],
    *,
    probed_at: str,
    connection_factory: Callable[..., Any] = http.client.HTTPSConnection,
) -> dict[str, Any]:
    """Prove the prepared leaf is the CA-verified certificate serving health."""
    address = prepared.get("public_ipv4") if isinstance(prepared, dict) else None
    if not isinstance(address, str):
        raise DigitalOceanIngressError("managed ingress prepared receipt is invalid")
    observation = probe_public_https(address, connection_factory=connection_factory)
    return _ready_ingress_receipt(prepared, probed_at=probed_at, **observation)


def main() -> int:
    """Emit a secret-free, read-only plan on a DigitalOcean Droplet."""
    try:
        document = managed_ingress_plan(discover_public_ipv4())
    except DigitalOceanIngressError as error:
        print(json.dumps({
            "schema": INGRESS_PLAN_SCHEMA,
            "ok": False,
            "reason": str(error),
        }, sort_keys=True))
        return 1
    print(json.dumps(document, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
