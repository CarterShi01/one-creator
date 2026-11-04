#!/usr/bin/env python3
"""Offline contract tests for the DigitalOcean managed ingress boundary."""

from __future__ import annotations

import datetime
import ipaddress
import sys
import tempfile
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.x509.oid import NameOID

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from deployment.providers.digitalocean_ingress import (
    INGRESS_PLAN_SCHEMA,
    INGRESS_PREPARED_SCHEMA,
    INGRESS_READY_SCHEMA,
    METADATA_IPV4_URL,
    DigitalOceanIngressError,
    discover_public_ipv4,
    load_prepared_ingress_receipt,
    managed_ingress_plan,
    observe_ready_ingress,
    prepared_ingress_receipt,
    render_caddy_config,
    validate_prepared_ingress_receipt,
    write_prepared_ingress_receipt,
)


class _Response:
    def __init__(self, body: bytes, *, status: int = 200, url: str = METADATA_IPV4_URL):
        self.body = body
        self.status = status
        self.url = url
        self.closed = False

    def read(self, size: int = -1) -> bytes:
        return self.body if size < 0 else self.body[:size]

    def close(self) -> None:
        self.closed = True

    def geturl(self) -> str:
        return self.url


class _PeerSocket:
    def __init__(self, certificate_der: bytes):
        self.certificate_der = certificate_der

    def getpeercert(self, *, binary_form: bool = False):
        assert binary_form is True
        return self.certificate_der


class _HealthResponse:
    status = 200

    def __init__(self):
        self.closed = False

    def read(self, size: int = -1) -> bytes:
        assert size == 4097
        return b"ok\n"

    def close(self) -> None:
        self.closed = True


class _Connection:
    def __init__(self, certificate_der: bytes):
        self.sock = _PeerSocket(certificate_der)
        self.response = _HealthResponse()
        self.requested = None
        self.closed = False

    def request(self, method, path, *, headers):
        self.requested = (method, path, headers)

    def getresponse(self):
        return self.response

    def close(self):
        self.closed = True


def _leaf(public_ipv4: str, now: datetime.datetime) -> bytes:
    ca_key = Ed25519PrivateKey.generate()
    ca_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Fixture CA")])
    ca = (
        x509.CertificateBuilder()
        .subject_name(ca_name)
        .issuer_name(ca_name)
        .public_key(ca_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(days=1))
        .not_valid_after(now + datetime.timedelta(days=30))
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .sign(ca_key, algorithm=None)
    )
    leaf_key = Ed25519PrivateKey.generate()
    leaf_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, public_ipv4)])
    leaf = (
        x509.CertificateBuilder()
        .subject_name(leaf_name)
        .issuer_name(ca.subject)
        .public_key(leaf_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(minutes=5))
        .not_valid_after(now + datetime.timedelta(days=6))
        .add_extension(
            x509.SubjectAlternativeName([
                x509.IPAddress(ipaddress.ip_address(public_ipv4)),
            ]),
            critical=False,
        )
        .sign(ca_key, algorithm=None)
    )
    return leaf.public_bytes(serialization.Encoding.PEM)


def _raises(function, *args, **kwargs) -> str:
    try:
        function(*args, **kwargs)
    except DigitalOceanIngressError as error:
        return str(error)
    raise AssertionError("unsafe managed ingress input was accepted")


def main() -> int:
    seen: list[tuple[str, int]] = []
    response = _Response(b"8.8.8.8\n")

    def open_metadata(request, *, timeout: int):
        seen.append((request.full_url, timeout))
        assert request.method == "GET"
        assert request.headers["Accept"] == "text/plain"
        return response

    address = discover_public_ipv4(opener=open_metadata)
    assert address == "8.8.8.8"
    assert seen == [(METADATA_IPV4_URL, 3)]
    assert response.closed is True
    assert "globally routable" in _raises(
        discover_public_ipv4,
        opener=lambda request, timeout: _Response(b"10.0.0.7\n"),
    )
    assert "rejected" in _raises(
        discover_public_ipv4,
        opener=lambda request, timeout: _Response(
            b"8.8.8.8", url="http://attacker.invalid/metadata",
        ),
    )
    assert "too large" in _raises(
        discover_public_ipv4,
        opener=lambda request, timeout: _Response(b"8" * 65),
    )

    plan = managed_ingress_plan(address)
    assert plan["schema"] == INGRESS_PLAN_SCHEMA
    assert plan["actions_applied"] is False
    assert plan["upstream"] == "http://127.0.0.1:8787"
    assert plan["certificate"]["argv"][-4:-2] == ["--http-01-port", "80"]
    assert plan["certificate"]["argv"][-2:] == ["--ip-address", address]
    caddy = render_caddy_config(address)
    assert caddy == plan["caddy_config"]
    assert caddy.count("reverse_proxy 127.0.0.1:8787") == 1

    now = datetime.datetime(2026, 11, 4, 8, 0, tzinfo=datetime.UTC)
    leaf_pem = _leaf(address, now)
    prepared = prepared_ingress_receipt(
        public_ipv4=address,
        certificate_pem=leaf_pem,
        caddy_config=caddy,
        renewal_timer_active=True,
        observed_at="2026-11-04T08:00:00Z",
        now=now,
    )
    assert prepared["schema"] == INGRESS_PREPARED_SCHEMA
    assert prepared["phase"] == "prepared"
    assert prepared["certificate"]["not_after"] == "2026-11-10T08:00:00Z"
    assert validate_prepared_ingress_receipt(prepared, now=now) == prepared
    assert "stale" in _raises(
        validate_prepared_ingress_receipt,
        prepared,
        now=now + datetime.timedelta(minutes=31),
    )
    with tempfile.TemporaryDirectory() as raw:
        receipt_root = Path(raw)
        receipt_root.chmod(0o700)
        receipt_path = receipt_root / "managed-ingress.json"
        write_prepared_ingress_receipt(receipt_path, prepared, now=now)
        assert receipt_path.stat().st_mode & 0o777 == 0o600
        assert load_prepared_ingress_receipt(receipt_path, now=now) == prepared
        assert "unsafe" in _raises(
            write_prepared_ingress_receipt,
            receipt_path,
            prepared,
            now=now,
        )
        receipt_link = receipt_root / "managed-ingress-link.json"
        receipt_link.symlink_to(receipt_path)
        assert "unsafe" in _raises(
            write_prepared_ingress_receipt,
            receipt_link,
            prepared,
            now=now,
        )
        assert "unreadable" in _raises(
            load_prepared_ingress_receipt,
            receipt_link,
            now=now,
        )
        receipt_path.chmod(0o644)
        assert "owner-only" in _raises(
            load_prepared_ingress_receipt,
            receipt_path,
            now=now,
        )
    assert "not reviewed" in _raises(
        prepared_ingress_receipt,
        public_ipv4=address,
        certificate_pem=_leaf(address, now),
        caddy_config=caddy.replace("127.0.0.1:8787", "127.0.0.1:22"),
        renewal_timer_active=True,
        observed_at="2026-11-04T08:00:00Z",
        now=now,
    )
    assert "does not match" in _raises(
        prepared_ingress_receipt,
        public_ipv4=address,
        certificate_pem=_leaf("1.1.1.1", now),
        caddy_config=caddy,
        renewal_timer_active=True,
        observed_at="2026-11-04T08:00:00Z",
        now=now,
    )
    assert "renewal" in _raises(
        prepared_ingress_receipt,
        public_ipv4=address,
        certificate_pem=_leaf(address, now),
        caddy_config=caddy,
        renewal_timer_active=False,
        observed_at="2026-11-04T08:00:00Z",
        now=now,
    )

    connection = _Connection(
        x509.load_pem_x509_certificate(leaf_pem).public_bytes(serialization.Encoding.DER),
    )

    def connection_factory(host, port, *, timeout, context):
        assert (host, port, timeout) == (address, 443, 10)
        assert context.verify_mode.name == "CERT_REQUIRED"
        assert context.check_hostname is True
        return connection

    ready = observe_ready_ingress(
        prepared,
        probed_at="2026-11-04T08:05:00Z",
        connection_factory=connection_factory,
    )
    assert ready["schema"] == INGRESS_READY_SCHEMA
    assert ready["phase"] == "ready"
    assert connection.requested is not None
    assert connection.requested[0:2] == ("GET", "/healthz")
    assert connection.response.closed is True
    assert connection.closed is True
    assert "probe failed" in _raises(
        observe_ready_ingress,
        prepared,
        probed_at="2026-11-04T08:05:00Z",
        connection_factory=lambda host, port, timeout, context: _Connection(b"wrong"),
    )
    print("ContextOctopus DigitalOcean ingress selftest: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
