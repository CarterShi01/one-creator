#!/usr/bin/env python3
"""Offline acceptance for the restart-safe DigitalOcean first-login wrapper."""

from __future__ import annotations

import datetime
import fcntl
import ipaddress
import os
import subprocess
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

from deployment.providers.digitalocean_first_login import (
    CADDY_SERVICE,
    CERTBOT_TIMER,
    FIRST_LOGIN_PLAN_SCHEMA,
    FIRST_LOGIN_RESULT_SCHEMA,
    complete_first_login,
    first_login_plan,
    prepare_host_ingress,
    renew_ingress_material,
)
from deployment.providers.digitalocean_ingress import (
    INGRESS_READY_SCHEMA,
    render_caddy_config,
    write_prepared_ingress_receipt,
)


def _leaf(address: str, now: datetime.datetime) -> bytes:
    issuer_key = Ed25519PrivateKey.generate()
    leaf_key = Ed25519PrivateKey.generate()
    issuer = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Test ACME")])
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, address)])
    certificate = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(leaf_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(minutes=1))
        .not_valid_after(now + datetime.timedelta(days=6))
        .add_extension(
            x509.SubjectAlternativeName([
                x509.IPAddress(ipaddress.ip_address(address)),
            ]),
            critical=False,
        )
        .sign(issuer_key, algorithm=None)
    )
    return certificate.public_bytes(serialization.Encoding.PEM)


def _executable(path: Path) -> None:
    path.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    path.chmod(0o700)


def _done(command, returncode: int = 0) -> subprocess.CompletedProcess[str]:
    return subprocess.CompletedProcess(tuple(command), returncode, "", "")


def _raises(callable_, *args, **kwargs) -> str:
    try:
        callable_(*args, **kwargs)
    except RuntimeError as error:
        return str(error)
    raise AssertionError("expected first-login failure")


def main() -> int:
    address = "8.8.8.8"
    now = datetime.datetime(2026, 11, 4, 8, 0, tzinfo=datetime.UTC)
    plan = first_login_plan(official_home="https://home.example.com")
    assert plan["schema"] == FIRST_LOGIN_PLAN_SCHEMA
    assert plan["actions_applied"] is False
    assert plan["model_key_transport"] == "hidden-terminal-to-local-installer-only"
    assert plan["official_home_receives_model_key"] is False
    assert "HTTPS" in _raises(first_login_plan, official_home="http://home.example.com")

    with tempfile.TemporaryDirectory() as raw:
        root = Path(raw)
        root.chmod(0o700)
        tools = root / "tools"
        tools.mkdir(mode=0o700)
        certbot = tools / "certbot"
        caddy = tools / "caddy"
        systemctl = tools / "systemctl"
        launcher = tools / "contextoctopus"
        marketplace_python = tools / "marketplace-python"
        for executable in (certbot, caddy, systemctl, launcher, marketplace_python):
            _executable(executable)

        caddy_root = root / "caddy"
        hook_root = root / "hooks"
        caddy_root.mkdir(mode=0o700)
        hook_root.mkdir(mode=0o700)
        caddy_config = caddy_root / "Caddyfile"
        renewal_hook = hook_root / "contextoctopus-caddy-reload"
        runtime_root = root / "run"
        certificate_path = root / "cert.pem"
        certificate_pem = _leaf(address, now)
        certificate_path.write_bytes(certificate_pem)
        certificate_path.chmod(0o600)
        fullchain_path = root / "fullchain.pem"
        fullchain_path.write_bytes(certificate_pem)
        fullchain_path.chmod(0o600)
        private_key_path = root / "privkey.pem"
        private_key_path.write_text("test-private-key\n", encoding="utf-8")
        private_key_path.chmod(0o600)
        tls_root = root / "tls"
        tls_root.mkdir(mode=0o750)
        os.chown(tls_root, os.geteuid(), os.getegid())
        host_commands: list[tuple[str, ...]] = []

        def host_runner(command):
            host_commands.append(tuple(command))
            return _done(command)

        prepared, ingress_path = prepare_host_ingress(
            address,
            now=now,
            runner=host_runner,
            certbot=certbot,
            caddy=caddy,
            systemctl=systemctl,
            caddy_config_path=caddy_config,
            renewal_hook_path=renewal_hook,
            runtime_root=runtime_root,
            certificate_path=certificate_path,
            fullchain_path=fullchain_path,
            private_key_path=private_key_path,
            tls_root=tls_root,
            caddy_gid=os.getegid(),
            renewal_python=marketplace_python,
        )
        assert ingress_path.stat().st_mode & 0o777 == 0o600
        assert prepared["public_origin"] == "https://8.8.8.8"
        assert caddy_config.read_text(encoding="utf-8") == render_caddy_config(address)
        hook_text = renewal_hook.read_text(encoding="utf-8")
        assert "--renew-lineage" in hook_text
        assert "RENEWED_LINEAGE" in hook_text
        assert (tls_root / "fullchain.pem").read_bytes() == certificate_pem
        assert (tls_root / "privkey.pem").stat().st_mode & 0o777 == 0o640
        assert any("--http-01-port" in command for command in host_commands)
        assert (str(systemctl), "enable", "--now", CERTBOT_TIMER) in host_commands
        assert (str(systemctl), "is-active", "--quiet", CERTBOT_TIMER) in host_commands
        renewed_at = now + datetime.timedelta(hours=1)
        lineage_root = root / "lineages"
        lineage_root.mkdir(mode=0o700)
        lineage = lineage_root / address
        lineage.mkdir(mode=0o700)
        renewed_leaf = _leaf(address, renewed_at)
        for name, payload in (
            ("cert.pem", renewed_leaf),
            ("fullchain.pem", renewed_leaf),
            ("privkey.pem", b"renewed-test-private-key\n"),
        ):
            path = lineage / name
            path.write_bytes(payload)
            path.chmod(0o600)
        renewal = renew_ingress_material(
            lineage,
            now=renewed_at,
            runner=host_runner,
            caddy=caddy,
            systemctl=systemctl,
            caddy_config_path=caddy_config,
            tls_root=tls_root,
            caddy_gid=os.getegid(),
            allowed_lineage_root=lineage_root,
        )
        assert renewal["ok"] is True
        assert (tls_root / "fullchain.pem").read_bytes() == renewed_leaf
        assert (str(systemctl), "reload", CADDY_SERVICE) in host_commands

        bootstrap_root = root / "bootstrap"
        bootstrap_root.mkdir(mode=0o700)
        release_root = bootstrap_root / "release"
        release_root.mkdir(mode=0o700)
        instance_root = root / "instance"
        orchestration_runtime = root / "orchestration-run"
        orchestration_runtime.mkdir(mode=0o700)
        orchestration_receipt = orchestration_runtime / "managed-ingress.json"
        write_prepared_ingress_receipt(
            orchestration_receipt,
            prepared,
            now=now,
        )
        installed = False
        commands: list[tuple[str, ...]] = []

        def orchestration_runner(command):
            nonlocal installed
            command = tuple(command)
            commands.append(command)
            if len(command) > 1 and command[1] == "install":
                installed = True
                (instance_root / "config").mkdir(parents=True, mode=0o700)
                return _done(command, returncode=2)
            if len(command) > 1 and command[1] == "pair":
                (instance_root / "config" / "official-claim.json").write_text(
                    "pending\n",
                    encoding="utf-8",
                )
            return _done(command)

        def status_reader(path):
            assert path == instance_root
            if not installed:
                return {"installed": False, "ready": False}
            return {
                "installed": True,
                "ready": True,
                "target": "recommended-cloud",
                "instance_id": "a" * 32,
                "release_id": "1.0.0-" + "b" * 12,
            }

        def ingress_preparer(public_ipv4, **kwargs):
            assert public_ipv4 == address
            assert kwargs["runner"] is orchestration_runner
            assert kwargs["systemctl"] == systemctl
            return prepared, orchestration_receipt

        def ready_observer(document, *, probed_at):
            assert document == prepared
            return {
                "schema": INGRESS_READY_SCHEMA,
                "certificate_sha256": prepared["certificate"]["sha256"],
                "probed_at": probed_at,
            }

        result = complete_first_login(
            official_home="https://home.example.com",
            instance_name="Research brain",
            bootstrap_root=bootstrap_root,
            instance_root=instance_root,
            release_root=release_root,
            launcher=launcher,
            systemctl=systemctl,
            runner=orchestration_runner,
            clock=lambda: now,
            metadata_reader=lambda: address,
            ingress_preparer=ingress_preparer,
            status_reader=status_reader,
            ready_observer=ready_observer,
            pairing_reader=lambda path: {
                "state": "waiting_for_owner",
                "claim_url": "https://home.example.com/console#claim=ABCD-EFGH",
            },
            apply=True,
        )
        assert result["schema"] == FIRST_LOGIN_RESULT_SCHEMA
        assert result["phase"] == "ready"
        assert result["cockpit_url"] == "https://8.8.8.8/cockpit"
        install_command = next(command for command in commands if command[1] == "install")
        assert "--defer-finish-setup" in install_command
        assert "--terminal-setup" in install_command
        assert "--private-public-origin" in install_command
        assert not any("api_key" in argument.lower() for argument in install_command)
        assert any(command[1] == "pair" for command in commands)
        assert any(command[1] == "finish-setup" for command in commands)
        state_text = "".join(
            path.read_text(encoding="utf-8")
            for path in sorted((bootstrap_root / "state").glob("*.json"))
        )
        assert "api_key" not in state_text.lower()
        assert "claim1." not in state_text
        before_resume = list(commands)
        resumed = complete_first_login(
            official_home="https://home.example.com",
            bootstrap_root=bootstrap_root,
            instance_root=instance_root,
            release_root=release_root,
            launcher=launcher,
            systemctl=systemctl,
            runner=lambda command: (_ for _ in ()).throw(
                AssertionError("ready first-login ran another command"),
            ),
            metadata_reader=lambda: address,
            ingress_preparer=lambda *args, **kwargs: (_ for _ in ()).throw(
                AssertionError("ready first-login prepared ingress again"),
            ),
            apply=True,
        )
        assert resumed["resumed"] is True
        assert commands == before_resume
        lock_path = bootstrap_root / "first-login.lock"
        lock_descriptor = os.open(lock_path, os.O_RDWR)
        try:
            fcntl.flock(lock_descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
            assert "another" in _raises(
                complete_first_login,
                official_home="https://home.example.com",
                bootstrap_root=bootstrap_root,
                apply=True,
            )
        finally:
            fcntl.flock(lock_descriptor, fcntl.LOCK_UN)
            os.close(lock_descriptor)

    print("ContextOctopus DigitalOcean first-login selftest: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
