#!/usr/bin/env python3
"""Offline tests for ContextOctopus deployment plans and host checks."""

from __future__ import annotations

import base64
import datetime
import hashlib
import io
import json
from dataclasses import replace
import os
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path
from unittest import mock

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from jsonschema import ValidationError, validate, validators

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from deployment import contextoctopus
from deployment.acquire import (
    ACQUISITION_PLAN_SCHEMA,
    AcquisitionError,
    acquire_release_archive,
    acquire_release_url,
    plan_release_acquisition,
)
from deployment.backup import (
    BACKUP_ATTEMPT_SCHEMA,
    WRITER_MAINTENANCE_SCHEMA,
    BackupError,
    backup_plan,
    execute_backup,
)
from deployment.build_personal_installer import (
    INSTALLER_BUILD_SCHEMA,
    PersonalInstallerBuildError,
    build_personal_installer,
)
from deployment.build_personal_release import (
    BUILD_RESULT_SCHEMA,
    PersonalReleaseBuildError,
    build_personal_release,
)
from deployment.config import (
    CONFIG_SCHEMA,
    ConfigError,
    is_full_personal_release,
    load_config,
    personal_snapshot_consistency,
    release_owned_environment,
    render_environment,
    write_environment,
    write_private_config,
)
from deployment.diagnostics import DIAGNOSTICS_SCHEMA, diagnostics_report
from deployment.docker_environment import local_docker_environment
from deployment.doctor import run_doctor
from deployment.executor import (
    INSTALL_RECEIPT_SCHEMA,
    InstallError,
    execute_install,
    validate_compose_model,
)
from deployment.first_boot import (
    FIRST_BOOT_PLAN_SCHEMA,
    FIRST_BOOT_RESULT_SCHEMA,
    FirstBootError,
    complete_first_boot,
    first_boot_plan,
)
from deployment.handoff import HANDOFF_SCHEMA, HandoffError, connection_handoff
from deployment.ingress import INGRESS_PLAN_SCHEMA, existing_ingress_plan
from deployment.instance import (
    InstanceError,
    initialize_instance,
    inspect_instance,
    maintenance_lock,
    rollback_release,
    switch_release,
    write_receipt,
)
from deployment.lifecycle import STATE_SCHEMA, plan_install, plan_restore, plan_update
from deployment.model import DOCTOR_SCHEMA, PLAN_SCHEMA, build_plan
from deployment.onboarding import (
    HANDOFF_KEYS_SCHEMA,
    ONBOARDING_SCHEMA,
    OnboardingError,
    build_personal_user_environment,
    discover_handoff_public_key,
    onboarding_summary,
    prompt_private_public_origin,
)
from deployment.origin_migration import (
    ORIGIN_MIGRATION_PLAN_SCHEMA,
    ORIGIN_MIGRATION_RECEIPT_SCHEMA,
    OriginMigrationError,
    execute_origin_migration,
    plan_origin_migration,
)
from deployment.owner import (
    OWNER_IDENTITY_PLAN_SCHEMA,
    OWNER_IDENTITY_RESULT_SCHEMA,
    OwnerBootstrapError,
    execute_owner_identity,
    owner_identity_plan,
)
from deployment.pairing import (
    ACTIVATION_CACHE_FILE,
    BINDING_FILE,
    CLAIM_FILE,
    KEY_FILE,
    PairingError,
    claim_status,
    ensure_instance_identity,
    pair_instance,
    pairing_review,
    refresh_activation,
)
from deployment.personal_first_run import (
    PERSONAL_SECRET_FILE,
    PersonalPreparationError,
    load_personal_runtime_environment,
    load_personal_secrets,
    prepare_personal_runtime,
    upgrade_personal_secrets,
)
from deployment.personal_image import IMAGE_CONTRACT_SCHEMA, validate_personal_image
from deployment.personal_maintenance import (
    PERSONAL_SERVICES,
    PersonalMaintenanceError,
    personal_writer_maintenance,
)
from deployment.personal_runtime import (
    RUNTIME_SELECTION_SCHEMA,
    RuntimeSelectionError,
    load_runtime_selection,
    runtime_gate,
)
from deployment.providers.digitalocean import (
    CLOUD_ACQUISITION_INTERFACE,
    CLOUD_PLAN_SCHEMA,
    render_cloud_init,
)
from deployment.providers.digitalocean import (
    launch_plan as digitalocean_launch_plan,
)
from deployment.providers.digitalocean_ingress import (
    INGRESS_PREPARED_SCHEMA,
    write_prepared_ingress_receipt,
)
from deployment.recovery import (
    BACKUP_EVIDENCE_SCHEMA,
    RECOVERY_PLAN_SCHEMA,
    RecoveryEvidenceError,
    build_backup_evidence,
    load_backup_evidence,
    plan_backup,
    recovery_command,
    validate_backup_evidence,
    validate_recovery_bindings,
)
from deployment.release import (
    INSPECTION_SCHEMA,
    ReleaseError,
    load_installed_release,
    load_release,
)
from deployment.rollback import (
    ROLLBACK_RECEIPT_SCHEMA,
    RollbackError,
    execute_rollback,
    plan_rollback,
)
from deployment.signature import (
    RELEASE_KEY_ID,
    SIGNATURE_ALGORITHM,
    SIGNATURE_AUTHORITY,
    SIGNATURE_FILE,
    SIGNATURE_SCHEMA,
    sign_release,
    verify_release_signature,
)
from deployment.status import STATUS_SCHEMA, instance_status
from deployment.timestamps import validate_utc_timestamp
from deployment.update import (
    MIGRATION_EVIDENCE_SCHEMA,
    UPDATE_RECEIPT_SCHEMA,
    UpdateError,
    _backup_receipt_fields,
    execute_update,
)


def _done(command, returncode=0, stdout=""):
    return subprocess.CompletedProcess(command, returncode, stdout, "")


def _digest(content: bytes) -> str:
    return "sha256:" + hashlib.sha256(content).hexdigest()


def _trusted_signature(release) -> dict[str, object]:
    signature_path = release.root / SIGNATURE_FILE
    return {
        "schema": SIGNATURE_SCHEMA,
        "verified": True,
        "reason": "verified",
        "release_id": release.release_id,
        "manifest_sha256": release.manifest_sha256,
        "authority": SIGNATURE_AUTHORITY,
        "algorithm": SIGNATURE_ALGORITHM,
        "key_id": RELEASE_KEY_ID,
        "signature_sha256": _digest(signature_path.read_bytes()),
    }


def _prepared_ingress() -> dict:
    now = datetime.datetime.now(datetime.UTC).replace(microsecond=0)

    def timestamp(value: datetime.datetime) -> str:
        return value.isoformat().replace("+00:00", "Z")

    return {
        "schema": INGRESS_PREPARED_SCHEMA,
        "provider": "digitalocean",
        "target": "recommended-cloud",
        "phase": "prepared",
        "public_ipv4": "8.8.8.8",
        "public_origin": "https://8.8.8.8",
        "upstream": "http://127.0.0.1:8787",
        "certificate": {
            "sha256": "1" * 64,
            "not_before": timestamp(now - datetime.timedelta(minutes=5)),
            "not_after": timestamp(now + datetime.timedelta(days=6)),
        },
        "caddy_config_sha256": "2" * 64,
        "renewal_timer_active": True,
        "observed_at": timestamp(now),
    }


def _release(
    root: Path,
    *,
    data_format: int = 1,
    version: str | None = None,
    directory: str | None = None,
) -> Path:
    release = root / (directory or f"release-{data_format}")
    release.mkdir()
    compose = (
        "services:\n"
        "  app:\n"
        "    image: oc.enjoyapier.cloud/contextoctopus/personal/oc-app@sha256:" + "a" * 64 + "\n"
        "    ports:\n"
        "      - 127.0.0.1:8787:8787\n"
    ).encode()
    config_schema = b'{"type":"object"}\n'
    (release / "compose.yaml").write_bytes(compose)
    (release / "config.schema.json").write_bytes(config_schema)
    manifest = {
        "schema": "contextoctopus.release/1",
        "product": "ContextOctopus",
        "profile": "personal",
        "version": version or f"1.{data_format}.0",
        "created_at": "2026-10-29T10:00:00Z",
        "data_format": data_format,
        "architectures": ["amd64", "arm64"],
        "compose": {"path": "compose.yaml", "sha256": _digest(compose)},
        "config_schema": {"path": "config.schema.json", "sha256": _digest(config_schema)},
        "images": [
            {"name": "edge", "reference": "oc.enjoyapier.cloud/contextoctopus/personal/edge@sha256:" + "b" * 64},
            {"name": "oc-app", "reference": "oc.enjoyapier.cloud/contextoctopus/personal/oc-app@sha256:" + "a" * 64},
            {"name": "kanboard", "reference": "oc.enjoyapier.cloud/contextoctopus/mirror/kanboard@sha256:" + "d" * 64},
            {"name": "omnigent", "reference": "oc.enjoyapier.cloud/contextoctopus/personal/omnigent@sha256:" + "e" * 64},
            {"name": "postgres", "reference": "oc.enjoyapier.cloud/contextoctopus/mirror/postgres@sha256:" + "f" * 64},
            {"name": "work-automation", "reference": "oc.enjoyapier.cloud/contextoctopus/personal/work-automation@sha256:" + "1" * 64},
        ],
        "probes": [{
            "id": "app-ready", "url": "http://127.0.0.1:8787/health/ready", "statuses": [200],
        }],
        "recovery": {
            "complete": True,
            "owners": ["oc-owned", "kanboard-owned"],
            "last_tested_at": "2026-10-29T09:00:00Z",
        },
    }
    (release / "release.json").write_text(
        json.dumps(manifest, sort_keys=True), encoding="utf-8",
    )
    return release


def _personal_release(root: Path) -> Path:
    release = root / "personal-release"
    release.mkdir()
    compose = (ROOT / "deployment/server/compose.yaml").read_bytes()
    config_schema = (ROOT / "deployment/server/config.schema.json").read_bytes()
    (release / "compose.yaml").write_bytes(compose)
    (release / "config.schema.json").write_bytes(config_schema)
    images = [
        {
            "name": "edge",
            "reference": "oc.enjoyapier.cloud/contextoctopus/personal/edge@sha256:" + "b" * 64,
        },
        {
            "name": "oc-app",
            "reference": "oc.enjoyapier.cloud/contextoctopus/personal/oc-app@sha256:" + "d" * 64,
        },
        {
            "name": "kanboard",
            "reference": "oc.enjoyapier.cloud/contextoctopus/mirror/kanboard@sha256:e9dc25fa37246a89a9b353b5657222961bd221afa463c32112307bc0385cca29",
        },
        {
            "name": "omnigent",
            "reference": "oc.enjoyapier.cloud/contextoctopus/personal/omnigent@sha256:" + "e" * 64,
        },
        {
            "name": "postgres",
            "reference": "oc.enjoyapier.cloud/contextoctopus/mirror/postgres@sha256:" + "f" * 64,
        },
        {
            "name": "work-automation",
            "reference": "oc.enjoyapier.cloud/contextoctopus/personal/work-automation@sha256:" + "1" * 64,
        },
    ]
    manifest = {
        "schema": "contextoctopus.release/1",
        "product": "ContextOctopus",
        "profile": "personal",
        "version": "2.0.0",
        "created_at": "2026-10-29T10:00:00Z",
        "data_format": 1,
        "architectures": ["amd64", "arm64"],
        "compose": {"path": "compose.yaml", "sha256": _digest(compose)},
        "config_schema": {"path": "config.schema.json", "sha256": _digest(config_schema)},
        "images": images,
        "probes": [{
            "id": "product-edge-ready",
            "url": "http://127.0.0.1:8787/healthz",
            "statuses": [200],
        }],
        "recovery": {
            "complete": True,
            "owners": ["personal-instance"],
            "last_tested_at": "2026-10-29T09:00:00Z",
        },
    }
    (release / "release.json").write_text(
        json.dumps(manifest, sort_keys=True),
        encoding="utf-8",
    )
    (release / SIGNATURE_FILE).write_text("{}", encoding="utf-8")
    return release


def _recovery_receipts(release):
    capture_run_id = "1" * 32
    capture = {
        "schema": "oc.ops-recovery-receipt/1",
        "run_id": capture_run_id,
        "source_run_id": None,
        "action": "run",
        "ok": True,
        "status": "success",
        "jobs": [{
            "job_id": owner,
            "capture_run_id": capture_run_id,
            "status": "verified",
            "exported": True,
            "published": True,
            "verified": True,
            "decrypted_verified": False,
            "verification_level": "remote-payload",
        } for owner in release.recovery_owners],
    }
    verifications = []
    for index, owner in enumerate(release.recovery_owners, start=2):
        verifications.append({
            "schema": "oc.ops-recovery-receipt/1",
            "run_id": f"{index:032x}",
            "source_run_id": capture_run_id,
            "action": "verify",
            "ok": True,
            "status": "success",
            "jobs": [{
                "job_id": owner,
                "capture_run_id": capture_run_id,
                "status": "verified",
                "published": True,
                "verified": True,
                "decrypted_verified": True,
                "verification_level": "decrypted-owner-verify",
            }],
        })
    return capture, verifications


def main() -> int:
    image_contract = validate_personal_image(ROOT)
    assert image_contract["schema"] == IMAGE_CONTRACT_SCHEMA
    assert image_contract["ok"] is True
    assert image_contract["runtime_profile"] == "personal"
    assert image_contract["runtime_services"] == [
        "edge", "kanboard", "oc-app", "omnigent-postgres", "omnigent-server",
        "prefect-postgres", "prefect-server", "work-automation",
    ]
    assert image_contract["optional_provider_packages"] == []
    assert image_contract["user_setup_field_count"] == 6
    assert image_contract["dependency_count"] >= len(
        image_contract["direct_dependencies"],
    )
    with tempfile.TemporaryDirectory(prefix="contextoctopus-deployment-") as raw:
        root = Path(raw)
        prepared_root = root / "prepared-instance"
        initialize_instance(
            prepared_root,
            target="local",
            instance_id="9" * 32,
            created_at="2026-10-29T10:00:00Z",
            apply=True,
        )
        personal_input = {
            "OC_APP_ALLOWED_HOSTS": "127.0.0.1:8787,localhost:8787",
            "OC_COOKIE_SECURE": "0",
            "OC_HOME_HANDOFF_VERIFY_PUBLIC_KEY_B64": base64.b64encode(
                Ed25519PrivateKey.generate().public_key().public_bytes(
                    serialization.Encoding.PEM,
                    serialization.PublicFormat.SubjectPublicKeyInfo,
                ),
            ).decode(),
            "OC_OFFICIAL_HOME_ORIGIN": "https://contextoctopus.example",
            "OC_OMNIGENT_PUBLIC_ORIGIN": "http://127.0.0.1:6767",
            "OC_PRIVATE_PUBLIC_ORIGIN": "http://127.0.0.1:8787",
        }
        prepared = prepare_personal_runtime(
            prepared_root,
            personal_input,
            apply=True,
        )
        assert prepared == {
            "schema": "contextoctopus.personal-preparation/1",
            "prepared": True,
            "secrets_created": True,
            "content_provider": "local",
            "local_content_initialized": True,
            "directory_count": 11,
        }
        generated = load_personal_secrets(prepared_root)
        assert set(generated) == {
            "OC_ACCOUNT_SESSION_SECRET",
            "OC_AUTOMATION_TEAM_TOKEN",
            "OC_IDENTITY_ASSERTION_SECRET",
            "OC_KANBOARD_API_TOKEN",
            "OC_OMNIGENT_MACHINE_CLIENT_SECRET",
            "OC_OMNIGENT_OIDC_CLIENT_SECRET",
            "OC_OMNIGENT_OIDC_COOKIE_SECRET",
            "OC_OMNIGENT_POSTGRES_PASSWORD",
            "OC_OIDC_SIGNING_PRIVATE_KEY_B64",
            "OC_PREFECT_POSTGRES_PASSWORD",
        }
        assert all(len(value) >= 48 for value in generated.values())
        assert (prepared_root / "config" / PERSONAL_SECRET_FILE).stat().st_mode & 0o777 == 0o600
        assert (prepared_root / "data/oc/content").is_dir()
        repeated = prepare_personal_runtime(prepared_root, personal_input, apply=True)
        assert repeated["secrets_created"] is False
        assert repeated["content_provider"] == "local"
        assert repeated["local_content_initialized"] is True
        assert load_personal_secrets(prepared_root) == generated
        assert set(load_personal_runtime_environment(prepared_root)) == {
            "OC_ACCOUNT_SESSION_SECRET", "OC_AUTOMATION_TEAM_TOKEN",
            "OC_IDENTITY_ASSERTION_SECRET",
            "OC_KANBOARD_API_TOKEN", "OC_OMNIGENT_MACHINE_CLIENT_SECRET",
            "OC_OMNIGENT_MACHINE_CLIENT_SECRET_HASH",
            "OC_OMNIGENT_OIDC_CLIENT_SECRET", "OC_OMNIGENT_OIDC_COOKIE_SECRET",
            "OC_OMNIGENT_POSTGRES_PASSWORD", "OC_OIDC_SIGNING_PRIVATE_KEY_B64",
            "OC_PREFECT_POSTGRES_PASSWORD",
        }

        # An installed pre-managed-Team release has the previous complete
        # secret set.  Upgrade adds exactly the bounded workload token without
        # rotating any existing database, OIDC or Account secret.
        upgrade_root = root / "upgrade-instance"
        initialize_instance(
            upgrade_root,
            target="local",
            instance_id="8" * 32,
            created_at="2026-10-29T10:00:00Z",
            apply=True,
        )
        previous_generated = {
            name: value for name, value in generated.items()
            if name != "OC_AUTOMATION_TEAM_TOKEN"
        }
        previous_path = upgrade_root / "config" / PERSONAL_SECRET_FILE
        previous_path.write_text(json.dumps({
            "schema": "contextoctopus.personal-secrets/1",
            "environment": previous_generated,
        }) + "\n", encoding="utf-8")
        previous_path.chmod(0o600)
        previous_runtime = load_personal_runtime_environment(upgrade_root)
        assert "OC_AUTOMATION_TEAM_TOKEN" not in previous_runtime
        assert "OC_OMNIGENT_MACHINE_CLIENT_SECRET_HASH" in previous_runtime
        try:
            upgrade_personal_secrets(upgrade_root)
        except PersonalPreparationError as error:
            assert str(error) == "Personal secret upgrade requires apply"
        else:
            raise AssertionError("Personal secret upgrade did not require apply")
        upgrade_personal_secrets(upgrade_root, apply=True)
        upgraded_generated = load_personal_secrets(upgrade_root)
        assert {
            name: value for name, value in upgraded_generated.items()
            if name != "OC_AUTOMATION_TEAM_TOKEN"
        } == previous_generated
        assert len(upgraded_generated["OC_AUTOMATION_TEAM_TOKEN"]) >= 48
        upgraded = prepare_personal_runtime(upgrade_root, personal_input, apply=True)
        assert upgraded["secrets_created"] is False
        assert load_personal_secrets(upgrade_root) == upgraded_generated

        model_key = "fixture-model-key-never-sent-home"
        assert prompt_private_public_origin("local", input_fn=lambda label: "unused") is None
        assert prompt_private_public_origin(
            "existing-server",
            input_fn=lambda label: "  https://brain.example.com  ",
        ) == "https://brain.example.com"
        onboarding_private = Ed25519PrivateKey.generate()
        onboarding_public_pem = onboarding_private.public_key().public_bytes(
            serialization.Encoding.PEM,
            serialization.PublicFormat.SubjectPublicKeyInfo,
        ).decode("ascii")
        onboarding_public_der = onboarding_private.public_key().public_bytes(
            serialization.Encoding.DER,
            serialization.PublicFormat.SubjectPublicKeyInfo,
        )
        onboarding_key_id = hashlib.sha256(onboarding_public_der).hexdigest()[:24]
        discovery_body = json.dumps({
            "schema": HANDOFF_KEYS_SCHEMA,
            "issuer": "https://contextoctopus.example",
            "keys": [{
                "key_id": onboarding_key_id,
                "public_key_pem": onboarding_public_pem,
            }],
        }).encode()

        class DiscoveryResponse:
            status = 200

            def __init__(self):
                self.closed = False

            def read(self, size=-1):
                return discovery_body[:size]

            def close(self):
                self.closed = True

            def geturl(self):
                return "https://contextoctopus.example/api/home/identity-handoff/keys"

        discovery_requests = []

        def onboarding_open(request, *, timeout):
            discovery_requests.append((request, timeout))
            return DiscoveryResponse()

        discovered_key = discover_handoff_public_key(
            "https://contextoctopus.example/",
            opener=onboarding_open,
        )
        assert discovery_requests[0][0].method == "GET"
        assert discovery_requests[0][0].data is None
        assert model_key not in str(discovery_requests[0][0].headers)
        onboarding_environment = build_personal_user_environment(
            target="local",
            official_home="https://contextoctopus.example",
            private_public_origin=None,
            handoff_public_key_base64=discovered_key,
        )
        assert onboarding_environment["OC_PRIVATE_PUBLIC_ORIGIN"] == "http://127.0.0.1:8787"
        assert onboarding_environment["OC_COOKIE_SECURE"] == "0"
        assert onboarding_environment["OC_OMNIGENT_PUBLIC_ORIGIN"] == "http://127.0.0.1:6767"
        assert "OC_EMBEDDING_API_KEY" not in onboarding_environment
        remote_environment = build_personal_user_environment(
            target="existing-server",
            official_home="https://contextoctopus.example",
            private_public_origin="https://brain.example.com",
            handoff_public_key_base64=discovered_key,
        )
        assert remote_environment["OC_COOKIE_SECURE"] == "1"
        assert remote_environment["OC_APP_ALLOWED_HOSTS"] == "brain.example.com"
        assert remote_environment["OC_OMNIGENT_PUBLIC_ORIGIN"] == "https://workbench.brain.example.com"
        onboarding_evidence = onboarding_summary(
            target="local",
            environment=onboarding_environment,
        )
        assert onboarding_evidence["schema"] == ONBOARDING_SCHEMA
        assert onboarding_evidence["model_key_disclosed"] is False
        assert model_key not in json.dumps(onboarding_evidence)
        try:
            build_personal_user_environment(
                target="existing-server",
                official_home="https://contextoctopus.example",
                private_public_origin="http://brain.example.com",
                handoff_public_key_base64=discovered_key,
            )
        except OnboardingError:
            pass
        else:
            raise AssertionError("remote HTTP Cockpit origin was accepted")
        try:
            discover_handoff_public_key(
                "https://127.0.0.1",
                opener=onboarding_open,
            )
        except OnboardingError:
            pass
        else:
            raise AssertionError("numeric official Home origin was accepted")
        assert validate_utc_timestamp(
            "2026-10-29T10:00:00.123456Z", "test_time",
        ).endswith("Z")
        try:
            validate_utc_timestamp("receipt-injectionZ", "test_time")
        except ValueError as error:
            assert "UTC RFC3339" in str(error)
        else:
            raise AssertionError("look-alike receipt timestamp was accepted")
        try:
            validate_utc_timestamp("2026-10-29Z", "test_time")
        except ValueError:
            pass
        else:
            raise AssertionError("date-only receipt timestamp was accepted")
        with mock.patch.dict(
            os.environ,
            {
                "PATH": "/usr/bin",
                "HOME": str(root),
                "DOCKER_HOST": "tcp://remote.example:2376",
                "DOCKER_CONTEXT": "remote-production",
            },
            clear=True,
        ):
            assert local_docker_environment() == {
                "PATH": "/usr/bin",
                "HOME": str(root),
            }
        cloud_plan = digitalocean_launch_plan()
        assert cloud_plan["schema"] == CLOUD_PLAN_SCHEMA
        assert cloud_plan["contextoctopus_receives_cloud_token"] is False
        assert cloud_plan["billing"] == "user-pays-digitalocean-directly"
        assert cloud_plan["status"] == "blocked"
        assert cloud_plan["cloud_init_bridge"] == (
            "prepare-signed-release-only-not-install-or-first-run"
        )
        assert "first-login-wrapper-not-live-accepted" in cloud_plan["blockers"]
        runtime_selection = load_runtime_selection(ROOT)
        assert runtime_selection["schema"] == RUNTIME_SELECTION_SCHEMA
        assert runtime_selection["status"] == "blocked"
        assert {row["id"] for row in runtime_selection["required"]} == {
            "oc-app", "cockpit", "kanboard", "omnigent",
            "prefect-automation", "distribution-handoff",
        }
        assert "openviking-vector-content" in runtime_selection["deferred_optional"]
        runtime_release_gate = runtime_gate(ROOT)
        assert runtime_release_gate["release_allowed"] is False
        assert "personal-dependency-lock" not in runtime_release_gate["blockers"]
        assert "oc-app-immutable-image" not in runtime_release_gate["blockers"]
        assert "same-instance-cockpit" not in runtime_release_gate["blockers"]
        assert "content-provider-onboarding" not in runtime_release_gate["blockers"]
        assert "restore-business-probes" not in runtime_release_gate["blockers"]
        assert set(runtime_release_gate["blockers"]) == {
        "personal-ingress", "official-release",
        }
        assert runtime_selection["required"][0]["source"] == (
            "deployment/server/oc-app.Dockerfile"
        )
        assert "omnigent" not in runtime_release_gate["deferred_optional"]
        assert "resident-hermes" not in runtime_release_gate["deferred_optional"]
        forbidden_runtime_root = root / "forbidden-runtime-selection"
        (forbidden_runtime_root / "deployment").mkdir(parents=True)
        forbidden_runtime = json.loads(
            (ROOT / "deployment/personal-runtime.json").read_text(encoding="utf-8"),
        )
        forbidden_runtime["deferred_optional"].append("resident-hermes")
        (forbidden_runtime_root / "deployment/personal-runtime.json").write_text(
            json.dumps(forbidden_runtime), encoding="utf-8",
        )
        for row in forbidden_runtime["required"]:
            source = forbidden_runtime_root / row["source"]
            source.parent.mkdir(parents=True, exist_ok=True)
            source.write_text("fixture", encoding="utf-8")
        try:
            load_runtime_selection(forbidden_runtime_root)
        except RuntimeSelectionError as error:
            assert "external Distribution boundary" in str(error)
        else:
            raise AssertionError("runtime selection reintroduced resident Hermes")
        ingress_plan = existing_ingress_plan("octopus.example.com")
        assert ingress_plan["schema"] == INGRESS_PLAN_SCHEMA
        assert ingress_plan["applies_changes"] is False
        assert ingress_plan["reloads_existing_edge"] is False
        assert ingress_plan["upstream"] == "http://127.0.0.1:8787"
        assert "octopus.example.com" in ingress_plan["snippets"]["caddy-site"]
        try:
            existing_ingress_plan("octopus.example.com\ninclude /tmp/evil")
        except ValueError as error:
            assert "hostname" in str(error)
        else:
            raise AssertionError("unsafe ingress hostname was accepted")
        try:
            render_cloud_init(
                installer_url="https://releases.contextoctopus.com/installer",
                installer_sha256="1" * 64,
                release_url="https://releases.contextoctopus.com/personal.tar",
            )
        except ValueError as error:
            assert "installer acquisition interface" in str(error)
        else:
            raise AssertionError("unreleased cloud bootstrap was rendered")
        cloud_init = render_cloud_init(
            installer_url="https://releases.contextoctopus.com/installer",
            installer_sha256="1" * 64,
            release_url="https://releases.contextoctopus.com/personal.tar",
            installer_interface=CLOUD_ACQUISITION_INTERFACE,
        )
        assert cloud_init.startswith("#cloud-config\n")
        assert "get.docker.com" not in cloud_init
        assert "--proto\",\"=https" in cloud_init
        assert "--proto-redir\",\"=https" in cloud_init
        assert "API_TOKEN" not in cloud_init
        assert "acquire-release" in cloud_init
        assert "--release-destination" in cloud_init
        assert "--non-interactive-first-boot" not in cloud_init
        assert 'contextoctopus-installer","install"' not in cloud_init
        assert '"/usr/bin/curl"' in cloud_init
        assert '"/usr/bin/sha256sum"' in cloud_init
        assert '"/usr/bin/install"' in cloud_init
        assert len(cloud_init.encode()) < 64 * 1024
        try:
            render_cloud_init(
                installer_url="https://releases.contextoctopus.com/installer?token=secret",
                installer_sha256="1" * 64,
                release_url="https://releases.contextoctopus.com/personal.tar",
                installer_interface=CLOUD_ACQUISITION_INTERFACE,
            )
        except ValueError as error:
            assert "public HTTPS" in str(error)
        else:
            raise AssertionError("secret-bearing cloud-init URL was accepted")
        try:
            render_cloud_init(
                installer_url="https://127.0.0.1/installer",
                installer_sha256="1" * 64,
                release_url="https://releases.contextoctopus.com/personal.tar",
                installer_interface=CLOUD_ACQUISITION_INTERFACE,
            )
        except ValueError as error:
            assert "public HTTPS" in str(error)
        else:
            raise AssertionError("host-local cloud bootstrap URL was accepted")
        instance_parent = root / "private"
        instance_parent.mkdir(mode=0o700)
        instance_root = instance_parent / "instance"
        instance = initialize_instance(
            instance_root,
            target="local",
            instance_id="a" * 32,
            created_at="2026-10-29T10:00:00Z",
            apply=True,
        )
        assert instance["reconciled"] is False
        assert (instance_root / "state/instance.json").stat().st_mode & 0o777 == 0o600
        assert all((instance_root / name).stat().st_mode & 0o777 == 0o700 for name in (
            "config", "data", "releases", "backups", "state",
        ))
        again = initialize_instance(
            instance_root,
            target="local",
            instance_id="a" * 32,
            created_at="2026-10-29T10:01:00Z",
            apply=True,
        )
        assert again["reconciled"] is True
        assert again["created_at"] == "2026-10-29T10:00:00Z"
        with maintenance_lock(instance_root):
            try:
                with maintenance_lock(instance_root):
                    raise AssertionError("unreachable")
            except InstanceError as error:
                assert str(error) == "another lifecycle operation is active"
            else:
                raise AssertionError("concurrent lifecycle mutation was accepted")
        try:
            initialize_instance(
                instance_root,
                target="existing-server",
                instance_id="a" * 32,
                created_at="2026-10-29T10:00:00Z",
                apply=True,
            )
        except InstanceError as error:
            assert "target does not match" in str(error)
        else:
            raise AssertionError("existing instance target was silently changed")

        releases = instance_root / "releases"
        release_id_v1 = "1.1.0-" + "1" * 12
        release_id_v2 = "1.2.0-" + "2" * 12
        (releases / release_id_v1).mkdir(mode=0o700)
        (releases / release_id_v2).mkdir(mode=0o700)
        first_switch = switch_release(instance_root, release_id_v1, apply=True)
        assert first_switch == {"current": release_id_v1, "previous": None, "changed": True}
        second_switch = switch_release(instance_root, release_id_v2, apply=True)
        assert second_switch == {
            "current": release_id_v2, "previous": release_id_v1, "changed": True,
        }
        assert (releases / "current").readlink() == Path(release_id_v2)
        assert (releases / "previous").readlink() == Path(release_id_v1)
        rolled_back = rollback_release(instance_root, apply=True)
        assert rolled_back["rollback"] is True
        assert rolled_back["current"] == release_id_v1
        assert rolled_back["previous"] == release_id_v2
        release_id_v3 = "1.3.0-" + "3" * 12
        (releases / release_id_v3).mkdir(mode=0o700)
        real_replace = os.replace

        def fail_current_pointer(source, destination):
            if Path(destination).name == "current":
                raise OSError("injected current pointer failure")
            return real_replace(source, destination)

        with mock.patch("deployment.instance.os.replace", side_effect=fail_current_pointer):
            try:
                switch_release(instance_root, release_id_v3, apply=True)
            except InstanceError as error:
                assert str(error) == "release pointer switch failed"
            else:
                raise AssertionError("partial release pointer switch was accepted")
        assert (releases / "current").readlink() == Path(release_id_v1)
        assert (releases / "previous").readlink() == Path(release_id_v2)
        assert not list(releases.glob(".*-previous-*"))
        assert not list(releases.glob(".current-*"))

        pairing_calls = []
        exchange_count = 0
        activation_signing_key = Ed25519PrivateKey.generate()
        activation_public = activation_signing_key.public_key()
        activation_der = activation_public.public_bytes(
            serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo,
        )
        activation_public_pem = activation_public.public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo,
        ).decode()
        activation_key_id = hashlib.sha256(activation_der).hexdigest()[:24]

        def decode_urlsafe(value):
            return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))

        def pairing_post(url, body):
            nonlocal exchange_count
            pairing_calls.append((url, body))
            identity = ensure_instance_identity(instance_root)
            public_key = serialization.load_pem_public_key(
                identity["public_key_pem"].encode(),
            )
            if url.endswith("/api/instances/registration-challenges"):
                assert body == {
                    "instance_id": "a" * 32,
                    "public_key_pem": identity["public_key_pem"],
                }
                return {
                    "challenge_id": "chl_official_01",
                    "nonce": "challenge-nonce-01",
                    "instance_id": "a" * 32,
                    "public_key_thumbprint": identity["public_key_thumbprint"],
                    "expires_at": "2026-10-29T10:05:00.000Z",
                }
            if url.endswith("/api/instances/claims"):
                message = "\n".join((
                    "contextoctopus.instance-registration/2",
                    body["challenge_id"], body["nonce"], body["instance_id"],
                    identity["public_key_thumbprint"],
                    "2026-10-29T10:05:00.000Z",
                    body["instance_name"], body["placement"], body["version"],
                    body["cockpit_path"],
                )).encode()
                public_key.verify(decode_urlsafe(body["proof"]), message)
                assert body["placement"] == "local"
                assert body["cockpit_path"] == "https://brain.example.com/cockpit"
                return {
                    "claim_id": "clm_official_01",
                    "claim_secret": "claim1.private-secret",
                    "human_code": "ABCD-EFGH",
                    "claim_path": "/console#claim=ABCD-EFGH",
                    "expires_at": "2026-10-29T10:15:00.000Z",
                }
            if url.endswith("/api/instances/" + "a" * 32 + "/activation"):
                message = "\n".join((
                    "contextoctopus.instance-activation-request/1",
                    "a" * 32,
                    identity["public_key_thumbprint"],
                    body["request_nonce"],
                    body["requested_at"],
                )).encode()
                public_key.verify(decode_urlsafe(body["proof"]), message)
                return {
                    "schema": "contextoctopus.instance-activation/1",
                    "instance_id": "a" * 32,
                    "plan_id": "free",
                    "catalog_version": 1,
                    "activation_token": None,
                    "verification_keys": [{
                        "key_id": activation_key_id,
                        "public_key_pem": activation_public_pem,
                    }],
                    "refreshed_at": body["requested_at"],
                }
            assert url.endswith("/api/instances/claims/clm_official_01/exchange")
            secret_digest = hashlib.sha256(body["claim_secret"].encode()).hexdigest()
            message = "\n".join((
                "contextoctopus.instance-claim-exchange/1",
                "clm_official_01", secret_digest,
                body["request_nonce"], body["requested_at"],
            )).encode()
            public_key.verify(decode_urlsafe(body["proof"]), message)
            exchange_count += 1
            if exchange_count == 1:
                return {"state": "pending", "retry_after_seconds": 2}
            return {
                "state": "claimed",
                "instance_id": "a" * 32,
                "plan_id": "free",
                "account": {
                    "owner_id": "owner-123456789abc",
                    "email": "owner@example.com",
                    "display_name": "Private Owner",
                    "issuer": "https://api.workos.com",
                    "subject": "user_owner",
                },
            }

        pairing_status = {
            "schema": STATUS_SCHEMA,
            "installed": True,
            "live": True,
            "ready": True,
            "instance_id": "a" * 32,
            "release_id": release_id_v1,
            "version": "1.1.0",
        }
        paired = pair_instance(
            instance_root,
            "https://oc.example.com",
            pairing_status,
            instance_name="My private brain",
            cockpit_url="https://brain.example.com/cockpit",
            post=pairing_post,
        )
        assert paired["state"] == "waiting_for_owner"
        assert paired["claim_url"] == "https://oc.example.com/console#claim=ABCD-EFGH"
        assert "claim_secret" not in paired
        assert (instance_root / "config" / KEY_FILE).stat().st_mode & 0o777 == 0o600
        assert (instance_root / "config" / CLAIM_FILE).stat().st_mode & 0o777 == 0o600
        assert "claim1.private-secret" in (
            instance_root / "config" / CLAIM_FILE
        ).read_text(encoding="utf-8")
        claim_review = pairing_review(instance_root)
        assert claim_review["claim_url"] == "https://oc.example.com/console#claim=ABCD-EFGH"
        assert "claim_secret" not in claim_review
        try:
            pair_instance(
                instance_root,
                "https://oc.example.com",
                pairing_status,
                instance_name="My private brain",
                cockpit_url="https://brain.example.com/cockpit",
                post=pairing_post,
                now=lambda: datetime.datetime(
                    2026, 10, 29, 10, 14, tzinfo=datetime.UTC,
                ),
            )
        except PairingError as error:
            assert str(error) == "an Instance claim is already pending"
        else:
            raise AssertionError("live Instance claim was replaced")
        renewed_pair = pair_instance(
            instance_root,
            "https://oc.example.com",
            pairing_status,
            instance_name="My private brain",
            cockpit_url="https://brain.example.com/cockpit",
            post=pairing_post,
            now=lambda: datetime.datetime(
                2026, 10, 29, 10, 16, tzinfo=datetime.UTC,
            ),
        )
        assert renewed_pair["state"] == "waiting_for_owner"
        assert renewed_pair["human_code"] == "ABCD-EFGH"
        setup_plan = first_boot_plan(instance_root)
        assert setup_plan["schema"] == FIRST_BOOT_PLAN_SCHEMA
        assert setup_plan["local_password_created"] is False
        setup_claims = iter((
            {
                "schema": "contextoctopus.instance-pairing/1",
                "state": "waiting_for_owner",
                "instance_id": "a" * 32,
                "retry_after_seconds": 2,
            },
            {
                "schema": "contextoctopus.instance-pairing/1",
                "state": "claimed",
                "instance_id": "a" * 32,
                "plan_id": "free",
                "owner": {
                    "id": "owner-123456789abc",
                    "email": "owner@example.com",
                    "display_name": "Private Owner",
                },
            },
        ))
        opened_urls: list[str] = []
        waited: list[float] = []
        owner_arguments: list[dict] = []
        setup_notifications: list[dict] = []
        setup_docker = root / "setup-docker"
        setup_docker.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        setup_docker.chmod(0o700)

        def setup_owner_executor(root_path, endpoint, status, **kwargs):
            assert root_path == instance_root
            assert endpoint == "http://127.0.0.1:8787"
            assert status == pairing_status
            owner_arguments.append(kwargs)
            return {
                "login_url": "http://127.0.0.1:8787/v1/auth/start?return_to=%2Fconsole",
            }

        setup_result = complete_first_boot(
            instance_root,
            "http://127.0.0.1:8787",
            pairing_status,
            docker=setup_docker,
            timeout_seconds=30,
            open_browser=lambda url: not opened_urls.append(url),
            clock=lambda: 0.0,
            sleep=waited.append,
            claim_reader=lambda root_path: next(setup_claims),
            activation_reader=lambda root_path: {
                "state": "free", "plan_id": "free",
            },
            owner_executor=setup_owner_executor,
            review_notifier=setup_notifications.append,
            apply=True,
        )
        assert setup_result["schema"] == FIRST_BOOT_RESULT_SCHEMA
        assert setup_result["state"] == "ready_for_login"
        assert setup_result["local_password_created"] is False
        assert waited == [2.0]
        assert opened_urls == [
            "https://oc.example.com/console#claim=ABCD-EFGH",
            "http://127.0.0.1:8787/v1/auth/start?return_to=%2Fconsole",
        ]
        assert owner_arguments[0]["user_id"] == "owner-123456789abc"
        assert setup_notifications[0]["claim_url"] == (
            "https://oc.example.com/console#claim=ABCD-EFGH"
        )
        completion_path = (
            instance_root / "state" / "receipts" / "first-boot.json"
        )
        assert completion_path.stat().st_mode & 0o777 == 0o600
        resumed_setup = complete_first_boot(
            instance_root,
            "http://127.0.0.1:8787",
            pairing_status,
            docker=setup_docker,
            open_browser=lambda url: False,
            claim_reader=lambda path: (_ for _ in ()).throw(
                AssertionError("completed first boot polled Home again"),
            ),
            owner_executor=lambda *args, **kwargs: (_ for _ in ()).throw(
                AssertionError("completed first boot provisioned Owner again"),
            ),
            apply=True,
        )
        assert resumed_setup["state"] == "ready_for_login"
        completed_plan = first_boot_plan(instance_root)
        assert completed_plan["state"] == "ready_for_login"
        assert completed_plan["steps"] == ["sign-in"]
        completion_path.unlink()
        setup_clock = iter((0.0, 1.0))
        try:
            complete_first_boot(
                instance_root,
                "http://127.0.0.1:8787",
                pairing_status,
                docker=setup_docker,
                timeout_seconds=1,
                open_browser=lambda url: False,
                clock=lambda: next(setup_clock),
                sleep=lambda seconds: None,
                claim_reader=lambda root_path: {
                    "state": "waiting_for_owner",
                    "retry_after_seconds": 2,
                },
                activation_reader=lambda root_path: (_ for _ in ()).throw(
                    AssertionError("activation ran before claim acceptance"),
                ),
                owner_executor=lambda *args, **kwargs: (_ for _ in ()).throw(
                    AssertionError("Owner ran before claim acceptance"),
                ),
                apply=True,
            )
        except FirstBootError as error:
            assert str(error) == "Instance claim was not accepted before the timeout"
        else:
            raise AssertionError("first boot waited without a bounded claim timeout")
        try:
            claim_status(
                instance_root,
                post=lambda *args: (_ for _ in ()).throw(
                    AssertionError("expired local claim reached Home"),
                ),
                now=lambda: datetime.datetime(
                    2026, 10, 29, 10, 16, tzinfo=datetime.UTC,
                ),
            )
        except PairingError as error:
            assert str(error) == "Instance claim has expired; start pairing again"
        else:
            raise AssertionError("expired local claim was polled")
        pending_pair = claim_status(
            instance_root,
            post=pairing_post,
            now=lambda: datetime.datetime(2026, 10, 29, 10, 3, tzinfo=datetime.UTC),
        )
        assert pending_pair["state"] == "waiting_for_owner"
        claimed_pair = claim_status(
            instance_root,
            post=pairing_post,
            now=lambda: datetime.datetime(2026, 10, 29, 10, 4, tzinfo=datetime.UTC),
        )
        assert claimed_pair["state"] == "claimed"
        assert claimed_pair["owner"]["email"] == "owner@example.com"
        assert not (instance_root / "config" / CLAIM_FILE).exists()
        binding_path = instance_root / "config" / BINDING_FILE
        assert binding_path.stat().st_mode & 0o777 == 0o600
        binding_text = binding_path.read_text(encoding="utf-8")
        assert "claim1.private-secret" not in binding_text
        calls_before_restart = len(pairing_calls)
        restarted_pair = claim_status(instance_root, post=pairing_post)
        assert restarted_pair["state"] == "claimed"
        assert len(pairing_calls) == calls_before_restart
        activation = refresh_activation(
            instance_root,
            post=pairing_post,
            now=lambda: datetime.datetime(2026, 10, 29, 10, 5, tzinfo=datetime.UTC),
        )
        assert activation["state"] == "free"
        assert activation["plan_id"] == "free"
        activation_cache = instance_root / "config" / ACTIVATION_CACHE_FILE
        assert activation_cache.stat().st_mode & 0o777 == 0o600
        assert "activation_token" in activation_cache.read_text(encoding="utf-8")
        assert "proof" not in activation_cache.read_text(encoding="utf-8")
        try:
            pair_instance(
                instance_root,
                "https://oc.example.com",
                pairing_status,
                instance_name="My private brain",
                post=pairing_post,
            )
        except PairingError as error:
            assert str(error) == "Instance is already paired"
        else:
            raise AssertionError("paired Instance started a second claim")

        foreign_root = instance_parent / "foreign"
        foreign_root.mkdir(mode=0o700)
        (foreign_root / "user-file").write_text("not ours", encoding="utf-8")
        try:
            initialize_instance(
                foreign_root,
                target="local",
                instance_id="b" * 32,
                created_at="2026-10-29T10:00:00Z",
                apply=True,
            )
        except InstanceError as error:
            assert str(error) == "unowned material exists in instance root"
        else:
            raise AssertionError("unowned instance root was accepted")

        nested_root = root / "new-parent" / "instance"
        nested = initialize_instance(
            nested_root,
            target="local",
            instance_id="c" * 32,
            created_at="2026-10-29T10:00:00Z",
            apply=True,
        )
        assert nested["reconciled"] is False
        assert nested_root.parent.stat().st_mode & 0o777 == 0o700

        release_v1 = load_release(_release(root, data_format=1))
        release_v2 = load_release(_release(root, data_format=2))
        release_v1_patch = load_release(_release(
            root,
            data_format=1,
            version="1.1.1",
            directory="release-1-patch",
        ))
        release_v1_next = load_release(_release(
            root,
            data_format=1,
            version="1.1.2",
            directory="release-1-next",
        ))
        legacy_panel_root = _release(
            root,
            data_format=1,
            version="1.0.9",
            directory="legacy-panel-release",
        )
        legacy_panel_manifest = json.loads(
            (legacy_panel_root / "release.json").read_text(encoding="utf-8"),
        )
        legacy_panel_manifest["images"].insert(1, {
            "name": "panel",
            "reference": (
                "oc.enjoyapier.cloud/contextoctopus/personal/panel@sha256:"
                + "9" * 64
            ),
        })
        (legacy_panel_root / "release.json").write_text(
            json.dumps(legacy_panel_manifest, sort_keys=True), encoding="utf-8",
        )
        try:
            load_release(legacy_panel_root)
        except ReleaseError:
            pass
        else:
            raise AssertionError("a new release could reintroduce the retired Panel")
        legacy_panel_release = load_installed_release(legacy_panel_root)
        assert {image["name"] for image in legacy_panel_release.images} == {
            "edge", "panel", "oc-app", "kanboard", "omnigent", "postgres",
            "work-automation",
        }

        foreign_legacy_root = _release(
            root,
            data_format=1,
            version="1.0.8",
            directory="foreign-legacy-panel-release",
        )
        foreign_legacy_manifest = json.loads(
            (foreign_legacy_root / "release.json").read_text(encoding="utf-8"),
        )
        foreign_legacy_manifest["images"].insert(1, {
            "name": "panel",
            "reference": (
                "oc.enjoyapier.cloud/contextoctopus/personal/edge@sha256:"
                + "8" * 64
            ),
        })
        (foreign_legacy_root / "release.json").write_text(
            json.dumps(foreign_legacy_manifest, sort_keys=True), encoding="utf-8",
        )
        try:
            load_installed_release(foreign_legacy_root)
        except ReleaseError as error:
            assert "wrong official repository" in str(error)
        else:
            raise AssertionError("legacy compatibility accepted a foreign Panel image")
        release_schema = json.loads(
            (ROOT / "deployment/schemas/release.schema.json").read_text(encoding="utf-8"),
        )
        validators.validator_for(release_schema).check_schema(release_schema)
        validate(
            json.loads((release_v1.root / "release.json").read_text(encoding="utf-8")),
            release_schema,
        )
        schema_unsafe_probe = json.loads(
            (release_v1.root / "release.json").read_text(encoding="utf-8"),
        )
        schema_unsafe_probe["probes"][0]["url"] = "http://127.0.0.1:2375/version"
        try:
            validate(schema_unsafe_probe, release_schema)
        except ValidationError:
            pass
        else:
            raise AssertionError("portable release schema accepted another host port")
        inspection = release_v1.inspection()
        assert inspection["schema"] == INSPECTION_SCHEMA
        assert inspection["content_valid"] is True
        assert inspection["signature_verified"] is False
        assert inspection["installable"] is False
        assert inspection["blockers"] == ["signature-not-verified"]
        assert release_v1.release_id.startswith("1.1.0-")
        assert release_v1.recovery_owners == ("oc-owned", "kanboard-owned")
        missing_signature = verify_release_signature(release_v1)
        assert missing_signature == {
            "schema": SIGNATURE_SCHEMA,
            "verified": False,
            "reason": "signature-missing",
        }
        test_private_key = Ed25519PrivateKey.generate()
        test_public_key = test_private_key.public_key().public_bytes(
            serialization.Encoding.Raw,
            serialization.PublicFormat.Raw,
        )
        test_private_key_path = root / "test-release-key.pem"
        test_private_key_path.write_bytes(test_private_key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        ))
        test_private_key_path.chmod(0o600)
        sign_release(
            release_v1,
            test_private_key_path,
            expected_public_key=test_public_key,
            apply=True,
        )
        cryptographic_signature = verify_release_signature(
            release_v1,
            public_key=test_public_key,
        )
        assert cryptographic_signature["verified"] is True
        assert cryptographic_signature["authority"] == SIGNATURE_AUTHORITY
        assert cryptographic_signature["algorithm"] == SIGNATURE_ALGORITHM
        assert verify_release_signature(release_v1)["verified"] is False
        for candidate_release in (release_v1_patch, release_v1_next, release_v2):
            (candidate_release.root / SIGNATURE_FILE).write_text("{}", encoding="utf-8")
        verified_signature = _trusted_signature(release_v1)
        patch_signature = _trusted_signature(release_v1_patch)
        next_signature = _trusted_signature(release_v1_next)
        v2_signature = _trusted_signature(release_v2)
        release_archive = root / "contextoctopus-release.tar.gz"
        with tarfile.open(release_archive, mode="w:gz") as package:
            for name in (
                "release.json", SIGNATURE_FILE, "compose.yaml", "config.schema.json",
            ):
                package.add(release_v1.root / name, arcname=name, recursive=False)
        offline_acquisition = plan_release_acquisition(
            root / "planned-offline-release",
            archive=release_archive,
        )
        assert offline_acquisition["schema"] == ACQUISITION_PLAN_SCHEMA
        assert offline_acquisition["allowed"] is True
        assert offline_acquisition["network_access"] is False
        https_acquisition = plan_release_acquisition(
            root / "planned-download-release",
            url="https://releases.contextoctopus.com/personal.tar",
        )
        assert https_acquisition["allowed"] is True
        assert https_acquisition["network_access"] is True
        assert https_acquisition["credentials_allowed_in_url"] is False
        fallback_acquisition = plan_release_acquisition(
            root / "planned-fallback-download-release",
            url="https://oc.enjoyapier.cloud/releases/personal/1.2.3/release.tar.gz",
        )
        assert fallback_acquisition["allowed"] is True
        wrong_fallback_path = plan_release_acquisition(
            root / "planned-wrong-fallback-path",
            url="https://oc.enjoyapier.cloud/personal/1.2.3/release.tar.gz",
        )
        assert wrong_fallback_path["allowed"] is False
        foreign_acquisition = plan_release_acquisition(
            root / "planned-foreign-download",
            url="https://downloads.example.com/personal.tar",
        )
        assert foreign_acquisition["allowed"] is False
        assert any("trusted" in blocker for blocker in foreign_acquisition["blockers"])
        embedded_verifier = plan_release_acquisition(
            root / "planned-without-verifier",
            archive=release_archive,
        )
        assert embedded_verifier["allowed"] is True
        assert embedded_verifier["trust_gate"] == "pinned-contextoctopus-release-key"
        ambiguous_source = plan_release_acquisition(
            root / "planned-ambiguous-release",
            archive=release_archive,
            url="https://releases.contextoctopus.com/personal.tar",
        )
        assert ambiguous_source["allowed"] is False
        assert "choose-exactly-one-release-source" in ambiguous_source["blockers"]
        with mock.patch(
            "deployment.acquire.verify_release_signature",
            side_effect=_trusted_signature,
        ):
            acquired_release, acquired_signature = acquire_release_archive(
                release_archive,
                root / "acquired-release",
                apply=True,
            )
        assert acquired_release.release_id == release_v1.release_id
        assert acquired_signature["verified"] is True
        assert acquired_release.root == root / "acquired-release"
        archive_bytes = release_archive.read_bytes()

        class DownloadResponse(io.BytesIO):
            def __init__(self, content, final_url):
                super().__init__(content)
                self.headers = {"Content-Length": str(len(content))}
                self._final_url = final_url

            def geturl(self):
                return self._final_url

        def release_opener(request, timeout):
            assert request.full_url == "https://releases.contextoctopus.com/personal.tar"
            assert timeout == 60
            return DownloadResponse(archive_bytes, request.full_url)

        with mock.patch(
            "deployment.acquire.verify_release_signature",
            side_effect=_trusted_signature,
        ):
            downloaded_release, downloaded_signature = acquire_release_url(
                "https://releases.contextoctopus.com/personal.tar",
                root / "downloaded-release",
                opener=release_opener,
                apply=True,
            )
        assert downloaded_release.release_id == release_v1.release_id
        assert downloaded_signature["verified"] is True

        def downgraded_opener(request, timeout):
            return DownloadResponse(archive_bytes, "http://releases.example/personal.tar")

        try:
            acquire_release_url(
                "https://releases.contextoctopus.com/personal.tar",
                root / "downgraded-release",
                opener=downgraded_opener,
                apply=True,
            )
        except AcquisitionError as error:
            assert "public HTTPS" in str(error)
        else:
            raise AssertionError("HTTPS-to-HTTP release redirect was accepted")
        assert not (root / "downgraded-release").exists()
        try:
            acquire_release_url(
                "https://localhost/release.tar",
                root / "local-service-release",
                opener=lambda request, timeout: (_ for _ in ()).throw(
                    AssertionError("host-local URL reached the network opener"),
                ),
                apply=True,
            )
        except AcquisitionError as error:
            assert "public HTTPS" in str(error)
        else:
            raise AssertionError("host-local release URL was accepted")
        malicious_archive = root / "malicious-release.tar.gz"
        with tarfile.open(malicious_archive, mode="w:gz") as package:
            package.add(
                release_v1.root / "release.json",
                arcname="../release.json",
                recursive=False,
            )
        try:
            acquire_release_archive(
                malicious_archive,
                root / "must-not-exist",
                apply=True,
            )
        except AcquisitionError as error:
            assert "path is unsafe" in str(error)
        else:
            raise AssertionError("path-traversing release archive was accepted")
        assert not (root / "must-not-exist").exists()
        bindings = validate_recovery_bindings(ROOT)
        assert bindings["ok"] is True
        assert set(bindings["checks"]) == {
            "kanboard-owned", "notebook-dr", "oc-owned",
        }
        recovery_plan = plan_backup(release_v1, root / "private-recovery.json")
        assert recovery_plan["schema"] == RECOVERY_PLAN_SCHEMA
        assert recovery_plan["allowed"] is True
        assert recovery_plan["automatic_resume"] is False
        assert recovery_plan["complete_instance_checkpoint"] is False
        assert [job["id"] for job in recovery_plan["jobs"]] == [
            "oc-owned", "kanboard-owned",
        ]
        capture_receipt, verification_receipts = _recovery_receipts(release_v1)
        backup_evidence = build_backup_evidence(
            release_v1,
            capture_receipt,
            verification_receipts,
            instance_id="d" * 32,
            operation_id="b" * 32,
            verified_at="2026-10-29T10:30:00Z",
        )
        assert backup_evidence["schema"] == BACKUP_EVIDENCE_SCHEMA
        assert backup_evidence["release_id"] == release_v1.release_id
        assert [row["owner"] for row in backup_evidence["owners"]] == [
            "oc-owned", "kanboard-owned",
        ]
        assert validate_backup_evidence(release_v1, backup_evidence) == backup_evidence
        wrong_release_evidence = {**backup_evidence, "release_id": release_v2.release_id}
        try:
            validate_backup_evidence(release_v1, wrong_release_evidence)
        except RecoveryEvidenceError as error:
            assert "different release" in str(error)
        else:
            raise AssertionError("backup evidence from a different release was accepted")
        missing_verification = verification_receipts[:-1]
        try:
            build_backup_evidence(
                release_v1,
                capture_receipt,
                missing_verification,
                instance_id="d" * 32,
                operation_id="c" * 32,
                verified_at="2026-10-29T10:30:00Z",
            )
        except RecoveryEvidenceError as error:
            assert "every release owner" in str(error)
        else:
            raise AssertionError("incomplete owner verification was accepted")

        backup_argv = recovery_command(
            "backup",
            config=root / "private-recovery.json",
            jobs=release_v1.recovery_owners,
            python=Path("/usr/bin/python3"),
        )
        assert backup_argv[:4] == (
            "/usr/bin/python3", "-B", "ops/recovery/cli.py", "run",
        )
        assert backup_argv[-3:] == ("--apply", "--source-stopped", "--approved-window")
        verify_argv = recovery_command(
            "verify",
            config=root / "private-recovery.json",
            jobs=("oc-owned",),
            run_id="retained-run-id",
            python=Path("/usr/bin/python3"),
        )
        assert verify_argv[-2:] == ("--verification-level", "decrypted-owner-verify")
        restore_argv = recovery_command(
            "restore",
            config=root / "private-recovery.json",
            jobs=("oc-owned",),
            run_id="retained-run-id",
            target=root / "isolated-restore",
            python=Path("/usr/bin/python3"),
        )
        assert restore_argv[-2:] == ("--apply", "--approved-window")
        assert "--source-stopped" not in restore_argv
        try:
            recovery_command(
                "restore",
                config=root / "private-recovery.json",
                jobs=("oc-owned", "kanboard-owned"),
                run_id="retained-run-id",
                target=root / "isolated-restore",
                python=Path("/usr/bin/python3"),
            )
        except ValueError as error:
            assert "one job" in str(error)
        else:
            raise AssertionError("multi-owner restore was accepted")

        invalid_release = root / "invalid-release"
        invalid_release.mkdir()
        (invalid_release / "release.json").write_text("{}", encoding="utf-8")
        try:
            load_release(invalid_release)
        except ReleaseError as error:
            assert str(error) == "invalid release manifest fields"
        else:
            raise AssertionError("invalid release was accepted")

        imprecise_release = _release(root, data_format=9)
        imprecise_manifest = json.loads(
            (imprecise_release / "release.json").read_text(encoding="utf-8"),
        )
        imprecise_manifest["created_at"] = "2026-10-29T10:00:00.1234567Z"
        (imprecise_release / "release.json").write_text(
            json.dumps(imprecise_manifest, sort_keys=True), encoding="utf-8",
        )
        try:
            load_release(imprecise_release)
        except ReleaseError as error:
            assert str(error) == "created_at must be UTC RFC3339"
        else:
            raise AssertionError("non-portable release timestamp was accepted")

        stale_recovery = _release(root, data_format=10)
        stale_recovery_manifest = json.loads(
            (stale_recovery / "release.json").read_text(encoding="utf-8"),
        )
        stale_recovery_manifest["recovery"]["last_tested_at"] = "2026-10-29Z"
        (stale_recovery / "release.json").write_text(
            json.dumps(stale_recovery_manifest, sort_keys=True), encoding="utf-8",
        )
        try:
            load_release(stale_recovery)
        except ReleaseError as error:
            assert str(error) == "recovery last_tested_at must be UTC RFC3339"
        else:
            raise AssertionError("invalid recovery test timestamp was accepted")

        tampered = _release(root, data_format=3)
        (tampered / "compose.yaml").write_text("services:\n  injected: {}\n", encoding="utf-8")
        try:
            load_release(tampered)
        except ReleaseError as error:
            assert str(error) == "release artifact digest mismatch"
        else:
            raise AssertionError("tampered release was accepted")

        unsupported = _release(root, data_format=4)
        unsupported_manifest = json.loads((unsupported / "release.json").read_text(encoding="utf-8"))
        unsupported_manifest["recovery"]["owners"].append("unknown-database")
        (unsupported / "release.json").write_text(
            json.dumps(unsupported_manifest, sort_keys=True), encoding="utf-8",
        )
        try:
            load_release(unsupported)
        except ReleaseError as error:
            assert str(error) == "unsupported recovery owner"
        else:
            raise AssertionError("release with an untrusted recovery owner was accepted")

        unsafe_probe = _release(root, data_format=5)
        unsafe_probe_manifest = json.loads(
            (unsafe_probe / "release.json").read_text(encoding="utf-8"),
        )
        unsafe_probe_manifest["probes"][0]["url"] = (
            "http://127.0.0.1:2375/containers/json?all=true"
        )
        (unsafe_probe / "release.json").write_text(
            json.dumps(unsafe_probe_manifest, sort_keys=True), encoding="utf-8",
        )
        try:
            load_release(unsafe_probe)
        except ReleaseError as error:
            assert "loopback product edge" in str(error)
        else:
            raise AssertionError("release probe could target another host service")

        ambiguous_status = _release(root, data_format=11)
        ambiguous_status_manifest = json.loads(
            (ambiguous_status / "release.json").read_text(encoding="utf-8"),
        )
        ambiguous_status_manifest["probes"][0]["statuses"] = [True]
        (ambiguous_status / "release.json").write_text(
            json.dumps(ambiguous_status_manifest, sort_keys=True), encoding="utf-8",
        )
        try:
            load_release(ambiguous_status)
        except ReleaseError as error:
            assert str(error) == "invalid probe statuses"
        else:
            raise AssertionError("boolean probe status was accepted as an integer")

        external_compose = _release(root, data_format=6)
        external_compose_bytes = (
            "services:\n"
            "  app:\n"
            "    image: oc.enjoyapier.cloud/contextoctopus/personal/oc-app@sha256:" + "a" * 64 + "\n"
            "    env_file: /etc/contextoctopus-host-secrets\n"
        ).encode()
        (external_compose / "compose.yaml").write_bytes(external_compose_bytes)
        external_manifest = json.loads(
            (external_compose / "release.json").read_text(encoding="utf-8"),
        )
        external_manifest["compose"]["sha256"] = _digest(external_compose_bytes)
        (external_compose / "release.json").write_text(
            json.dumps(external_manifest, sort_keys=True), encoding="utf-8",
        )
        try:
            load_release(external_compose)
        except ReleaseError as error:
            assert "cannot read external files" in str(error)
        else:
            raise AssertionError("release compose could read a host env file")

        resident_agent = _release(root, data_format=7)
        resident_manifest = json.loads(
            (resident_agent / "release.json").read_text(encoding="utf-8"),
        )
        resident_manifest["images"][0] = {
            "name": "resident-hermes",
            "reference": "ghcr.io/contextoctopus/hermes@sha256:" + "a" * 64,
        }
        (resident_agent / "release.json").write_text(
            json.dumps(resident_manifest, sort_keys=True), encoding="utf-8",
        )
        try:
            load_release(resident_agent)
        except ReleaseError as error:
            assert "resident Hermes" in str(error)
        else:
            raise AssertionError("Personal release embedded a resident Hermes Agent")

        resident_service = _release(root, data_format=8)
        resident_service_bytes = (
            "services:\n"
            "  hermes-agent:\n"
            "    image: oc.enjoyapier.cloud/contextoctopus/personal/oc-app@sha256:" + "a" * 64 + "\n"
        ).encode()
        (resident_service / "compose.yaml").write_bytes(resident_service_bytes)
        resident_service_manifest = json.loads(
            (resident_service / "release.json").read_text(encoding="utf-8"),
        )
        resident_service_manifest["compose"]["sha256"] = _digest(
            resident_service_bytes,
        )
        (resident_service / "release.json").write_text(
            json.dumps(resident_service_manifest, sort_keys=True), encoding="utf-8",
        )
        try:
            load_release(resident_service)
        except ReleaseError as error:
            assert "resident Hermes service" in str(error)
        else:
            raise AssertionError("Personal Compose embedded a resident Hermes service")

        local = build_plan("local", root / "instance")
        cloud = build_plan("recommended-cloud", Path("/opt/contextoctopus"))
        existing = build_plan("existing-server", Path("/srv/contextoctopus"))

        assert local.to_dict()["schema"] == PLAN_SCHEMA
        assert {local.to_dict()["profile"], cloud.to_dict()["profile"], existing.to_dict()["profile"]} == {"personal"}
        assert local.ingress == "loopback-only"
        assert cloud.required_ports == (("0.0.0.0", 80), ("0.0.0.0", 443))
        assert cloud.observed_ports == (("127.0.0.1", 8787),)
        assert existing.required_ports == ()
        assert existing.agent_connection == "remote-distribution"
        assert local.to_dict()["release"]["reason"] == "release-input-required"
        assert local.to_dict()["release"]["status"] == "not-supplied"
        assert "install" in local.to_dict()["included_lifecycle"]
        assert local.to_dict()["steps"] == [
            "doctor", "install", "first-run-owner", "connect-agent", "use",
        ]

        try:
            build_plan("not-a-target", root / "instance")
        except ValueError as error:
            assert "unknown deployment target" in str(error)
        else:
            raise AssertionError("unknown target was accepted")
        try:
            build_plan("local", Path("relative"))
        except ValueError as error:
            assert "absolute" in str(error)
        else:
            raise AssertionError("relative root was accepted")

        def runner(command):
            if command[1:3] == ("version", "--format"):
                return _done(command, stdout="27.5.1\n")
            if command[1:3] == ("compose", "version"):
                return _done(command, stdout="2.32.4\n")
            if command[1:3] == ("compose", "ls"):
                return _done(command, stdout='[{"Name":"another-product"}]\n')
            raise AssertionError(command)

        with mock.patch("deployment.doctor.platform.system", return_value="Linux"), mock.patch(
            "deployment.doctor.platform.machine", return_value="x86_64"
        ), mock.patch("deployment.doctor.os.cpu_count", return_value=8), mock.patch(
            "deployment.doctor._memory_bytes", return_value=32 * 1024 ** 3
        ), mock.patch("deployment.doctor.shutil.disk_usage") as disk, mock.patch(
            "deployment.doctor.shutil.which", return_value="/usr/bin/docker"
        ):
            disk.return_value = mock.Mock(free=100 * 1024 ** 3)
            healthy = run_doctor(
                local, runner=runner, port_checker=lambda host, port: True,
                release_available=True,
            )
            assert healthy["schema"] == DOCTOR_SCHEMA
            assert healthy["read_only"] is True
            assert healthy["host_ready"] is True
            assert healthy["install_ready"] is True
            assert healthy["failures"] == []
            graph_store = next(check for check in healthy["checks"] if check["id"] == "managed-graph-store")
            assert graph_store["status"] == "pass" and graph_store["observed"] == "absent"
            from deployment.doctor import GRAPH_STORE, _graph_store_check
            store_root = root / "graph-store-check"
            (store_root / GRAPH_STORE).mkdir(parents=True)
            assert _graph_store_check(store_root).status == "pass"
            (store_root / GRAPH_STORE).rmdir()
            (store_root / GRAPH_STORE).symlink_to(root)
            assert _graph_store_check(store_root).status == "fail"
            trusted_release_check = next(
                check for check in healthy["checks"] if check["id"] == "personal-release"
            )
            assert trusted_release_check["observed"] == "trusted"
            project_check = next(
                check for check in healthy["checks"] if check["id"] == "compose-project-name"
            )
            assert project_check["observed"] == {
                "existing_project_count": 1,
                "contextoctopus_present": False,
            }
            cloud_ports = []
            cloud_ingress = _prepared_ingress()
            cloud_doctor_plan = build_plan(
                "recommended-cloud", root / "cloud-doctor-instance",
            )
            cloud_doctor = run_doctor(
                cloud_doctor_plan,
                runner=runner,
                port_checker=lambda host, port: cloud_ports.append((host, port)) or True,
                release_available=True,
                managed_ingress=cloud_ingress,
            )
            assert cloud_doctor["target"] == "recommended-cloud"
            assert cloud_doctor["install_ready"] is True
            assert cloud_ports == [
                ("127.0.0.1", 8787),
                ("0.0.0.0", 80),
                ("0.0.0.0", 443),
            ]
            managed_ingress_check = next(
                check for check in cloud_doctor["checks"]
                if check["id"] == "managed-ingress"
            )
            assert managed_ingress_check["status"] == "pass"
            assert managed_ingress_check["observed"]["public_origin"] == "https://8.8.8.8"
            cloud_without_ingress = run_doctor(
                cloud_doctor_plan,
                runner=runner,
                port_checker=lambda host, port: True,
                release_available=True,
            )
            assert cloud_without_ingress["install_ready"] is False
            assert "managed-ingress" in cloud_without_ingress["failures"]
            cloud_with_busy_validation_port = run_doctor(
                cloud_doctor_plan,
                runner=runner,
                port_checker=lambda host, port: port != 80,
                release_available=True,
                managed_ingress=cloud_ingress,
            )
            assert cloud_with_busy_validation_port["install_ready"] is False
            assert "ingress-port-80" in cloud_with_busy_validation_port["failures"]
            unsigned_doctor = run_doctor(
                local,
                runner=runner,
                port_checker=lambda host, port: True,
                release_reason="signature-invalid",
            )
            unsigned_release_check = next(
                check
                for check in unsigned_doctor["checks"]
                if check["id"] == "personal-release"
            )
            assert unsigned_release_check["observed"] == "signature-invalid"

            with mock.patch(
                "deployment.doctor._memory_bytes", return_value=5 * 1024 ** 3,
            ):
                minimum_memory = run_doctor(
                    local,
                    runner=runner,
                    port_checker=lambda host, port: True,
                    release_available=True,
                )
            minimum_memory_check = next(
                check for check in minimum_memory["checks"]
                if check["id"] == "memory"
            )
            assert minimum_memory_check["status"] == "warn"
            assert minimum_memory_check["expected"] == {
                "minimum": 5,
                "recommended": 16,
                "unit": "GiB",
            }
            assert "memory" not in minimum_memory["failures"]

            with mock.patch(
                "deployment.doctor._memory_bytes",
                return_value=int(4.99 * 1024 ** 3),
            ):
                below_minimum_memory = run_doctor(
                    local,
                    runner=runner,
                    port_checker=lambda host, port: True,
                    release_available=True,
                )
            below_minimum_memory_check = next(
                check for check in below_minimum_memory["checks"]
                if check["id"] == "memory"
            )
            assert below_minimum_memory_check["status"] == "fail"
            assert "memory" in below_minimum_memory["failures"]

            install = plan_install(local, healthy, release_v1, signature_verified=True)
            assert install["allowed"] is True
            assert "persist-canonical-private-config" in install["steps"]
            assert "generate-private-config" not in install["steps"]
            assert install["steps"][-1] == "offer-agent-connection"
            unsigned = plan_install(local, healthy, release_v1, signature_verified=False)
            assert unsigned["allowed"] is False
            assert unsigned["blockers"] == ["signature-not-verified"]

            private_config = root / "private-config.json"
            private_config.write_text(json.dumps({
                "schema": CONFIG_SCHEMA,
                "environment": {"API_TOKEN": "literal$token'quote"},
            }), encoding="utf-8")
            private_config.chmod(0o600)
            loaded_environment = load_config(private_config, release_v1)
            assert loaded_environment == {"API_TOKEN": "literal$token'quote"}
            assert render_environment(loaded_environment) == (
                b'API_TOKEN="literal$$token\'quote"\n'
            )
            assert render_environment({
                "BACKSLASH": "ends-with-backslash\\",
                "DOUBLE_QUOTE": 'double"quote',
            }) == (
                b'BACKSLASH="ends-with-backslash\\\\"\n'
                b'DOUBLE_QUOTE="double\\"quote"\n'
            )
            replacement_environment = root / "replace-runtime.env"
            write_environment(replacement_environment, {"VALUE": "before"}, apply=True)
            try:
                write_environment(replacement_environment, {"VALUE": "after"}, apply=True)
            except ConfigError:
                pass
            else:
                raise AssertionError("runtime environment changed without replacement authority")
            write_environment(
                replacement_environment,
                {"VALUE": "after"},
                replace=True,
                apply=True,
            )
            assert replacement_environment.read_bytes() == b'VALUE="after"\n'
            assert replacement_environment.stat().st_mode & 0o777 == 0o600
            replacement_private = root / "replace-private.json"
            write_private_config(replacement_private, {"VALUE": "before"}, apply=True)
            try:
                write_private_config(replacement_private, {"VALUE": "after"}, apply=True)
            except ConfigError:
                pass
            else:
                raise AssertionError("private configuration changed without replacement authority")
            write_private_config(
                replacement_private,
                {"VALUE": "after"},
                replace=True,
                apply=True,
            )
            assert json.loads(replacement_private.read_text(encoding="utf-8")) == {
                "schema": CONFIG_SCHEMA,
                "environment": {"VALUE": "after"},
            }
            assert replacement_private.stat().st_mode & 0o777 == 0o600
            docker = root / "docker"
            docker.write_text("fixture", encoding="utf-8")
            docker.chmod(0o700)
            initialize_instance(
                local.instance_root,
                target=local.target,
                instance_id="d" * 32,
                created_at="2026-10-29T11:00:00Z",
                apply=True,
            )
            write_private_config(
                local.instance_root / "config/instance.json",
                loaded_environment,
                apply=True,
            )
            write_environment(
                local.instance_root / "config/runtime.env",
                {"CONTEXTOCTOPUS_EDGE_IMAGE": "stale-partial-release"},
                apply=True,
            )
            install_calls = []
            install_lock_observed = []
            compose_model = {
                "services": {
                    image["name"]: {
                        "image": image["reference"],
                        **({"ports": [{
                            "host_ip": "127.0.0.1", "published": "8787", "target": 8787,
                        }]} if image["name"] == "edge" else {}),
                        **({"ports": [{
                            "host_ip": "127.0.0.1", "published": "6767", "target": 8000,
                        }]} if image["name"] == "omnigent" else {}),
                    }
                    for image in release_v1.images
                },
                "networks": {"default": {"external": False}},
            }

            def install_runner(command, cwd):
                install_calls.append((tuple(command), cwd))
                if command[-3:] == ("config", "--format", "json"):
                    try:
                        with maintenance_lock(local.instance_root):
                            raise AssertionError("unreachable")
                    except InstanceError as error:
                        install_lock_observed.append(str(error))
                    return _done(command, stdout=json.dumps(compose_model))
                return _done(command)

            receipt = execute_install(
                local,
                healthy,
                release_v1,
                verified_signature,
                private_config=private_config,
                instance_id="d" * 32,
                installed_at="2026-10-29T11:00:00Z",
                docker=docker,
                runner=install_runner,
                probe=lambda item: item["id"] == "app-ready",
                apply=True,
            )
            assert receipt["schema"] == INSTALL_RECEIPT_SCHEMA
            assert receipt["ok"] is True
            assert receipt["agent_connection"] == "not-started"
            assert receipt["signature_authority"] == SIGNATURE_AUTHORITY
            assert receipt["signature_key_id"] == RELEASE_KEY_ID
            assert install_lock_observed == ["another lifecycle operation is active"]
            with mock.patch(
                "deployment.executor.current_architecture", return_value="s390x",
            ):
                try:
                    execute_install(
                        local,
                        healthy,
                        release_v1,
                        verified_signature,
                        private_config=private_config,
                        instance_id="d" * 32,
                        installed_at="2026-10-29T11:00:00Z",
                        docker=docker,
                        runner=install_runner,
                        probe=lambda item: True,
                        apply=True,
                    )
                except InstallError as error:
                    assert str(error) == "release-does-not-support-host-architecture"
                else:
                    raise AssertionError("unsupported release architecture was installed")
            assert (local.instance_root / "releases/current").readlink() == Path(release_v1.release_id)
            assert (local.instance_root / "config/runtime.env").stat().st_mode & 0o777 == 0o600
            assert (local.instance_root / "config/instance.json").stat().st_mode & 0o777 == 0o600
            canonical_config = json.loads(
                (local.instance_root / "config/instance.json").read_text(encoding="utf-8"),
            )
            assert canonical_config == {
                "schema": CONFIG_SCHEMA,
                "environment": {"API_TOKEN": "literal$token'quote"},
            }
            runtime_environment = (local.instance_root / "config/runtime.env").read_text(encoding="utf-8")
            assert "stale-partial-release" not in runtime_environment
            assert "literal$$token" in runtime_environment
            assert str(local.instance_root / "data") in runtime_environment
            assert 'OC_PLAN_ENFORCED="1"' in runtime_environment
            assert "OC_PLAN_AUTO_REFRESH" not in runtime_environment
            flattened_commands = [call[0] for call in install_calls]
            assert any("pull" in command for command in flattened_commands)
            assert any("up" in command for command in flattened_commands)
            assert not any("prune" in command or "build" in command for command in flattened_commands)

            personal_release = load_release(_personal_release(root))
            personal_signature = _trusted_signature(personal_release)
            personal_config = root / "personal-private-config.json"
            personal_config.write_text(json.dumps({
                "schema": CONFIG_SCHEMA,
                "environment": personal_input,
            }), encoding="utf-8")
            personal_config.chmod(0o600)
            personal_placement = build_plan("local", root / "personal-instance")
            personal_doctor = {
                "host_ready": True,
                "target": "local",
                "instance_root": str(personal_placement.instance_root),
            }
            personal_images = {
                image["name"]: image["reference"]
                for image in personal_release.images
            }
            built_release_root = root / "built-personal-release"
            built_release = build_personal_release(
                built_release_root,
                version="2.1.0",
                created_at="2026-10-31T08:00:00Z",
                recovery_tested_at="2026-10-31T07:30:00Z",
                images=personal_images,
            )
            assert built_release["schema"] == BUILD_RESULT_SCHEMA
            assert built_release["ok"] is True
            assert built_release["signed"] is False
            assert built_release["image_count"] == 6
            assembled_release = load_release(built_release_root)
            assert assembled_release.version == "2.1.0"
            assert {row["name"] for row in assembled_release.images} == set(personal_images)
            installer_path = root / "contextoctopus-installer"
            installer_image = (
                "oc.enjoyapier.cloud/contextoctopus/personal/installer@sha256:"
                + "8" * 64
            )
            installer = build_personal_installer(
                installer_path,
                version="2.1.0",
                image=installer_image,
            )
            assert installer["schema"] == INSTALLER_BUILD_SCHEMA
            assert installer["ok"] is True
            assert installer["image"] == installer_image
            assert installer["platforms"] == ["linux/amd64", "linux/arm64"]
            assert installer_path.stat().st_mode & 0o777 == 0o700
            installer_source = installer_path.read_text(encoding="utf-8")
            assert installer_image in installer_source
            assert "unset DOCKER_HOST DOCKER_CONTEXT" in installer_source
            assert "--security-opt no-new-privileges" in installer_source
            assert "--cap-drop ALL" in installer_source
            assert "--managed-ingress-receipt" in installer_source
            assert '"$parent" != "$instance_mount/"*' in installer_source
            assert "nested read-only bind" in installer_source
            assert "eval " not in installer_source
            assert subprocess.run(
                ["bash", "-n", str(installer_path)],
                check=False,
                capture_output=True,
                text=True,
            ).returncode == 0
            try:
                build_personal_installer(
                    root / "unsafe-contextoctopus-installer",
                    version="2.1.0",
                    image="ghcr.io/attacker/installer@sha256:" + "8" * 64,
                )
            except PersonalInstallerBuildError:
                assert not (root / "unsafe-contextoctopus-installer").exists()
            else:
                raise AssertionError("untrusted installer image was accepted")
            release_workflow = (
                ROOT / ".github/workflows/release.yml"
            ).read_text(encoding="utf-8")
            assert "name: Personal source verification" in release_workflow
            assert "  contents: read" in release_workflow
            for forbidden_release_authority in (
                "packages: write",
                "id-token: write",
                "docker/login-action",
                "docker/build-push-action",
                "sigstore/cosign",
                "publish-package.sh\n",
            ):
                assert forbidden_release_authority not in release_workflow
            local_release = (
                ROOT / "deployment/official/build-official-release.sh"
            ).read_text(encoding="utf-8")
            for required_release_step in (
                "official_registry=oc.enjoyapier.cloud",
                "build_official_identity",
                "contextoctopus/official/identity",
                "--platform linux/amd64,linux/arm64",
                "--sbom=true",
                "--provenance=mode=max",
                "-m deployment.signature sign",
                "release.signature.json",
                "CONTEXTOCTOPUS_PUBLISH_RELEASE_FILES",
            ):
                assert required_release_step in local_release
            offer_publisher = (
                ROOT / "deployment/official/publish-personal-offer.sh"
            ).read_text(encoding="utf-8")
            assert "--image-name official-identity" in offer_publisher
            assert "contextoctopus/official/identity@sha256:" in offer_publisher
            assert 'row.get("name") == "panel"' not in offer_publisher
            try:
                build_personal_release(
                    root / "unsafe-built-personal-release",
                    version="2.1.0",
                    created_at="2026-10-31T08:00:00Z",
                    recovery_tested_at="2026-10-31T07:30:00Z",
                    images={
                        **personal_images,
                        "oc-app": "ghcr.io/contextoctopus/hermes@sha256:" + "f" * 64,
                    },
                )
            except PersonalReleaseBuildError:
                assert not (root / "unsafe-built-personal-release").exists()
            else:
                raise AssertionError("resident Hermes image entered a Personal release")
            personal_model = {
                "services": {
                    name: {
                        "image": personal_images[name],
                        **({
                            "ports": [{
                                "host_ip": "127.0.0.1",
                                "published": "8787",
                                "target": 8080,
                            }],
                        } if name == "edge" else {}),
                        **({
                            "ports": [{
                                "host_ip": "127.0.0.1",
                                "published": "6767",
                                "target": 8000,
                            }],
                        } if name == "omnigent" else {}),
                    }
                    for name in personal_images
                },
                "networks": {"private": {"external": False}},
            }
            personal_model["services"]["edge"]["volumes"] = [{
                "type": "tmpfs",
                "target": "/tmp",
                "tmpfs": {"size": str(16 * 1024 * 1024), "mode": 0o1777},
            }]
            personal_model["services"]["kanboard"]["volumes"] = [{
                "type": "tmpfs",
                "target": "/var/www/app/plugins",
                "tmpfs": {"size": str(16 * 1024 * 1024), "mode": 0o777},
            }, {
                "type": "tmpfs",
                "target": "/etc/nginx/ssl",
                "tmpfs": {"size": str(1024 * 1024), "mode": 0o700},
            }]
            unsafe_tmpfs = json.loads(json.dumps(personal_model))
            unsafe_tmpfs["services"]["edge"]["volumes"][0]["target"] = "/etc"
            try:
                validate_compose_model(unsafe_tmpfs, personal_release, personal_placement)
            except InstallError as error:
                assert str(error) == "compose-tmpfs-outside-closed-runtime-set"
            else:
                raise AssertionError("unbounded Compose tmpfs target was accepted")
            unsafe_tmpfs_size = json.loads(json.dumps(personal_model))
            unsafe_tmpfs_size["services"]["edge"]["volumes"][0]["tmpfs"]["size"] = "16777216x"
            try:
                validate_compose_model(
                    unsafe_tmpfs_size, personal_release, personal_placement,
                )
            except InstallError as error:
                assert str(error) == "compose-tmpfs-outside-closed-runtime-set"
            else:
                raise AssertionError("non-decimal Compose tmpfs size was accepted")
            unsafe_kanboard_tmpfs = json.loads(json.dumps(personal_model))
            unsafe_kanboard_tmpfs["services"]["kanboard"]["volumes"][1]["tmpfs"]["mode"] = 0o777
            try:
                validate_compose_model(
                    unsafe_kanboard_tmpfs, personal_release, personal_placement,
                )
            except InstallError as error:
                assert str(error) == "compose-tmpfs-outside-closed-runtime-set"
            else:
                raise AssertionError("world-readable Kanboard TLS tmpfs was accepted")
            personal_calls = []

            def personal_runner(command, cwd):
                personal_calls.append((tuple(command), cwd))
                if command[-3:] == ("config", "--format", "json"):
                    return _done(command, stdout=json.dumps(personal_model))
                return _done(command)

            personal_receipt = execute_install(
                personal_placement,
                personal_doctor,
                personal_release,
                personal_signature,
                private_config=personal_config,
                instance_id="e" * 32,
                installed_at="2026-10-29T11:30:00Z",
                docker=docker,
                runner=personal_runner,
                probe=lambda item: item["id"] == "product-edge-ready",
                apply=True,
            )
            assert personal_receipt["initialization"] == {
                "required": True,
                "phases": [
                    {"id": "sql-schema", "ok": True},
                    {"id": "sql-activation", "ok": True},
                    {"id": "sql-owners", "ok": True},
                ],
            }
            personal_receipt_json = json.dumps(personal_receipt)
            assert all(
                secret not in personal_receipt_json
                for secret in load_personal_secrets(personal_placement.instance_root).values()
            )
            personal_commands = [call[0] for call in personal_calls]
            schema_index = next(
                index for index, command in enumerate(personal_commands)
                if "oc_app.hosts.cli.storage_sql" in command and "init" in command
            )
            activation_index = next(
                index for index, command in enumerate(personal_commands)
                if "oc_app.hosts.cli.storage_sql" in command and "activate" in command
            )
            owners_index = next(
                index for index, command in enumerate(personal_commands)
                if "deployment.personal_owner_bootstrap" in command
            )
            assert schema_index < activation_index < owners_index
            assert not any(
                "openviking" in " ".join(command).lower()
                for command in personal_commands
            )
            personal_runtime = (
                personal_placement.instance_root / "config/runtime.env"
            ).read_text(encoding="utf-8")
            assert personal_images["edge"] in personal_runtime
            assert "CONTEXTOCTOPUS_PANEL_IMAGE" not in personal_runtime
            # A release published before the Panel moved into OC App stays a
            # full Personal release, so rollback and restore can still render
            # its environment, including the legacy Panel image.
            legacy_panel_reference = "registry.example/contextoctopus/panel@sha256:" + "f" * 64
            legacy_release = replace(personal_release, images=(
                *personal_release.images,
                {"name": "panel", "reference": legacy_panel_reference},
            ))
            assert is_full_personal_release(legacy_release)
            assert personal_snapshot_consistency(personal_release) == "all-eight-services-source-stopped"
            assert personal_snapshot_consistency(legacy_release) == "all-nine-services-source-stopped"
            assert release_owned_environment(legacy_release)["CONTEXTOCTOPUS_PANEL_IMAGE"] == legacy_panel_reference
            assert "CONTEXTOCTOPUS_PANEL_IMAGE" not in release_owned_environment(personal_release)
            legacy_panel_model = json.loads(json.dumps(personal_model))
            legacy_panel_model["services"]["panel"] = {
                "image": legacy_panel_reference,
                "volumes": [{
                    "type": "tmpfs",
                    "target": "/tmp",
                    "tmpfs": {
                        "size": str(16 * 1024 * 1024),
                        "mode": 0o1777,
                    },
                }],
            }
            legacy_panel_evidence = validate_compose_model(
                legacy_panel_model, legacy_release, personal_placement,
            )
            assert legacy_panel_evidence["service_count"] == len(personal_model["services"]) + 1
            try:
                validate_compose_model(
                    legacy_panel_model, personal_release, personal_placement,
                )
            except InstallError as error:
                assert str(error) == "compose-tmpfs-outside-closed-runtime-set"
            else:
                raise AssertionError("current Personal release accepted legacy Panel tmpfs")
            assert "CONTEXTOCTOPUS_RELEASE_VERSION=" in personal_runtime
            assert personal_images["oc-app"] in personal_runtime
            assert "OPENVIKING" not in personal_runtime
            personal_canonical = json.loads(
                (personal_placement.instance_root / "config/instance.json").read_text(encoding="utf-8"),
            )
            assert personal_canonical["environment"] == personal_input
            assert not set(load_personal_secrets(personal_placement.instance_root)) & set(personal_input)

            direct_private = "https://carter-oc.enjoyapier.cloud"
            direct_workbench = "https://carter-studio.enjoyapier.cloud"
            migration_plan = plan_origin_migration(
                personal_placement.instance_root,
                direct_private,
                direct_workbench,
            )
            assert migration_plan["schema"] == ORIGIN_MIGRATION_PLAN_SCHEMA
            assert migration_plan["allowed"] is True
            assert migration_plan["changed"] == [
                "OC_APP_ALLOWED_HOSTS",
                "OC_OMNIGENT_PUBLIC_ORIGIN",
                "OC_PRIVATE_PUBLIC_ORIGIN",
            ]
            try:
                plan_origin_migration(
                    personal_placement.instance_root,
                    "http://carter-oc.enjoyapier.cloud",
                    direct_workbench,
                )
            except OriginMigrationError as error:
                assert str(error) == "private-origin-must-be-a-canonical-https-origin"
            else:
                raise AssertionError("origin migration accepted public HTTP")
            migration_receipt = execute_origin_migration(
                personal_placement.instance_root,
                direct_private,
                direct_workbench,
                operation_id="a" * 32,
                migrated_at="2026-11-09T01:00:00Z",
                docker=docker,
                runner=personal_runner,
                probe=lambda item: item["id"] == "product-edge-ready",
                public_probe=lambda private, workbench: {
                    "private": {"origin": private, "ok": True},
                    "workbench": {"origin": workbench, "ok": True},
                },
                apply=True,
            )
            assert migration_receipt["schema"] == ORIGIN_MIGRATION_RECEIPT_SCHEMA
            assert migration_receipt["ok"] is True
            assert migration_receipt["result"] == "migrated"
            migrated_config = json.loads(
                (personal_placement.instance_root / "config/instance.json").read_text(encoding="utf-8"),
            )["environment"]
            assert migrated_config["OC_APP_ALLOWED_HOSTS"] == "carter-oc.enjoyapier.cloud"
            assert migrated_config["OC_PRIVATE_PUBLIC_ORIGIN"] == direct_private
            assert migrated_config["OC_OMNIGENT_PUBLIC_ORIGIN"] == direct_workbench
            migrated_runtime = (
                personal_placement.instance_root / "config/runtime.env"
            ).read_text(encoding="utf-8")
            assert direct_private in migrated_runtime
            assert direct_workbench in migrated_runtime
            assert not any(
                secret in json.dumps(migration_receipt)
                for secret in load_personal_secrets(personal_placement.instance_root).values()
            )

            failed_up = [True]

            def failed_migration_runner(command, cwd):
                if command[-3:] == ("config", "--format", "json"):
                    return _done(command, stdout=json.dumps(personal_model))
                if "up" in command and failed_up[0]:
                    failed_up[0] = False
                    return _done(command, returncode=2)
                return _done(command)

            try:
                execute_origin_migration(
                    personal_placement.instance_root,
                    "https://next-oc.enjoyapier.cloud",
                    "https://next-studio.enjoyapier.cloud",
                    operation_id="b" * 32,
                    migrated_at="2026-11-09T01:10:00Z",
                    docker=docker,
                    runner=failed_migration_runner,
                    probe=lambda item: True,
                    public_probe=lambda private, workbench: {
                        "private": {"origin": private, "ok": True},
                        "workbench": {"origin": workbench, "ok": True},
                    },
                    apply=True,
                )
            except OriginMigrationError as error:
                assert error.receipt is not None
                assert error.receipt["result"] == "rolled-back"
            else:
                raise AssertionError("failed origin migration was reported as successful")
            rolled_back_config = json.loads(
                (personal_placement.instance_root / "config/instance.json").read_text(encoding="utf-8"),
            )["environment"]
            assert rolled_back_config["OC_PRIVATE_PUBLIC_ORIGIN"] == direct_private
            assert rolled_back_config["OC_OMNIGENT_PUBLIC_ORIGIN"] == direct_workbench
            with mock.patch("builtins.print") as output:
                assert contextoctopus.main([
                    "migrate-origin",
                    "--instance-root", str(personal_placement.instance_root),
                    "--private-public-origin", "https://next-oc.enjoyapier.cloud",
                    "--workbench-public-origin", "https://next-studio.enjoyapier.cloud",
                    "--json",
                ]) == 0
                emitted = json.loads(output.call_args.args[0])
                assert emitted["schema"] == ORIGIN_MIGRATION_PLAN_SCHEMA
                assert emitted["allowed"] is True
                assert emitted["to"] == {
                    "private_origin": "https://next-oc.enjoyapier.cloud",
                    "workbench_origin": "https://next-studio.enjoyapier.cloud",
                }

            retry_placement = build_plan("local", root / "personal-retry-instance")
            retry_doctor = {
                "host_ready": True,
                "target": "local",
                "instance_root": str(retry_placement.instance_root),
            }
            retry_calls = []
            fail_owners = [True]

            def retry_runner(command, cwd):
                retry_calls.append((tuple(command), cwd))
                if command[-3:] == ("config", "--format", "json"):
                    return _done(command, stdout=json.dumps(personal_model))
                if "deployment.personal_owner_bootstrap" in command and fail_owners[0]:
                    fail_owners[0] = False
                    return _done(command, returncode=2)
                return _done(command)

            try:
                execute_install(
                    retry_placement,
                    retry_doctor,
                    personal_release,
                    personal_signature,
                    private_config=personal_config,
                    instance_id="f" * 32,
                    installed_at="2026-10-29T11:45:00Z",
                    docker=docker,
                    runner=retry_runner,
                    probe=lambda item: True,
                    apply=True,
                )
            except InstallError as error:
                assert str(error) == "personal-sql-owners-failed"
            else:
                raise AssertionError("failed Personal owner bootstrap committed an install")
            retry_secrets = load_personal_secrets(retry_placement.instance_root)
            assert any(command[-1:] == ("down",) for command, _ in retry_calls)
            assert not (retry_placement.instance_root / "releases/current").exists()
            retry_doctor_report = run_doctor(
                retry_placement,
                runner=runner,
                port_checker=lambda host, port: True,
                release_available=True,
            )
            assert retry_doctor_report["host_ready"] is True
            retry_ownership = next(
                check for check in retry_doctor_report["checks"]
                if check["id"] == "instance-root-ownership"
            )
            assert retry_ownership["status"] == "warn"
            assert retry_ownership["observed"] == "resumable-owned-install"
            retry_identity = contextoctopus._install_attempt_identity(
                retry_placement.instance_root,
                "local",
                proposed_instance_id="1" * 32,
                proposed_installed_at="2026-10-30T00:00:00Z",
            )
            assert retry_identity == ("f" * 32, "2026-10-29T11:45:00Z")
            retried = execute_install(
                retry_placement,
                retry_doctor,
                personal_release,
                personal_signature,
                private_config=personal_config,
                instance_id="f" * 32,
                installed_at="2026-10-29T11:45:00Z",
                docker=docker,
                runner=retry_runner,
                probe=lambda item: True,
                apply=True,
            )
            assert retried["ok"] is True
            assert load_personal_secrets(retry_placement.instance_root) == retry_secrets
            maintenance_instance = inspect_instance(personal_placement.instance_root)
            maintenance_calls = []
            maintenance_phase = ["running"]

            def maintenance_runner(command, cwd):
                maintenance_calls.append((tuple(command), cwd))
                if command[-2:] == ("config", "--services"):
                    return _done(command, stdout="\n".join(PERSONAL_SERVICES) + "\n")
                if "stop" in command:
                    maintenance_phase[0] = "stopped"
                    return _done(command)
                if "up" in command:
                    maintenance_phase[0] = "running"
                    return _done(command)
                if command[-4:] == ("ps", "--all", "--format", "json"):
                    if maintenance_phase[0] == "stopped":
                        rows = [
                            {"Service": service, "State": "exited", "ExitCode": 0}
                            for service in PERSONAL_SERVICES
                        ]
                    else:
                        rows = [
                            {"Service": service, "State": "running", "Health": (
                                "" if service == "edge" else "healthy"
                            )}
                            for service in PERSONAL_SERVICES
                        ]
                    return _done(
                        command,
                        stdout="\n".join(json.dumps(row) for row in rows),
                    )
                if "/bin/chown" in command:
                    return _done(command)
                raise AssertionError(command)

            paused = personal_writer_maintenance(
                "enter",
                maintenance_instance,
                personal_release,
                "b" * 32,
                instance_root=personal_placement.instance_root,
                docker=docker,
                runner=maintenance_runner,
            )
            assert paused["schema"] == WRITER_MAINTENANCE_SCHEMA
            assert paused["state"] == "paused-and-drained"
            assert paused["owners"] == list(personal_release.recovery_owners)
            resumed = personal_writer_maintenance(
                "exit",
                maintenance_instance,
                personal_release,
                "b" * 32,
                instance_root=personal_placement.instance_root,
                docker=docker,
                runner=maintenance_runner,
            )
            assert resumed["state"] == "resumed"
            assert any(
                command[-(3 + len(PERSONAL_SERVICES)):] == (
                    "stop", "--timeout", "60", *PERSONAL_SERVICES,
                )
                for command, _ in maintenance_calls
            )
            assert any(
                command[-5:] == ("up", "--detach", "--wait", "--wait-timeout", "180")
                for command, _ in maintenance_calls
            )
            assert any(
                command[-12:] == (
                    "run", "--rm", "--no-deps", "--user", "0:0", "--entrypoint",
                    "/bin/chown", "kanboard", "-R", "-h",
                    f"{os.geteuid()}:{os.getegid()}", "/var/www/app/data",
                )
                for command, _ in maintenance_calls
            )

            def unclean_stop_runner(command, cwd):
                if command[-2:] == ("config", "--services"):
                    return _done(command, stdout="\n".join(PERSONAL_SERVICES) + "\n")
                if "stop" in command:
                    return _done(command)
                if command[-4:] == ("ps", "--all", "--format", "json"):
                    return _done(command, stdout=json.dumps([
                        {
                            "Service": service,
                            "State": "exited",
                            "ExitCode": 137 if service == "oc-app" else 0,
                        }
                        for service in PERSONAL_SERVICES
                    ]))
                raise AssertionError(command)

            try:
                personal_writer_maintenance(
                    "enter",
                    maintenance_instance,
                    personal_release,
                    "c" * 32,
                    instance_root=personal_placement.instance_root,
                    docker=docker,
                    runner=unclean_stop_runner,
                )
            except PersonalMaintenanceError as error:
                assert str(error) == "writers-not-paused-and-drained"
            else:
                raise AssertionError("unclean writer exit was reported drained")

            # An installed release from before the Panel moved into OC App
            # still runs the legacy ``panel`` service; it must stay updatable.
            legacy_services = (*PERSONAL_SERVICES, "panel")

            def legacy_panel_stop_runner(command, cwd):
                if command[-2:] == ("config", "--services"):
                    return _done(command, stdout="\n".join(legacy_services) + "\n")
                if "stop" in command or "/bin/chown" in command:
                    return _done(command)
                if command[-4:] == ("ps", "--all", "--format", "json"):
                    return _done(command, stdout=json.dumps([
                        {
                            "Service": service,
                            "State": "exited",
                            "ExitCode": 137 if service == "panel" else 0,
                        }
                        for service in legacy_services
                    ]))
                raise AssertionError(command)

            legacy_panel_pause = personal_writer_maintenance(
                "enter",
                maintenance_instance,
                personal_release,
                "d" * 32,
                instance_root=personal_placement.instance_root,
                docker=docker,
                runner=legacy_panel_stop_runner,
            )
            assert legacy_panel_pause["state"] == "paused-and-drained"
            status = instance_status(
                local.instance_root,
                docker=docker,
                runner=lambda command, cwd: _done(
                    command,
                    stdout=json.dumps([{
                        "Service": "app", "State": "running", "Health": "healthy",
                    }]),
                ),
                probe=lambda item: True,
            )
            assert status["schema"] == STATUS_SCHEMA
            assert status["installed"] is True
            assert status["live"] is True
            assert status["ready"] is True
            assert status["reason"] == "ready"
            assert "API_TOKEN" not in json.dumps(status)
            invalid_docker_status = instance_status(
                local.instance_root,
                docker=root,
                runner=lambda command, cwd: (_ for _ in ()).throw(
                    AssertionError("invalid Docker path reached the runner"),
                ),
            )
            assert invalid_docker_status["reason"] == "docker-unavailable"
            owner_plan = owner_identity_plan(
                local.instance_root, "http://127.0.0.1:8787", status,
                user_id="founder", email="founder@example.test",
                display_name="Founder",
            )
            assert owner_plan["schema"] == OWNER_IDENTITY_PLAN_SCHEMA
            assert owner_plan["login_url"] == (
                "http://127.0.0.1:8787/v1/auth/start?return_to=%2Fcockpit"
            )
            assert owner_plan["authentication_authority"] == "workos"
            assert owner_plan["local_password_created"] is False
            owner_calls = []

            def owner_runner(command, cwd):
                owner_calls.append((tuple(command), cwd))
                return _done(command, stdout="✓ {\"id\":\"founder\"}\n")

            owner_result = execute_owner_identity(
                local.instance_root,
                "http://127.0.0.1:8787",
                status,
                user_id="founder",
                email="founder@example.test",
                display_name="Founder",
                docker=docker,
                runner=owner_runner,
                apply=True,
            )
            assert owner_result["schema"] == OWNER_IDENTITY_RESULT_SCHEMA
            assert owner_result["authentication_authority"] == "workos"
            assert owner_result["local_password_created"] is False
            assert owner_result["owner_email"] == "founder@example.test"
            owner_command = owner_calls[0][0]
            assert owner_command[-16:] == (
                "exec", "--no-TTY", "oc-app", "python", "-m",
                "oc_app.modules.account.adapters.users", "--database",
                "/var/lib/one-creator/storage/state/oc.db", "bootstrap-identity",
                "founder", "--email", "founder@example.test", "--name",
                "Founder", "--ttl-days", "7",
            )
            assert not list((local.instance_root / "state").glob("*owner*"))
            try:
                owner_identity_plan(
                    local.instance_root, "https://public.example", status,
                    user_id="founder", email="founder@example.test",
                )
            except (OwnerBootstrapError, HandoffError) as error:
                assert "loopback" in str(error)
            else:
                raise AssertionError("public first-owner URL was accepted locally")
            try:
                owner_identity_plan(
                    local.instance_root,
                    "http://127.0.0.1:8787",
                    {**status, "ready": False},
                    user_id="founder", email="founder@example.test",
                )
            except OwnerBootstrapError as error:
                assert "must be ready" in str(error)
            else:
                raise AssertionError("unready instance issued a first-owner plan")
            recovery_config = root / "private-recovery-config.json"
            recovery_config.write_text("{}", encoding="utf-8")
            recovery_config.chmod(0o600)
            gated_backup_plan = backup_plan(
                local.instance_root, recovery_config, ROOT,
            )
            assert gated_backup_plan["allowed"] is False
            assert gated_backup_plan["apply_available"] is False
            assert gated_backup_plan["blockers"] == [
                "trusted-writer-maintenance-unavailable",
            ]
            enabled_backup_plan = backup_plan(
                local.instance_root,
                recovery_config,
                ROOT,
                writer_maintenance_available=True,
            )
            assert enabled_backup_plan["allowed"] is True
            assert enabled_backup_plan["instance_id"] == "d" * 32
            maintenance_calls = []

            def maintenance(action, instance, release, operation_id):
                maintenance_calls.append(action)
                return {
                    "schema": WRITER_MAINTENANCE_SCHEMA,
                    "instance_id": instance["instance_id"],
                    "release_id": release.release_id,
                    "operation_id": operation_id,
                    "state": "paused-and-drained" if action == "enter" else "resumed",
                    "owners": list(release.recovery_owners),
                }

            capture_for_backup, verifications_for_backup = _recovery_receipts(release_v1)
            verification_by_owner = {
                receipt["jobs"][0]["job_id"]: receipt
                for receipt in verifications_for_backup
            }

            def recovery_runner(command, cwd):
                assert cwd == ROOT
                if command[3] == "run":
                    return _done(command, stdout=json.dumps(capture_for_backup))
                if command[3] == "verify":
                    owner = command[command.index("--job") + 1]
                    return _done(command, stdout=json.dumps(verification_by_owner[owner]))
                raise AssertionError(command)

            executed_backup = execute_backup(
                local.instance_root,
                recovery_config,
                ROOT,
                operation_id="7" * 32,
                verified_at="2026-10-29T11:40:00Z",
                maintenance=maintenance,
                runner=recovery_runner,
                apply=True,
            )
            assert executed_backup["schema"] == BACKUP_EVIDENCE_SCHEMA
            assert executed_backup["instance_id"] == "d" * 32
            assert executed_backup["operation_id"] == "7" * 32
            loaded_backup = load_backup_evidence(
                local.instance_root / "state/receipts" / ("backup-" + "7" * 32 + ".json"),
                release_v1,
                instance_id="d" * 32,
            )
            assert loaded_backup == executed_backup
            assert maintenance_calls == ["enter", "exit"]
            assert (local.instance_root / "state/receipts" / (
                "backup-" + "7" * 32 + ".json"
            )).is_file()
            replay_maintenance_calls = []

            def replay_maintenance(action, instance, release, operation_id):
                replay_maintenance_calls.append(action)
                return maintenance(action, instance, release, operation_id)

            try:
                execute_backup(
                    local.instance_root,
                    recovery_config,
                    ROOT,
                    operation_id="7" * 32,
                    verified_at="2026-10-29T11:41:00Z",
                    maintenance=replay_maintenance,
                    runner=recovery_runner,
                    apply=True,
                )
            except InstanceError as error:
                assert str(error) == "lifecycle receipt already exists"
            else:
                raise AssertionError("backup operation ID replay was accepted")
            assert replay_maintenance_calls == []

            failed_maintenance_calls = []

            def failed_maintenance(action, instance, release, operation_id):
                failed_maintenance_calls.append(action)
                return maintenance(action, instance, release, operation_id)

            def failed_recovery_runner(command, cwd):
                result = recovery_runner(command, cwd)
                if command[3] == "verify" and command[command.index("--job") + 1] == "kanboard-owned":
                    return _done(command, returncode=1)
                return result

            try:
                execute_backup(
                    local.instance_root,
                    recovery_config,
                    ROOT,
                    operation_id="8" * 32,
                    verified_at="2026-10-29T11:45:00Z",
                    maintenance=failed_maintenance,
                    runner=failed_recovery_runner,
                    apply=True,
                )
            except BackupError as error:
                assert str(error) == "recovery-verification-failed"
            else:
                raise AssertionError("failed owner verification produced backup evidence")
            assert failed_maintenance_calls == ["enter", "exit"]
            failed_backup_receipt = local.instance_root / "state/receipts" / (
                "backup-" + "8" * 32 + ".json"
            )
            failed_backup = json.loads(failed_backup_receipt.read_text(encoding="utf-8"))
            assert failed_backup["schema"] == BACKUP_ATTEMPT_SCHEMA
            assert failed_backup["ok"] is False
            assert failed_backup["writers"] == "resumed"
            assert failed_backup["update_evidence"] is False
            partial_pause_calls = []

            def partial_pause(action, instance, release, operation_id):
                partial_pause_calls.append(action)
                if action == "enter":
                    raise RuntimeError("fixture partial pause")
                return maintenance(action, instance, release, operation_id)

            try:
                execute_backup(
                    local.instance_root,
                    recovery_config,
                    ROOT,
                    operation_id="f" * 32,
                    verified_at="2026-10-29T11:47:00Z",
                    maintenance=partial_pause,
                    runner=recovery_runner,
                    apply=True,
                )
            except BackupError as error:
                assert str(error) == "writers-pause-failed"
            else:
                raise AssertionError("partial writer pause was reported successful")
            assert partial_pause_calls == ["enter", "exit"]
            partial_receipt = json.loads((
                local.instance_root / "state/receipts" / ("backup-" + "f" * 32 + ".json")
            ).read_text(encoding="utf-8"))
            assert partial_receipt["failure"] == "writers-pause-failed"
            assert partial_receipt["writers"] == "resumed"

            handoff = connection_handoff(
                local.instance_root, "http://127.0.0.1:8787/", status,
            )
            assert handoff["schema"] == HANDOFF_SCHEMA
            assert handoff["contains_credential"] is False
            assert handoff["client_command_argv"] == [
                "oc", "connect", "--server", "http://127.0.0.1:8787",
            ]
            assert handoff["deployment_complete"] is True
            assert handoff["distribution_complete"] is False
            assert "token" not in json.dumps(handoff).lower()
            try:
                connection_handoff(local.instance_root, "https://public.example", status)
            except HandoffError as error:
                assert "loopback" in str(error)
            else:
                raise AssertionError("public endpoint was accepted for a local instance")
            not_ready = {**status, "ready": False}
            try:
                connection_handoff(
                    local.instance_root, "http://127.0.0.1:8787", not_ready,
                )
            except HandoffError as error:
                assert "must be ready" in str(error)
            else:
                raise AssertionError("unready instance issued a connection handoff")

            update_calls = []
            update_environment_observations = []

            def update_runner(command, cwd):
                update_calls.append((tuple(command), cwd))
                if command[-1:] == ("down",) or command[-5:] == (
                    "up", "--detach", "--wait", "--wait-timeout", "180",
                ):
                    update_environment_observations.append((
                        cwd,
                        "down" if command[-1:] == ("down",) else "up",
                        (local.instance_root / "config/runtime.env").read_text(
                            encoding="utf-8",
                        ),
                    ))
                if command[-3:] == ("config", "--format", "json"):
                    return _done(command, stdout=json.dumps(compose_model))
                return _done(command)

            update_receipt = execute_update(
                local.instance_root,
                release_v1_patch,
                patch_signature,
                executed_backup,
                operation_id="4" * 32,
                updated_at="2026-10-29T12:00:00Z",
                docker=docker,
                runner=update_runner,
                probe=lambda item: True,
                apply=True,
            )
            assert update_receipt["schema"] == UPDATE_RECEIPT_SCHEMA
            assert update_receipt["ok"] is True
            assert update_receipt["result"] == "updated"
            assert update_receipt["migration"] is None
            assert update_receipt["backup_operation_id"] == "7" * 32
            assert update_receipt["backup_capture_run_id"] == "1" * 32
            assert update_receipt["release_pointer"] == {
                "current": release_v1_patch.release_id,
                "previous": release_v1.release_id,
            }
            assert (local.instance_root / "releases/current").readlink() == Path(
                release_v1_patch.release_id,
            )
            assert any(call[0][-1] == "down" for call in update_calls)
            first_current_down = next(
                environment for cwd, action, environment in update_environment_observations
                if cwd.name == release_v1.release_id and action == "down"
            )
            for reference in release_owned_environment(release_v1).values():
                assert reference in first_current_down
            for reference in release_owned_environment(release_v1_patch).values():
                if reference not in release_owned_environment(release_v1).values():
                    assert reference not in first_current_down
            first_target_up = next(
                environment for cwd, action, environment in update_environment_observations
                if cwd.name == release_v1_patch.release_id and action == "up"
            )
            for reference in release_owned_environment(release_v1_patch).values():
                assert reference in first_target_up
            assert _backup_receipt_fields({
                "schema": "contextoctopus.personal-snapshot-receipt/1",
                "operation_id": "9" * 32,
            }) == {
                "backup_operation_id": "9" * 32,
                "backup_capture_run_id": None,
            }
            write_receipt(
                local.instance_root,
                "install-redaction-fixture.json",
                {
                    "schema": INSTALL_RECEIPT_SCHEMA,
                    "ok": True,
                    "release_id": release_v1_patch.release_id,
                    "API_TOKEN": "must-never-appear",
                },
                apply=True,
            )
            diagnostics = diagnostics_report(
                local.instance_root,
                docker=docker,
                runner=lambda command, cwd: _done(
                    command,
                    stdout=json.dumps([{
                        "Service": "app", "State": "running", "Health": "healthy",
                    }]),
                ),
                probe=lambda item: True,
            )
            assert diagnostics["schema"] == DIAGNOSTICS_SCHEMA
            assert diagnostics["installed"] is True
            assert diagnostics["ready"] is True
            assert diagnostics["contains_logs"] is False
            assert diagnostics["contains_config_values"] is False
            assert diagnostics["receipts"]
            assert "must-never-appear" not in json.dumps(diagnostics)
            assert "API_TOKEN" not in json.dumps(diagnostics)

            patch_capture, patch_verifications = _recovery_receipts(release_v1_patch)
            patch_backup_evidence = build_backup_evidence(
                release_v1_patch,
                patch_capture,
                patch_verifications,
                instance_id="d" * 32,
                operation_id="d" * 32,
                verified_at="2026-10-29T12:10:00Z",
            )
            write_receipt(
                local.instance_root,
                "backup-" + "d" * 32 + ".json",
                patch_backup_evidence,
                apply=True,
            )
            try:
                failed_update_probe_results = iter((False, True))
                execute_update(
                    local.instance_root,
                    release_v1_next,
                    next_signature,
                    patch_backup_evidence,
                    operation_id="5" * 32,
                    updated_at="2026-10-29T12:20:00Z",
                    docker=docker,
                    runner=update_runner,
                    probe=lambda item: next(failed_update_probe_results),
                    apply=True,
                )
            except UpdateError as error:
                assert str(error) == "release-probe-failed"
                assert error.receipt is not None
                assert error.receipt["result"] == "rolled-back"
                assert error.receipt["restore_required"] is False
                assert error.receipt["service_state"] == "previous-release-started"
            else:
                raise AssertionError("failed same-format update did not roll back")
            assert (local.instance_root / "releases/current").readlink() == Path(
                release_v1_patch.release_id,
            )
            rolled_back_environment = (
                local.instance_root / "config/runtime.env"
            ).read_text(encoding="utf-8")
            for reference in release_owned_environment(release_v1_patch).values():
                assert reference in rolled_back_environment
            for reference in release_owned_environment(release_v1_next).values():
                if reference not in release_owned_environment(release_v1_patch).values():
                    assert reference not in rolled_back_environment
            try:
                failed_rollback_probes = iter((False, False))
                execute_update(
                    local.instance_root,
                    release_v1_next,
                    next_signature,
                    patch_backup_evidence,
                    operation_id="e" * 32,
                    updated_at="2026-10-29T12:25:00Z",
                    docker=docker,
                    runner=update_runner,
                    probe=lambda item: next(failed_rollback_probes),
                    apply=True,
                )
            except UpdateError as error:
                assert str(error) == "release-probe-failed"
                assert error.receipt is not None
                assert error.receipt["result"] == "rollback-failed"
                assert error.receipt["service_state"] == "unknown"
            else:
                raise AssertionError("unready rollback was reported successful")

            def migration(current, target):
                return {
                    "schema": MIGRATION_EVIDENCE_SCHEMA,
                    "from_data_format": current.data_format,
                    "to_data_format": target.data_format,
                    "applied": True,
                }

            try:
                execute_update(
                    local.instance_root,
                    release_v2,
                    v2_signature,
                    patch_backup_evidence,
                    operation_id="6" * 32,
                    updated_at="2026-10-29T12:30:00Z",
                    docker=docker,
                    runner=update_runner,
                    probe=lambda item: False,
                    migration=migration,
                    apply=True,
                )
            except UpdateError as error:
                assert str(error) == "release-probe-failed"
                assert error.receipt is not None
                assert error.receipt["result"] == "restore-required"
                assert error.receipt["restore_required"] is True
                assert error.receipt["service_state"] == "stopped"
                assert error.receipt["migration"]["applied"] is True
            else:
                raise AssertionError("migrated data was silently code-rolled-back")
            assert (local.instance_root / "releases/current").readlink() == Path(
                release_v1_patch.release_id,
            )

            rollback_action = plan_rollback(
                local.instance_root, signature_verified=True,
            )
            assert rollback_action["allowed"] is True
            assert rollback_action["from_release_id"] == release_v1_patch.release_id
            assert rollback_action["to_release_id"] == release_v1.release_id
            assert rollback_action["restores_data"] is False
            rollback_calls = []
            rollback_environment_observations = []

            def rollback_runner(command, cwd):
                rollback_calls.append((tuple(command), cwd))
                if command[-1:] == ("down",) or command[-5:] == (
                    "up", "--detach", "--wait", "--wait-timeout", "180",
                ):
                    rollback_environment_observations.append((
                        cwd,
                        "down" if command[-1:] == ("down",) else "up",
                        (local.instance_root / "config/runtime.env").read_text(
                            encoding="utf-8",
                        ),
                    ))
                if command[-3:] == ("config", "--format", "json"):
                    return _done(command, stdout=json.dumps(compose_model))
                return _done(command)

            rollback_receipt = execute_rollback(
                local.instance_root,
                verified_signature,
                operation_id="2" * 32,
                rolled_back_at="2026-10-29T12:40:00Z",
                docker=docker,
                runner=rollback_runner,
                probe=lambda item: True,
                apply=True,
            )
            assert rollback_receipt["schema"] == ROLLBACK_RECEIPT_SCHEMA
            assert rollback_receipt["ok"] is True
            assert rollback_receipt["result"] == "rolled-back"
            assert rollback_receipt["restores_data"] is False
            assert rollback_receipt["release_pointer"] == {
                "current": release_v1.release_id,
                "previous": release_v1_patch.release_id,
            }
            rollback_current_down = next(
                environment for cwd, action, environment in rollback_environment_observations
                if cwd.name == release_v1_patch.release_id and action == "down"
            )
            for reference in release_owned_environment(release_v1_patch).values():
                assert reference in rollback_current_down
            rollback_previous_up = next(
                environment for cwd, action, environment in rollback_environment_observations
                if cwd.name == release_v1.release_id and action == "up"
            )
            for reference in release_owned_environment(release_v1).values():
                assert reference in rollback_previous_up
            assert any(call[0][-1] == "down" for call in rollback_calls)

            failed_manual_probes = iter((False, True))
            try:
                execute_rollback(
                    local.instance_root,
                    patch_signature,
                    operation_id="3" * 32,
                    rolled_back_at="2026-10-29T12:45:00Z",
                    docker=docker,
                    runner=rollback_runner,
                    probe=lambda item: next(failed_manual_probes),
                    apply=True,
                )
            except RollbackError as error:
                assert str(error) == "previous-release-probe-failed"
                assert error.receipt is not None
                assert error.receipt["result"] == "rollback-failed-current-restarted"
                assert error.receipt["service_state"] == "current-release-ready"
                assert error.receipt["release_pointer_changed"] is False
            else:
                raise AssertionError("failed manual rollback was reported successful")
            assert (local.instance_root / "releases/current").readlink() == Path(
                release_v1.release_id,
            )

            public_model = json.loads(json.dumps(compose_model))
            public_model["services"]["edge"]["ports"][0]["host_ip"] = "0.0.0.0"
            try:
                validate_compose_model(public_model, release_v1, local)
            except InstallError as error:
                assert str(error) == "compose-port-exposure-violates-target"
            else:
                raise AssertionError("public Personal port was accepted for local placement")
            no_edge_model = json.loads(json.dumps(compose_model))
            no_edge_model["services"]["edge"].pop("ports")
            try:
                validate_compose_model(no_edge_model, release_v1, local)
            except InstallError as error:
                assert str(error) == "compose-must-expose-only-loopback-product-surfaces"
            else:
                raise AssertionError("Personal release without a product edge was accepted")
            extra_edge_model = json.loads(json.dumps(compose_model))
            extra_edge_model["services"]["edge"]["ports"].append({
                "host_ip": "127.0.0.1", "published": "8932", "target": 8932,
            })
            try:
                validate_compose_model(extra_edge_model, release_v1, local)
            except InstallError as error:
                assert str(error) == "compose-must-expose-only-loopback-product-surfaces"
            else:
                raise AssertionError("second host product port was accepted")
            cloud_evidence = validate_compose_model(compose_model, release_v1, cloud)
            assert cloud_evidence["published_edge_count"] == 1
            assert cloud_evidence["published_workbench_count"] == 1
            cloud_public_edge = json.loads(json.dumps(compose_model))
            cloud_public_edge["services"]["edge"]["ports"].append({
                "host_ip": "0.0.0.0", "published": "443", "target": 8787,
            })
            try:
                validate_compose_model(cloud_public_edge, release_v1, cloud)
            except InstallError as error:
                assert str(error) == "compose-port-exposure-violates-target"
            else:
                raise AssertionError("portable cloud Compose published host TLS directly")
            cloud_extra_edge = json.loads(json.dumps(compose_model))
            cloud_extra_edge["services"]["edge"]["ports"].append({
                "host_ip": "127.0.0.1", "published": "8932", "target": 8932,
            })
            try:
                validate_compose_model(cloud_extra_edge, release_v1, cloud)
            except InstallError as error:
                assert str(error) == "compose-must-expose-only-loopback-product-surfaces"
            else:
                raise AssertionError("cloud release published an internal MCP port")
            cloud_udp_edge = json.loads(json.dumps(compose_model))
            cloud_udp_edge["services"]["edge"]["ports"][0]["protocol"] = "udp"
            try:
                validate_compose_model(cloud_udp_edge, release_v1, cloud)
            except InstallError as error:
                assert str(error) == "compose-product-edge-must-use-tcp"
            else:
                raise AssertionError("cloud product edge accepted UDP")

            cloud_install_plan = build_plan(
                "recommended-cloud", root / "cloud-instance",
            )
            cloud_install_doctor = run_doctor(
                cloud_install_plan,
                runner=runner,
                port_checker=lambda host, port: True,
                release_available=True,
                managed_ingress=cloud_ingress,
            )

            def cloud_install_runner(command, cwd):
                if command[-3:] == ("config", "--format", "json"):
                    return _done(command, stdout=json.dumps(compose_model))
                return _done(command)

            cloud_receipt = execute_install(
                cloud_install_plan,
                cloud_install_doctor,
                release_v1,
                verified_signature,
                private_config=private_config,
                instance_id="9" * 32,
                installed_at=datetime.datetime.now(datetime.UTC).isoformat().replace(
                    "+00:00", "Z",
                ),
                docker=docker,
                runner=cloud_install_runner,
                probe=lambda item: True,
                managed_ingress=cloud_ingress,
                apply=True,
            )
            assert cloud_receipt["target"] == "recommended-cloud"
            assert cloud_receipt["compose"]["published_edge_count"] == 1
            assert cloud_receipt["compose"]["published_workbench_count"] == 1
            assert cloud_receipt["managed_ingress"]["schema"] == INGRESS_PREPARED_SCHEMA
            mismatched_plan = build_plan(
                "recommended-cloud", root / "cloud-ingress-mismatch",
            )
            mismatched_doctor = run_doctor(
                mismatched_plan,
                runner=runner,
                port_checker=lambda host, port: True,
                release_available=True,
                managed_ingress=cloud_ingress,
            )
            mismatched_check = next(
                check for check in mismatched_doctor["checks"]
                if check["id"] == "managed-ingress"
            )
            mismatched_check["observed"]["receipt_sha256"] = "0" * 64
            try:
                execute_install(
                    mismatched_plan,
                    mismatched_doctor,
                    release_v1,
                    verified_signature,
                    private_config=private_config,
                    instance_id="8" * 32,
                    installed_at=datetime.datetime.now(datetime.UTC).isoformat().replace(
                        "+00:00", "Z",
                    ),
                    docker=docker,
                    runner=cloud_install_runner,
                    probe=lambda item: True,
                    managed_ingress=cloud_ingress,
                    apply=True,
                )
            except InstallError as error:
                assert str(error) == "doctor-managed-ingress-mismatch"
            else:
                raise AssertionError("changed managed ingress doctor evidence was accepted")
            assert not mismatched_plan.instance_root.exists()
            wrong_target_plan = build_plan("local", root / "wrong-ingress-target")
            try:
                execute_install(
                    wrong_target_plan,
                    {
                        **healthy,
                        "instance_root": str(wrong_target_plan.instance_root),
                    },
                    release_v1,
                    verified_signature,
                    private_config=private_config,
                    instance_id="7" * 32,
                    installed_at=datetime.datetime.now(datetime.UTC).isoformat().replace(
                        "+00:00", "Z",
                    ),
                    docker=docker,
                    runner=cloud_install_runner,
                    probe=lambda item: True,
                    managed_ingress=cloud_ingress,
                    apply=True,
                )
            except InstallError as error:
                assert str(error) == "managed-ingress-not-allowed-for-target"
            else:
                raise AssertionError("managed cloud ingress was accepted by local install")
            assert not wrong_target_plan.instance_root.exists()

            failing_plan = build_plan("local", root / "failing-instance")
            failing_doctor = {
                **healthy,
                "instance_root": str(failing_plan.instance_root),
            }
            failing_calls = []

            def failing_runner(command, cwd):
                failing_calls.append(tuple(command))
                if command[-3:] == ("config", "--format", "json"):
                    return _done(command, stdout=json.dumps(compose_model))
                return _done(command)

            try:
                execute_install(
                    failing_plan,
                    failing_doctor,
                    release_v1,
                    verified_signature,
                    private_config=private_config,
                    instance_id="e" * 32,
                    installed_at="2026-10-29T11:30:00Z",
                    docker=docker,
                    runner=failing_runner,
                    probe=lambda item: False,
                    apply=True,
                )
            except InstallError as error:
                assert str(error) == "release-probe-failed"
            else:
                raise AssertionError("failed health probe committed an install")
            assert any(command[-1] == "down" for command in failing_calls)
            assert not (failing_plan.instance_root / "releases/current").exists()
            assert not (failing_plan.instance_root / "state/receipts").exists()

            private_config.chmod(0o644)
            try:
                load_config(private_config, release_v1)
            except ConfigError as error:
                assert "owner-only" in str(error)
            else:
                raise AssertionError("world-readable private configuration was accepted")

            gated_plan = build_plan("local", root / "gated-instance")
            gated = run_doctor(gated_plan, runner=runner, port_checker=lambda host, port: True)
            assert gated["host_ready"] is True
            assert gated["install_ready"] is False
            assert gated["failures"] == ["personal-release"]

            occupied = run_doctor(
                existing,
                runner=runner,
                port_checker=lambda host, port: port not in {80, 443, 8787},
                release_available=True,
            )
            assert occupied["host_ready"] is False
            assert "port-8787" in occupied["failures"]
            ingress = next(check for check in occupied["checks"] if check["id"] == "existing-ingress")
            assert ingress["status"] == "warn"
            assert ingress["observed"] == {"occupied_ports": [80, 443]}

            def collision_runner(command):
                if command[1:3] == ("compose", "ls"):
                    return _done(command, stdout='[{"Name":"contextoctopus"}]\n')
                return runner(command)

            collision = run_doctor(
                existing,
                runner=collision_runner,
                port_checker=lambda host, port: True,
                release_available=True,
            )
            assert "compose-project-name" in collision["failures"]
            collision_check = next(
                check for check in collision["checks"] if check["id"] == "compose-project-name"
            )
            assert collision_check["observed"]["contextoctopus_present"] is True

            def unavailable_runner(command):
                raise OSError("fixture daemon unavailable")

            unavailable = run_doctor(
                build_plan("local", root / "unavailable-instance"),
                runner=unavailable_runner,
                port_checker=lambda host, port: True,
                release_available=True,
            )
            assert set(unavailable["failures"]) >= {
                "docker-engine", "docker-compose", "compose-project-name",
            }

        state = {
            "schema": STATE_SCHEMA,
            "instance_id": "d" * 32,
            "current_version": "1.1.0",
            "data_format": 1,
        }
        same_format = plan_update(
            state,
            release_v1,
            release_v1_patch,
            signature_verified=True,
            backup_evidence=backup_evidence,
        )
        assert same_format["allowed"] is True
        assert same_format["rollback_mode"] == "release-switch"
        migrated = plan_update(
            state,
            release_v1,
            release_v2,
            signature_verified=True,
            backup_evidence=backup_evidence,
        )
        assert migrated["allowed"] is True
        assert migrated["rollback_mode"] == "isolated-restore"
        assert "restore-pre-update-backup" in migrated["failure_policy"]
        no_backup = plan_update(
            state,
            release_v1,
            release_v2,
            signature_verified=True,
            backup_evidence=None,
        )
        assert no_backup["allowed"] is False
        assert "verified-backup-required" in no_backup["blockers"]
        downgrade_state = {**state, "data_format": 3}
        downgrade = plan_update(
            downgrade_state,
            release_v1,
            release_v2,
            signature_verified=True,
            backup_evidence=backup_evidence,
        )
        assert "data-format-downgrade" in downgrade["blockers"]

        restore = plan_restore(
            state,
            release_v1,
            backup_evidence=backup_evidence,
            target_absent=True,
        )
        assert restore["allowed"] is True
        assert restore["overwrites_live_root"] is False
        assert restore["starts_business_services"] is False
        unsafe_restore = plan_restore(
            state,
            release_v1,
            backup_evidence=backup_evidence,
            target_absent=False,
        )
        assert unsafe_restore["allowed"] is False
        assert unsafe_restore["blockers"] == ["restore-target-must-be-absent"]

        with mock.patch("deployment.doctor.platform.system", return_value="Darwin"), mock.patch(
            "deployment.doctor.platform.machine", return_value="arm64"
        ), mock.patch("deployment.doctor.os.cpu_count", return_value=2), mock.patch(
            "deployment.doctor._memory_bytes", return_value=8 * 1024 ** 3
        ), mock.patch("deployment.doctor.shutil.disk_usage") as disk, mock.patch(
            "deployment.doctor.shutil.which", return_value=None
        ):
            disk.return_value = mock.Mock(free=21 * 1024 ** 3)
            desktop = run_doctor(local, port_checker=lambda host, port: True)
            assert desktop["host_ready"] is False
            assert set(desktop["warnings"]) >= {"cpu", "memory"}
            assert "docker-cli" in desktop["failures"]

        with mock.patch("deployment.contextoctopus.Path.home", return_value=root):
            with mock.patch("builtins.print") as output:
                assert contextoctopus.main(["plan", "--target", "local", "--json"]) == 0
                emitted = json.loads(output.call_args.args[0])
                assert emitted["schema"] == PLAN_SCHEMA
                assert emitted["instance_root"] == str(root / ".contextoctopus" / "instance")
            with mock.patch(
                "deployment.contextoctopus.first_boot_plan",
                return_value={
                    "schema": FIRST_BOOT_PLAN_SCHEMA,
                    "allowed": True,
                    "state": "waiting_for_owner",
                },
            ), mock.patch(
                "deployment.contextoctopus.shutil.which", return_value=str(docker),
            ), mock.patch(
                "deployment.contextoctopus.instance_status", return_value=pairing_status,
            ), mock.patch(
                "deployment.contextoctopus.complete_first_boot",
                return_value={
                    "schema": FIRST_BOOT_RESULT_SCHEMA,
                    "ok": True,
                    "state": "ready_for_login",
                },
            ) as finish_setup, mock.patch("builtins.print") as output:
                assert contextoctopus.main([
                    "finish-setup",
                    "--instance-root", str(instance_root),
                    "--endpoint", "http://127.0.0.1:8787",
                    "--claim-timeout", "30",
                    "--no-open-browser",
                    "--apply",
                    "--json",
                ]) == 0
                emitted = json.loads(output.call_args.args[0])
                assert emitted["schema"] == FIRST_BOOT_RESULT_SCHEMA
                assert finish_setup.call_args.args[:3] == (
                    instance_root,
                    "http://127.0.0.1:8787",
                    pairing_status,
                )
                assert finish_setup.call_args.kwargs["timeout_seconds"] == 30
                assert finish_setup.call_args.kwargs["open_browser"]("ignored") is False
                assert finish_setup.call_args.kwargs["review_notifier"] is (
                    contextoctopus._notify_first_boot
                )
            with mock.patch("builtins.print") as output:
                assert contextoctopus.main([
                    "inspect-release", "--release-dir", str(release_v1.root),
                ]) == 1
                emitted = json.loads(output.call_args.args[0])
                assert emitted["schema"] == INSPECTION_SCHEMA
                assert emitted["blockers"] == ["signature-not-verified"]
            planned_root = root / ".contextoctopus" / "instance"
            install_doctor = {
                **healthy,
                "target": "local",
                "instance_root": str(planned_root),
            }
            remote_onboarding_root = root / "existing-onboarding"
            remote_install_doctor = {
                **healthy,
                "target": "existing-server",
                "instance_root": str(remote_onboarding_root),
            }
            with mock.patch(
                "deployment.contextoctopus.verify_release_signature",
                return_value=verified_signature,
            ), mock.patch(
                "deployment.contextoctopus.run_doctor", return_value=install_doctor,
            ) as doctor_call, mock.patch("builtins.print") as output:
                assert contextoctopus.main([
                    "doctor",
                    "--target", "local",
                    "--release-dir", str(release_v1.root),
                    "--json",
                ]) == 0
                emitted = json.loads(output.call_args.args[0])
                assert emitted["install_ready"] is True
                assert doctor_call.call_args.kwargs == {
                    "release_available": True,
                    "release_reason": "verified",
                    "managed_ingress": None,
                }
            with mock.patch("builtins.print") as output:
                assert contextoctopus.main([
                    "install",
                    "--target", "recommended-cloud",
                    "--release-dir", str(release_v1.root),
                    "--config", str(private_config),
                    "--json",
                ]) == 1
                emitted = json.loads(output.call_args.args[0])
                assert emitted["reason"] == "managed-ingress-receipt-required"
            private_config.chmod(0o600)
            cloud_cli_ingress = _prepared_ingress()
            cloud_cli_ingress_path = root / "cloud-cli-ingress.json"
            write_prepared_ingress_receipt(
                cloud_cli_ingress_path,
                cloud_cli_ingress,
            )
            cloud_cli_doctor = {
                **healthy,
                "target": "recommended-cloud",
                "instance_root": "/opt/contextoctopus",
            }
            with mock.patch(
                "deployment.contextoctopus.verify_release_signature",
                return_value=verified_signature,
            ), mock.patch(
                "deployment.contextoctopus.run_doctor", return_value=cloud_cli_doctor,
            ) as cloud_doctor_call, mock.patch("builtins.print") as output:
                assert contextoctopus.main([
                    "install",
                    "--target", "recommended-cloud",
                    "--release-dir", str(release_v1.root),
                    "--config", str(private_config),
                    "--managed-ingress-receipt", str(cloud_cli_ingress_path),
                    "--json",
                ]) == 0
                emitted = json.loads(output.call_args.args[0])
                assert emitted["allowed"] is True
                assert cloud_doctor_call.call_args.kwargs["managed_ingress"] == (
                    cloud_cli_ingress
                )
            with mock.patch(
                "deployment.contextoctopus.verify_release_signature",
                return_value=verified_signature,
            ), mock.patch(
                "deployment.contextoctopus.run_doctor", return_value=cloud_cli_doctor,
            ), mock.patch(
                "deployment.contextoctopus.execute_install",
                return_value={"release_id": release_v1.release_id},
            ), mock.patch(
                "deployment.contextoctopus.pair_instance",
                return_value={"state": "waiting_for_owner"},
            ), mock.patch(
                "deployment.contextoctopus.complete_first_boot",
            ) as deferred_finish, mock.patch(
                "deployment.contextoctopus.sys.stdin.isatty", return_value=True,
            ), mock.patch(
                "deployment.contextoctopus.shutil.which", return_value=str(docker),
            ), mock.patch("builtins.print") as output:
                assert contextoctopus.main([
                    "install",
                    "--target", "recommended-cloud",
                    "--release-dir", str(release_v1.root),
                    "--config", str(private_config),
                    "--managed-ingress-receipt", str(cloud_cli_ingress_path),
                    "--official-home", "https://home.example.com",
                    "--defer-finish-setup",
                    "--apply",
                    "--json",
                ]) == 0
                emitted = json.loads(output.call_args.args[0])
                assert emitted["pairing"]["state"] == "waiting_for_owner"
                deferred_finish.assert_not_called()
            private_config.chmod(0o600)
            with mock.patch(
                "deployment.contextoctopus.verify_release_signature",
                return_value=verified_signature,
            ), mock.patch(
                "deployment.contextoctopus.run_doctor", return_value=install_doctor,
            ), mock.patch("builtins.print") as output:
                assert contextoctopus.main([
                    "install",
                    "--target", "local",
                    "--release-dir", str(release_v1.root),
                    "--config", str(private_config),
                    "--json",
                ]) == 0
                emitted = json.loads(output.call_args.args[0])
                assert emitted["schema"] == "contextoctopus.lifecycle-plan/1"
                assert emitted["action"] == "install"
                assert emitted["allowed"] is True
                assert not planned_root.exists()
            with mock.patch(
                "deployment.contextoctopus.verify_release_signature",
                return_value=verified_signature,
            ), mock.patch(
                "deployment.contextoctopus.run_doctor", return_value=install_doctor,
            ), mock.patch(
                "deployment.contextoctopus.shutil.which", return_value=str(docker),
            ), mock.patch(
                "deployment.contextoctopus.execute_install",
                return_value={"release_id": "fixture-release", "ok": True},
            ), mock.patch(
                "deployment.contextoctopus.instance_status",
                return_value={"schema": STATUS_SCHEMA, "ready": True},
            ), mock.patch(
                "deployment.contextoctopus.pair_instance",
                return_value={
                    "schema": "contextoctopus.instance-pairing/1",
                    "state": "waiting_for_owner",
                    "claim_url": "https://contextoctopus.example/console#claim=ABCD-EFGH",
                },
            ) as pair_after_install, mock.patch("builtins.print") as output:
                assert contextoctopus.main([
                    "install",
                    "--target", "local",
                    "--release-dir", str(release_v1.root),
                    "--config", str(private_config),
                    "--official-home", "https://contextoctopus.example",
                    "--apply",
                    "--json",
                ]) == 0
                emitted = json.loads(output.call_args.args[0])
                assert emitted["schema"] == "contextoctopus.first-boot-result/1"
                assert emitted["installed"] is True
                assert emitted["pairing"]["state"] == "waiting_for_owner"
                assert pair_after_install.call_args.kwargs["cockpit_url"] == "/cockpit"
            with mock.patch(
                "deployment.contextoctopus.verify_release_signature",
                return_value=verified_signature,
            ), mock.patch(
                "deployment.contextoctopus.discover_handoff_public_key",
                return_value=discovered_key,
            ) as discover_key, mock.patch(
                "deployment.contextoctopus.run_doctor", return_value=install_doctor,
            ), mock.patch("builtins.print") as output:
                assert contextoctopus.main([
                    "install",
                    "--target", "local",
                    "--release-dir", str(release_v1.root),
                    "--official-home", "https://contextoctopus.example",
                    "--json",
                ]) == 0
                emitted_text = output.call_args.args[0]
                emitted = json.loads(emitted_text)
                assert emitted["action"] == "install"
                assert emitted["allowed"] is True
                assert model_key not in emitted_text
                discover_key.assert_called_once_with("https://contextoctopus.example")
                assert not planned_root.exists()
            with mock.patch(
                "deployment.contextoctopus.verify_release_signature",
                return_value=verified_signature,
            ), mock.patch(
                "deployment.contextoctopus.discover_handoff_public_key",
                return_value=discovered_key,
            ), mock.patch(
                "deployment.contextoctopus.run_doctor", return_value=install_doctor,
            ), mock.patch(
                "deployment.contextoctopus.shutil.which", return_value=str(docker),
            ), mock.patch(
                "deployment.contextoctopus.execute_install",
                return_value={"release_id": "derived-release", "ok": True},
            ), mock.patch(
                "deployment.contextoctopus.instance_status",
                return_value={"schema": STATUS_SCHEMA, "ready": True},
            ), mock.patch(
                "deployment.contextoctopus.pair_instance",
                return_value={
                    "schema": "contextoctopus.instance-pairing/1",
                    "state": "waiting_for_owner",
                    "claim_url": "https://contextoctopus.example/console#claim=JKLM-NPQR",
                },
            ) as derived_pair, mock.patch("builtins.print") as output:
                assert contextoctopus.main([
                    "install",
                    "--target", "local",
                    "--release-dir", str(release_v1.root),
                    "--official-home", "https://contextoctopus.example",
                    "--apply",
                    "--json",
                ]) == 0
                emitted_text = output.call_args.args[0]
                emitted = json.loads(emitted_text)
                assert emitted["schema"] == "contextoctopus.first-boot-result/1"
                assert emitted["release_id"] == "derived-release"
                assert model_key not in emitted_text
                assert derived_pair.call_args.kwargs["cockpit_url"] == (
                    "http://127.0.0.1:8787/cockpit"
                )
            with mock.patch(
                "deployment.contextoctopus.verify_release_signature",
                return_value=verified_signature,
            ), mock.patch(
                "deployment.contextoctopus.run_doctor", return_value=install_doctor,
            ), mock.patch(
                "deployment.contextoctopus.shutil.which", return_value=str(docker),
            ), mock.patch(
                "deployment.contextoctopus.execute_install",
                return_value={"release_id": "installed-release", "ok": True},
            ), mock.patch(
                "deployment.contextoctopus.instance_status",
                return_value={"schema": STATUS_SCHEMA, "ready": True},
            ), mock.patch(
                "deployment.contextoctopus.pair_instance",
                side_effect=PairingError("official Home is temporarily unavailable"),
            ), mock.patch("builtins.print") as output:
                assert contextoctopus.main([
                    "install",
                    "--target", "local",
                    "--release-dir", str(release_v1.root),
                    "--config", str(private_config),
                    "--official-home", "https://contextoctopus.example",
                    "--apply",
                    "--json",
                ]) == 2
                emitted = json.loads(output.call_args.args[0])
                assert emitted["installed"] is True
                assert emitted["pairing"]["state"] == "failed"
                assert emitted["pairing"]["retry"] == {
                    "action": "pair",
                    "instance_root": str(planned_root),
                    "official_home": "https://contextoctopus.example",
                }
            with mock.patch(
                "deployment.contextoctopus.acquire_release_url",
                return_value=(release_v1, verified_signature),
            ) as acquire_for_install, mock.patch(
                "deployment.contextoctopus.run_doctor", return_value=install_doctor,
            ), mock.patch("builtins.print") as output:
                assert contextoctopus.main([
                    "install",
                    "--target", "local",
                    "--release-url", "https://releases.contextoctopus.com/personal.tar",
                    "--config", str(private_config),
                    "--json",
                ]) == 0
                emitted = json.loads(output.call_args.args[0])
                assert emitted["action"] == "install"
                assert emitted["allowed"] is True
                assert acquire_for_install.call_args.args[0] == (
                    "https://releases.contextoctopus.com/personal.tar"
                )
                assert acquire_for_install.call_args.kwargs["apply"] is True
                assert not acquire_for_install.call_args.args[1].exists()
            with mock.patch(
                "deployment.contextoctopus.acquire_release_url",
                return_value=(release_v1, verified_signature),
            ), mock.patch(
                "deployment.contextoctopus.sys.stdin.isatty", return_value=True,
            ), mock.patch(
                "deployment.contextoctopus.discover_handoff_public_key",
                return_value=discovered_key,
            ), mock.patch(
                "deployment.contextoctopus.run_doctor", return_value=install_doctor,
            ), mock.patch("builtins.print") as output:
                assert contextoctopus.main([
                    "install",
                    "--target", "local",
                    "--release-url", "https://releases.contextoctopus.com/personal.tar",
                    "--official-home", "https://contextoctopus.example",
                    "--json",
                ]) == 0
                emitted = json.loads(output.call_args.args[0])
                assert emitted["action"] == "install"
                assert emitted["allowed"] is True
            with mock.patch(
                "deployment.contextoctopus.acquire_release_url",
                return_value=(release_v1, verified_signature),
            ), mock.patch(
                "deployment.contextoctopus.sys.stdin.isatty", return_value=True,
            ), mock.patch(
                "deployment.contextoctopus.discover_handoff_public_key",
                return_value=discovered_key,
            ), mock.patch(
                "deployment.contextoctopus.run_doctor", return_value=install_doctor,
            ), mock.patch("builtins.print") as output:
                assert contextoctopus.main([
                    "install",
                    "--target", "local",
                    "--release-url", "https://releases.contextoctopus.com/personal.tar",
                    "--official-home", "https://contextoctopus.example",
                    "--json",
                ]) == 0
                emitted = json.loads(output.call_args.args[0])
                assert emitted["action"] == "install"
                assert emitted["allowed"] is True
            with mock.patch(
                "deployment.contextoctopus.acquire_release_url",
                return_value=(release_v1, verified_signature),
            ), mock.patch(
                "deployment.contextoctopus.sys.stdin.isatty", return_value=True,
            ), mock.patch(
                "deployment.contextoctopus.discover_handoff_public_key",
                return_value=discovered_key,
            ), mock.patch(
                "deployment.contextoctopus.run_doctor", return_value=install_doctor,
            ), mock.patch("builtins.print") as output:
                assert contextoctopus.main([
                    "install",
                    "--target", "local",
                    "--release-url", "https://releases.contextoctopus.com/personal.tar",
                    "--official-home", "https://contextoctopus.example",
                    "--json",
                ]) == 0
                emitted = json.loads(output.call_args.args[0])
                assert emitted["allowed"] is True
            with mock.patch(
                "deployment.contextoctopus.acquire_release_url",
                return_value=(release_v1, verified_signature),
            ), mock.patch(
                "deployment.contextoctopus.sys.stdin.isatty", return_value=True,
            ), mock.patch(
                "deployment.contextoctopus.prompt_private_public_origin",
                return_value="https://brain.example.com",
            ) as prompt_origin, mock.patch(
                "deployment.contextoctopus.discover_handoff_public_key",
                return_value=discovered_key,
            ), mock.patch(
                "deployment.contextoctopus.run_doctor", return_value=remote_install_doctor,
            ), mock.patch("builtins.print") as output:
                assert contextoctopus.main([
                    "install",
                    "--target", "existing-server",
                    "--release-url", "https://releases.contextoctopus.com/personal.tar",
                    "--official-home", "https://contextoctopus.example",
                    "--instance-root", str(remote_onboarding_root),
                    "--json",
                ]) == 0
                emitted = json.loads(output.call_args.args[0])
                assert emitted["action"] == "install"
                assert emitted["allowed"] is True
                prompt_origin.assert_called_once_with("existing-server")
            with mock.patch(
                "deployment.contextoctopus.verify_release_signature",
                return_value=next_signature,
            ), mock.patch("builtins.print") as output:
                assert contextoctopus.main([
                    "update",
                    "--instance-root", str(local.instance_root),
                    "--release-dir", str(release_v1_next.root),
                    "--backup-evidence", str(
                        local.instance_root / "state/receipts" / ("backup-" + "7" * 32 + ".json")
                    ),
                    "--json",
                ]) == 0
                emitted = json.loads(output.call_args.args[0])
                assert emitted["schema"] == "contextoctopus.lifecycle-plan/1"
                assert emitted["action"] == "update"
                assert emitted["allowed"] is True
            with mock.patch(
                "deployment.contextoctopus.verify_release_signature",
                return_value=patch_signature,
            ), mock.patch("builtins.print") as output:
                assert contextoctopus.main([
                    "rollback",
                    "--instance-root", str(local.instance_root),
                    "--json",
                ]) == 0
                emitted = json.loads(output.call_args.args[0])
                assert emitted["action"] == "rollback"
                assert emitted["allowed"] is True
                assert emitted["restores_data"] is False
            with mock.patch("builtins.print") as output:
                assert contextoctopus.main([
                    "backup",
                    "--instance-root", str(local.instance_root),
                    "--json",
                ]) == 1
                emitted = json.loads(output.call_args.args[0])
                assert emitted["action"] == "backup"
                assert emitted["allowed"] is False
                assert set(emitted["coverage"]) == {
                    "oc-app-data",
                    "kanboard-data",
                    "omnigent-artifacts",
                    "omnigent-postgres",
                    "prefect-server-data",
                    "prefect-postgres",
                    "prefect-worker-data",
                    "private-instance-config",
                    "instance-identity",
                }
            with mock.patch(
                "deployment.contextoctopus.shutil.which", return_value=str(docker),
            ), mock.patch(
                "deployment.contextoctopus.create_personal_snapshot",
                return_value={
                    "schema": "contextoctopus.personal-snapshot-receipt/1",
                    "ok": True,
                    "operation_id": "d" * 32,
                },
            ) as cli_backup, mock.patch("builtins.print") as output:
                assert contextoctopus.main([
                    "backup",
                    "--instance-root", str(personal_placement.instance_root),
                    "--apply",
                    "--json",
                ]) == 0
                emitted = json.loads(output.call_args.args[0])
                assert emitted["schema"] == "contextoctopus.personal-snapshot-receipt/1"
                assert emitted["ok"] is True
                assert cli_backup.call_args.kwargs["apply"] is True
            with mock.patch(
                "deployment.contextoctopus.load_snapshot_receipt",
                return_value={"operation_id": "7" * 32},
            ), mock.patch("builtins.print") as output:
                assert contextoctopus.main([
                    "restore",
                    "--instance-root", str(local.instance_root),
                    "--backup-evidence", str(
                        local.instance_root / "state/receipts" / ("backup-" + "7" * 32 + ".json")
                    ),
                    "--json",
                ]) == 0
                emitted = json.loads(output.call_args.args[0])
                assert emitted["action"] == "restore"
                assert emitted["allowed"] is True
                assert emitted["cutover"] == "atomic-data-root-swap"
            with mock.patch("builtins.print") as output:
                assert contextoctopus.main([
                    "acquire-release",
                    "--release-archive", str(release_archive),
                    "--release-destination", str(root / "cli-planned-release"),
                    "--json",
                ]) == 0
                emitted = json.loads(output.call_args.args[0])
                assert emitted["schema"] == ACQUISITION_PLAN_SCHEMA
                assert emitted["allowed"] is True
                assert emitted["network_access"] is False

    print("ContextOctopus deployment selftest: PASS")
    return 0


if __name__ == "__main__":
    # CLI JSON contract tests are non-interactive; dedicated first-boot tests
    # exercise the browser/claim path. VS Code task terminals may be TTYs.
    with mock.patch("deployment.contextoctopus.sys.stdin.isatty", return_value=False):
        raise SystemExit(main())
