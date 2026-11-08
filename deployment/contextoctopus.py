#!/usr/bin/env python3
"""Manage a ContextOctopus private-instance deployment lifecycle."""

from __future__ import annotations

import argparse
import datetime
import functools
import json
import os
import secrets
import shutil
import sys
import tempfile
import webbrowser
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from deployment.acquire import (
    ACQUISITION_RESULT_SCHEMA,
    AcquisitionError,
    acquire_release_archive,
    acquire_release_url,
    plan_release_acquisition,
)
from deployment.backup import BackupError, backup_plan, execute_backup
from deployment.browser_onboarding import (
    BrowserOnboardingUnavailable,
    collect_model_provider_in_browser,
)
from deployment.config import (
    ConfigError,
    is_full_personal_release,
    load_config,
    write_private_config,
)
from deployment.diagnostics import diagnostics_report
from deployment.doctor import run_doctor
from deployment.executor import InstallError, execute_install
from deployment.first_boot import (
    FirstBootError,
    complete_first_boot,
    first_boot_complete,
    first_boot_plan,
)
from deployment.handoff import HandoffError, connection_handoff, viewer_connection
from deployment.ingress import existing_ingress_plan
from deployment.instance import inspect_instance
from deployment.lifecycle import STATE_SCHEMA, plan_install, plan_update
from deployment.model import TARGETS, build_plan, default_instance_root
from deployment.onboarding import (
    OnboardingError,
    build_personal_user_environment,
    discover_handoff_public_key,
    load_model_provider,
    prompt_model_provider,
    prompt_private_public_origin,
)
from deployment.owner import (
    OwnerBootstrapError,
    execute_owner_identity,
    owner_identity_plan,
)
from deployment.pairing import (
    PairingError,
    claim_status,
    pair_instance,
    refresh_activation,
)
from deployment.personal_maintenance import personal_writer_maintenance
from deployment.providers.digitalocean import launch_plan as digitalocean_launch_plan
from deployment.providers.digitalocean_ingress import (
    DigitalOceanIngressError,
    load_prepared_ingress_receipt,
)
from deployment.recovery import RecoveryEvidenceError, load_backup_evidence
from deployment.release import Release, ReleaseError, load_release, rejected_inspection
from deployment.restore import RestoreError, execute_restore, restore_plan
from deployment.restore_cutover import (
    RestoreCutoverError,
    execute_restore_cutover,
    plan_restore_cutover,
)
from deployment.rollback import RollbackError, execute_rollback, plan_rollback
from deployment.signature import verify_release_signature
from deployment.status import instance_status
from deployment.update import UpdateError, execute_update


def _human_plan(document: dict) -> str:
    release = document["release"]
    return "\n".join((
        f"ContextOctopus Personal — {document['target']}",
        f"Instance root: {document['instance_root']}",
        f"Ingress: {document['ingress']}",
        f"Agent connection: {document['agent_connection']}",
        f"Release gate: {release['status']} ({release['reason']})",
        "Flow: " + " -> ".join(document["steps"]),
    ))


def _human_doctor(document: dict) -> str:
    lines = [
        f"ContextOctopus doctor — {document['target']}",
        f"Host ready: {'yes' if document['host_ready'] else 'no'}",
        f"Install ready: {'yes' if document['install_ready'] else 'no'}",
        "",
    ]
    labels = {"pass": "PASS", "warn": "WARN", "fail": "FAIL"}
    for check in document["checks"]:
        lines.append(f"[{labels[check['status']]}] {check['id']}: {check['summary']}")
        if check.get("remediation"):
            lines.append(f"       {check['remediation']}")
    return "\n".join(lines)


def _human_status(document: dict) -> str:
    if not document["installed"]:
        return f"ContextOctopus status — not installed ({document['reason']})"
    return "\n".join((
        f"ContextOctopus {document.get('version', 'unknown')}",
        "Installed: yes",
        f"Live: {'yes' if document['live'] else 'no'}",
        f"Ready: {'yes' if document['ready'] else 'no'}",
        f"Reason: {document['reason']}",
    ))


def _notify_first_boot(document: dict) -> None:
    claim_url = document.get("claim_url")
    if isinstance(claim_url, str) and claim_url:
        print(f"Review this Instance in your browser:\n{claim_url}", file=sys.stderr, flush=True)


def _viewer_connection(instance_root: Path) -> dict:
    status = instance_status(instance_root)
    if not status.get("ready"):
        raise HandoffError("instance must be ready before reporting a connection")
    instance = inspect_instance(instance_root)
    release = load_release(instance_root / "releases" / instance["current_release_id"])
    environment = load_config(instance_root / "config" / "instance.json", release)
    endpoint = environment.get("OC_PRIVATE_PUBLIC_ORIGIN")
    if not endpoint:
        if instance["target"] != "local":
            raise HandoffError("the remote instance has no configured HTTPS origin")
        endpoint = "http://127.0.0.1:8787"
    return viewer_connection(
        instance_root, endpoint, status,
        owner_setup_complete=first_boot_complete(instance_root),
    )


def _human_connection(document: dict) -> str:
    lines = [
        "Your OC center",
        f"OC address: {document['endpoint']}",
        f"Workspace: {document['workspace_url']}",
        f"Sign in: {document['login_url']}",
        "",
        "Windows / Mac: open OC -> Connect to an existing OC -> paste OC address -> sign in.",
        "No Docker, WSL, Agent or API token is required on that computer.",
        "The private OC decides membership and permissions; Agent enrollment is separate.",
    ]
    if document["owner_setup"] != "complete":
        lines.append("Owner setup is still required. Resume finish-setup --apply --no-open-browser first.")
    return "\n".join(lines)


def _install_attempt_identity(
    instance_root: Path,
    target: str,
    *,
    proposed_instance_id: str,
    proposed_installed_at: str,
) -> tuple[str, str]:
    """Reuse only an owned, uncommitted install identity across CLI retries."""
    try:
        existing = inspect_instance(instance_root)
    except RuntimeError:
        return proposed_instance_id, proposed_installed_at
    if existing["target"] == target and existing["current_release_id"] is None:
        return existing["instance_id"], existing["created_at"]
    return proposed_instance_id, proposed_installed_at


@contextmanager
def _install_configuration(
    *,
    provided: Path | None,
    model_file: Path | None,
    target: str,
    official_home: str | None,
    private_public_origin: str | None,
    browser_setup: bool,
) -> Iterator[Path]:
    """Materialize derived onboarding input only in an owner-private temp dir."""
    if provided is not None:
        yield provided
        return
    if official_home is None:
        raise OnboardingError("official Home is required for local onboarding")
    if model_file is not None:
        model = load_model_provider(model_file)
    elif browser_setup:
        try:
            model = collect_model_provider_in_browser()
        except BrowserOnboardingUnavailable:
            model = prompt_model_provider()
    else:
        model = prompt_model_provider()
    if private_public_origin is None and target != "local" and sys.stdin.isatty():
        private_public_origin = prompt_private_public_origin(target)
    handoff_key = discover_handoff_public_key(official_home)
    environment = build_personal_user_environment(
        target=target,
        official_home=official_home,
        private_public_origin=private_public_origin,
        model_provider=model,
        handoff_public_key_base64=handoff_key,
    )
    with tempfile.TemporaryDirectory(prefix="contextoctopus-onboarding-") as raw:
        directory = Path(raw)
        os.chmod(directory, 0o700)
        path = directory / "instance-config.json"
        write_private_config(path, environment, apply=True)
        yield path


@contextmanager
def _install_release(
    *,
    provided: Path | None,
    release_url: str | None,
) -> Iterator[tuple[Release, dict]]:
    """Use a supplied release or acquire one into a bounded ephemeral root."""
    if provided is not None:
        release = load_release(provided)
        yield release, verify_release_signature(release)
        return
    if release_url is None:
        raise AcquisitionError("signed Personal release is required")
    with tempfile.TemporaryDirectory(prefix="contextoctopus-release-") as raw:
        directory = Path(raw)
        os.chmod(directory, 0o700)
        release, signature = acquire_release_url(
            release_url,
            directory / "release",
            apply=True,
        )
        yield release, signature


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "command", choices=(
            "plan", "doctor", "install", "update", "rollback", "backup", "restore", "restore-cutover", "status", "diagnostics", "handoff", "connection",
            "owner-identity", "acquire-release", "ingress-plan", "inspect-release", "cloud-plan",
            "pair", "claim-status", "activation-refresh", "finish-setup",
        ),
    )
    parser.add_argument("--target", choices=TARGETS, default="local")
    parser.add_argument("--instance-root", type=Path)
    parser.add_argument("--release-dir", type=Path)
    parser.add_argument("--release-url")
    parser.add_argument("--release-archive", type=Path)
    parser.add_argument("--release-destination", type=Path)
    parser.add_argument("--config", type=Path)
    parser.add_argument(
        "--model-config",
        type=Path,
        help="owner-only local model provider file; its key is never sent to Home",
    )
    parser.add_argument("--private-public-origin")
    parser.add_argument("--backup-evidence", type=Path)
    parser.add_argument("--recovery-config", type=Path)
    parser.add_argument(
        "--managed-ingress-receipt",
        type=Path,
        help="owner-only prepared ingress evidence for recommended-cloud install",
    )
    parser.add_argument("--restore-operation")
    parser.add_argument("--confirm-operation")
    parser.add_argument("--provider", choices=("digitalocean",), default="digitalocean")
    parser.add_argument("--endpoint")
    parser.add_argument("--owner-id")
    parser.add_argument("--owner-email")
    parser.add_argument("--owner-name", default="")
    parser.add_argument("--official-home")
    parser.add_argument("--instance-name", default="My private brain")
    parser.add_argument(
        "--cockpit-url",
        default="/cockpit",
        help="claimed Cockpit URL (HTTPS remotely, loopback HTTP locally)",
    )
    parser.add_argument("--hostname")
    parser.add_argument(
        "--claim-timeout",
        type=int,
        default=900,
        help="seconds to wait for the signed Instance claim (1-3600)",
    )
    parser.add_argument(
        "--no-open-browser",
        action="store_true",
        help="print claim and login URLs without trying to open a local browser",
    )
    parser.add_argument(
        "--terminal-setup",
        action="store_true",
        help="collect local model settings in the terminal instead of a loopback page",
    )
    parser.add_argument(
        "--defer-finish-setup",
        action="store_true",
        help=argparse.SUPPRESS,
    )
    parser.add_argument("--json", action="store_true", help="emit the stable JSON contract")
    parser.add_argument("--apply", action="store_true", help="apply a previously reviewed mutation")
    args = parser.parse_args(argv)

    if args.managed_ingress_receipt is not None and (
        args.target != "recommended-cloud" or args.command not in {"doctor", "install"}
    ):
        parser.error(
            "--managed-ingress-receipt is only valid for recommended-cloud doctor/install",
        )
    if args.defer_finish_setup and (
        args.command != "install"
        or args.target != "recommended-cloud"
        or not args.official_home
    ):
        parser.error(
            "--defer-finish-setup requires recommended-cloud install with --official-home",
        )
    managed_ingress = None
    managed_ingress_error = None
    if args.managed_ingress_receipt is not None:
        try:
            managed_ingress = load_prepared_ingress_receipt(args.managed_ingress_receipt)
        except DigitalOceanIngressError as error:
            managed_ingress_error = str(error)

    if args.command == "cloud-plan":
        document = digitalocean_launch_plan()
        print(json.dumps(document, ensure_ascii=False, indent=2, sort_keys=True))
        return 0

    if args.command == "acquire-release":
        if args.release_destination is None:
            parser.error("acquire-release requires --release-destination")
        if (args.release_url is None) == (args.release_archive is None):
            parser.error("acquire-release requires exactly one of --release-url or --release-archive")
        document = plan_release_acquisition(
            args.release_destination,
            url=args.release_url,
            archive=args.release_archive,
        )
        if not args.apply:
            print(json.dumps(document, ensure_ascii=False, indent=2, sort_keys=True))
            return 0 if document["allowed"] else 1
        if not document["allowed"]:
            print(json.dumps(document, ensure_ascii=False, indent=2, sort_keys=True))
            return 1
        try:
            if args.release_url is not None:
                release, signature = acquire_release_url(
                    args.release_url,
                    args.release_destination,
                    apply=True,
                )
            else:
                assert args.release_archive is not None
                release, signature = acquire_release_archive(
                    args.release_archive,
                    args.release_destination,
                    apply=True,
                )
            document = {
                "schema": ACQUISITION_RESULT_SCHEMA,
                "ok": True,
                "release_id": release.release_id,
                "version": release.version,
                "manifest_sha256": release.manifest_sha256,
                "signature_verified": signature.get("verified") is True,
                "destination": str(release.root),
            }
        except (AcquisitionError, OSError, RuntimeError, ValueError) as error:
            document = {
                "schema": ACQUISITION_RESULT_SCHEMA,
                "ok": False,
                "reason": str(error),
            }
            print(json.dumps(document, ensure_ascii=False, indent=2, sort_keys=True))
            return 1
        print(json.dumps(document, ensure_ascii=False, indent=2, sort_keys=True))
        return 0

    if args.command == "ingress-plan":
        if args.target != "existing-server":
            parser.error("ingress-plan is only for --target existing-server")
        if not args.hostname:
            parser.error("ingress-plan requires --hostname")
        try:
            document = existing_ingress_plan(args.hostname)
        except ValueError as error:
            parser.error(str(error))
        print(json.dumps(document, ensure_ascii=False, indent=2, sort_keys=True))
        return 0

    if args.command == "inspect-release":
        if args.release_dir is None:
            parser.error("inspect-release requires --release-dir")
        try:
            release = load_release(args.release_dir)
            signature = verify_release_signature(release)
            document = release.inspection(
                signature_verified=signature["verified"], signature=signature,
            )
        except ReleaseError as error:
            document = rejected_inspection(error)
        print(json.dumps(document, ensure_ascii=False, indent=2, sort_keys=True))
        return 0 if document["installable"] else 1

    instance_root = args.instance_root or default_instance_root(args.target, Path.home())
    if args.command == "connection":
        try:
            document = _viewer_connection(instance_root)
        except (HandoffError, FirstBootError, ConfigError, ReleaseError, RuntimeError, ValueError) as error:
            print(json.dumps({
                "schema": "contextoctopus.viewer-connection/1", "ok": False, "reason": str(error),
            }, indent=2, sort_keys=True))
            return 1
        print(json.dumps(document, indent=2, sort_keys=True) if args.json else _human_connection(document))
        return 0
    if args.command == "status":
        document = instance_status(instance_root)
        print(json.dumps(document, ensure_ascii=False, indent=2, sort_keys=True) if args.json else _human_status(document))
        return 0 if document["ready"] else 1
    if args.command == "finish-setup":
        connection = None
        try:
            document = first_boot_plan(instance_root)
            if args.apply:
                docker_name = shutil.which("docker")
                if docker_name is None:
                    raise FirstBootError("docker-unavailable")
                endpoint = args.endpoint
                if not endpoint:
                    instance = inspect_instance(instance_root)
                    release_id = instance.get("current_release_id")
                    if not isinstance(release_id, str):
                        raise FirstBootError("current-release-unavailable")
                    release = load_release(instance_root / "releases" / release_id)
                    environment = load_config(instance_root / "config" / "instance.json", release)
                    endpoint = environment.get("OC_PRIVATE_PUBLIC_ORIGIN")
                    if not endpoint:
                        raise FirstBootError("private Cockpit origin is unavailable")
                opener = (lambda url: False) if args.no_open_browser else webbrowser.open
                document = complete_first_boot(
                    instance_root,
                    endpoint,
                    instance_status(instance_root),
                    docker=Path(docker_name),
                    timeout_seconds=args.claim_timeout,
                    open_browser=opener,
                    review_notifier=_notify_first_boot,
                    apply=True,
                )
                if args.target != "local" and not args.json:
                    connection = _viewer_connection(instance_root)
        except (
            ConfigError,
            FirstBootError,
            OwnerBootstrapError,
            PairingError,
            ReleaseError,
            RuntimeError,
            ValueError,
        ) as error:
            document = {
                "schema": "contextoctopus.first-boot-result/2",
                "ok": False,
                "state": "failed",
                "reason": str(error),
            }
            print(json.dumps(document, ensure_ascii=False, indent=2, sort_keys=True))
            return 1
        print(json.dumps(document, ensure_ascii=False, indent=2, sort_keys=True))
        if connection is not None:
            print(_human_connection(connection), file=sys.stderr, flush=True)
        return 0
    if args.command == "pair":
        if not args.official_home:
            parser.error("pair requires --official-home")
        if not args.apply:
            print(json.dumps({
                "schema": "contextoctopus.instance-pairing/1",
                "state": "not_started",
                "allowed": False,
                "reason": "pairing-requires-apply",
            }, indent=2, sort_keys=True))
            return 1
        try:
            document = pair_instance(
                instance_root,
                args.official_home,
                instance_status(instance_root),
                instance_name=args.instance_name,
                cockpit_url=args.cockpit_url,
            )
        except (PairingError, RuntimeError, ValueError) as error:
            document = {
                "schema": "contextoctopus.instance-pairing/1",
                "state": "failed",
                "reason": str(error),
            }
            print(json.dumps(document, ensure_ascii=False, indent=2, sort_keys=True))
            return 1
        print(json.dumps(document, ensure_ascii=False, indent=2, sort_keys=True))
        return 0
    if args.command == "claim-status":
        if not args.apply:
            print(json.dumps({
                "schema": "contextoctopus.instance-pairing/1",
                "state": "not_checked",
                "allowed": False,
                "reason": "claim-status-requires-apply",
            }, indent=2, sort_keys=True))
            return 1
        try:
            document = claim_status(instance_root)
            if document["state"] == "claimed" and args.endpoint:
                docker_name = shutil.which("docker")
                if docker_name is None:
                    raise OwnerBootstrapError("docker-unavailable")
                owner = document["owner"]
                owner_result = execute_owner_identity(
                    instance_root,
                    args.endpoint,
                    instance_status(instance_root),
                    user_id=owner["id"],
                    email=owner["email"],
                    display_name=owner["display_name"],
                    docker=Path(docker_name),
                    apply=True,
                )
                document = {
                    "schema": "contextoctopus.paired-owner-result/1",
                    "state": "ready_for_login",
                    "instance_id": document["instance_id"],
                    "plan_id": document["plan_id"],
                    "owner": owner_result,
                }
        except (OwnerBootstrapError, PairingError, RuntimeError, ValueError) as error:
            document = {
                "schema": "contextoctopus.instance-pairing/1",
                "state": "failed",
                "reason": str(error),
            }
            print(json.dumps(document, ensure_ascii=False, indent=2, sort_keys=True))
            return 1
        print(json.dumps(document, ensure_ascii=False, indent=2, sort_keys=True))
        return 0 if document["state"] in {"claimed", "ready_for_login"} else 2
    if args.command == "activation-refresh":
        if not args.apply:
            print(json.dumps({
                "schema": "contextoctopus.activation-cache/1",
                "state": "not_refreshed",
                "allowed": False,
                "reason": "activation-refresh-requires-apply",
            }, indent=2, sort_keys=True))
            return 1
        try:
            document = refresh_activation(instance_root)
        except (PairingError, RuntimeError, ValueError) as error:
            document = {
                "schema": "contextoctopus.activation-cache/1",
                "state": "failed",
                "reason": str(error),
            }
            print(json.dumps(document, ensure_ascii=False, indent=2, sort_keys=True))
            return 1
        print(json.dumps(document, ensure_ascii=False, indent=2, sort_keys=True))
        return 0
    if args.command == "backup":
        if args.recovery_config is None:
            parser.error("backup requires --recovery-config")
        try:
            instance = inspect_instance(instance_root)
            current_id = instance.get("current_release_id")
            if not isinstance(current_id, str):
                raise BackupError("current-release-unavailable")
            current_release = load_release(instance_root / "releases" / current_id)
            docker_name = shutil.which("docker")
            writer_maintenance_available = (
                docker_name is not None and is_full_personal_release(current_release)
            )
            document = backup_plan(
                instance_root,
                args.recovery_config,
                ROOT,
                writer_maintenance_available=writer_maintenance_available,
            )
            if args.apply and document["allowed"]:
                if docker_name is None:
                    raise BackupError("docker-unavailable")
                verified_at = datetime.datetime.now(datetime.UTC).isoformat().replace(
                    "+00:00", "Z",
                )
                document = execute_backup(
                    instance_root,
                    args.recovery_config,
                    ROOT,
                    operation_id=secrets.token_hex(16),
                    verified_at=verified_at,
                    maintenance=functools.partial(
                        personal_writer_maintenance,
                        instance_root=instance_root,
                        docker=Path(docker_name),
                    ),
                    apply=True,
                )
        except (BackupError, ReleaseError, RuntimeError, ValueError) as error:
            document = {
                "schema": "contextoctopus.recovery-plan/1",
                "action": "backup",
                "allowed": False,
                "blockers": [str(error)],
            }
        print(json.dumps(document, ensure_ascii=False, indent=2, sort_keys=True))
        return 0 if document.get("allowed", document.get("ok")) is True else 1
    if args.command == "rollback":
        try:
            instance = inspect_instance(instance_root)
            previous_id = instance.get("previous_release_id")
            if not isinstance(previous_id, str):
                raise RollbackError("previous-release-unavailable")
            previous = load_release(instance_root / "releases" / previous_id)
            signature = verify_release_signature(previous)
            document = plan_rollback(
                instance_root,
                signature_verified=signature.get("verified") is True,
            )
            if args.apply:
                if not document["allowed"]:
                    raise RollbackError("rollback-plan-blocked")
                docker_name = shutil.which("docker")
                if docker_name is None:
                    raise RollbackError("docker-unavailable")
                rolled_back_at = datetime.datetime.now(datetime.UTC).isoformat().replace("+00:00", "Z")
                document = execute_rollback(
                    instance_root,
                    signature,
                    operation_id=secrets.token_hex(16),
                    rolled_back_at=rolled_back_at,
                    docker=Path(docker_name),
                    apply=True,
                )
        except (ReleaseError, RollbackError, RuntimeError, ValueError) as error:
            document = {
                "schema": "contextoctopus.rollback-result/1",
                "ok": False,
                "reason": str(error),
            }
            print(json.dumps(document, ensure_ascii=False, indent=2, sort_keys=True))
            return 1
        print(json.dumps(document, ensure_ascii=False, indent=2, sort_keys=True))
        return 0 if document.get("allowed", document.get("ok")) is True else 1
    if args.command == "restore":
        if args.recovery_config is None or args.backup_evidence is None:
            parser.error("restore requires --recovery-config and --backup-evidence")
        try:
            instance = inspect_instance(instance_root)
            current_id = instance.get("current_release_id")
            if not isinstance(current_id, str):
                raise RestoreError("current-release-unavailable")
            current = load_release(instance_root / "releases" / current_id)
            evidence = load_backup_evidence(
                args.backup_evidence,
                current,
                instance_id=instance["instance_id"],
            )
            document = restore_plan(
                instance_root, args.recovery_config, ROOT, evidence,
            )
            if args.apply:
                if not document["allowed"]:
                    raise RestoreError("restore-plan-blocked")
                docker_name = shutil.which("docker") if is_full_personal_release(current) else None
                if is_full_personal_release(current) and docker_name is None:
                    raise RestoreError("docker-unavailable")
                restored_at = datetime.datetime.now(datetime.UTC).isoformat().replace("+00:00", "Z")
                document = execute_restore(
                    instance_root,
                    args.recovery_config,
                    ROOT,
                    evidence,
                    operation_id=secrets.token_hex(16),
                    restored_at=restored_at,
                    docker=Path(docker_name) if docker_name is not None else None,
                    apply=True,
                )
        except (RecoveryEvidenceError, ReleaseError, RestoreError, RuntimeError, ValueError) as error:
            document = {
                "schema": "contextoctopus.restore-result/1",
                "ok": False,
                "reason": str(error),
            }
            print(json.dumps(document, ensure_ascii=False, indent=2, sort_keys=True))
            return 1
        print(json.dumps(document, ensure_ascii=False, indent=2, sort_keys=True))
        return 0 if document.get("allowed", document.get("ok")) is True else 1
    if args.command == "restore-cutover":
        if args.restore_operation is None:
            parser.error("restore-cutover requires --restore-operation")
        try:
            document = plan_restore_cutover(instance_root, args.restore_operation)
            if args.apply:
                if args.confirm_operation is None:
                    raise RestoreCutoverError("restore-cutover-confirmation-required")
                if not document["allowed"]:
                    raise RestoreCutoverError("restore-cutover-plan-blocked")
                docker_name = shutil.which("docker")
                if docker_name is None:
                    raise RestoreCutoverError("docker-unavailable")
                switched_at = datetime.datetime.now(datetime.UTC).isoformat().replace("+00:00", "Z")
                document = execute_restore_cutover(
                    instance_root,
                    operation_id=args.restore_operation,
                    confirmed_operation_id=args.confirm_operation,
                    switched_at=switched_at,
                    docker=Path(docker_name),
                    apply=True,
                )
        except (RestoreCutoverError, RuntimeError, ValueError) as error:
            document = {
                "schema": "contextoctopus.restore-cutover-result/1",
                "ok": False,
                "reason": str(error),
            }
            print(json.dumps(document, ensure_ascii=False, indent=2, sort_keys=True))
            return 1
        print(json.dumps(document, ensure_ascii=False, indent=2, sort_keys=True))
        return 0 if document.get("allowed", document.get("ok")) is True else 1
    if args.command == "update":
        if args.release_dir is None or args.backup_evidence is None:
            parser.error("update requires --release-dir and --backup-evidence")
        try:
            instance = inspect_instance(instance_root)
            current_id = instance.get("current_release_id")
            if not isinstance(current_id, str):
                raise UpdateError("current-release-unavailable")
            current = load_release(instance_root / "releases" / current_id)
            release = load_release(args.release_dir)
            signature = verify_release_signature(release)
            backup = load_backup_evidence(
                args.backup_evidence,
                current,
                instance_id=instance["instance_id"],
            )
            state = {
                "schema": STATE_SCHEMA,
                "instance_id": instance["instance_id"],
                "current_version": current.version,
                "data_format": current.data_format,
            }
            action = plan_update(
                state,
                current,
                release,
                signature_verified=signature.get("verified") is True,
                backup_evidence=backup,
            )
        except (RecoveryEvidenceError, ReleaseError, RuntimeError, ValueError) as error:
            print(json.dumps({
                "schema": "contextoctopus.update-result/1",
                "ok": False,
                "reason": str(error),
            }, indent=2, sort_keys=True))
            return 1
        if not args.apply:
            print(json.dumps(action, ensure_ascii=False, indent=2, sort_keys=True))
            return 0 if action["allowed"] else 1
        docker_name = shutil.which("docker")
        if docker_name is None:
            print(json.dumps({
                "schema": "contextoctopus.update-result/1",
                "ok": False,
                "reason": "docker-unavailable",
            }, indent=2, sort_keys=True))
            return 1
        updated_at = datetime.datetime.now(datetime.UTC).isoformat().replace("+00:00", "Z")
        try:
            receipt = execute_update(
                instance_root,
                release,
                signature,
                backup,
                operation_id=secrets.token_hex(16),
                updated_at=updated_at,
                docker=Path(docker_name),
                apply=True,
            )
        except (RuntimeError, ValueError) as error:
            print(json.dumps({
                "schema": "contextoctopus.update-result/1",
                "ok": False,
                "reason": str(error),
            }, indent=2, sort_keys=True))
            return 1
        print(json.dumps(receipt, ensure_ascii=False, indent=2, sort_keys=True))
        return 0
    if args.command == "diagnostics":
        document = diagnostics_report(instance_root)
        print(json.dumps(document, ensure_ascii=False, indent=2, sort_keys=True))
        return 0 if document["ready"] else 1
    if args.command == "handoff":
        if not args.endpoint:
            parser.error("handoff requires --endpoint")
        status = instance_status(instance_root)
        try:
            document = connection_handoff(instance_root, args.endpoint, status)
        except HandoffError as error:
            document = {
                "schema": "contextoctopus.agent-connection-handoff/1",
                "allowed": False,
                "reason": str(error),
            }
            print(json.dumps(document, ensure_ascii=False, indent=2, sort_keys=True))
            return 1
        print(json.dumps(document, ensure_ascii=False, indent=2, sort_keys=True))
        return 0
    if args.command == "owner-identity":
        if not args.endpoint or not args.owner_id or not args.owner_email:
            parser.error("owner-identity requires --endpoint, --owner-id and --owner-email")
        status = instance_status(instance_root)
        try:
            document = owner_identity_plan(
                instance_root, args.endpoint, status,
                user_id=args.owner_id, email=args.owner_email,
                display_name=args.owner_name,
            )
            if args.apply:
                docker_name = shutil.which("docker")
                if docker_name is None:
                    raise OwnerBootstrapError("docker-unavailable")
                document = execute_owner_identity(
                    instance_root,
                    args.endpoint,
                    status,
                    user_id=args.owner_id,
                    email=args.owner_email,
                    display_name=args.owner_name,
                    docker=Path(docker_name),
                    apply=True,
                )
        except (OwnerBootstrapError, RuntimeError, ValueError) as error:
            document = {
                "schema": "contextoctopus.owner-identity-result/1",
                "ok": False,
                "reason": str(error),
            }
            print(json.dumps(document, ensure_ascii=False, indent=2, sort_keys=True))
            return 1
        print(json.dumps(document, ensure_ascii=False, indent=2, sort_keys=True))
        return 0
    try:
        plan = build_plan(args.target, instance_root)
    except ValueError as error:
        parser.error(str(error))

    if args.command == "plan":
        document = plan.to_dict()
        print(json.dumps(document, ensure_ascii=False, indent=2, sort_keys=True) if args.json else _human_plan(document))
        return 0

    if args.command == "install":
        if (args.release_dir is None) == (args.release_url is None):
            parser.error("install requires exactly one of --release-dir or --release-url")
        if args.config is not None and args.model_config is not None:
            parser.error("install accepts only one of --config or --model-config")
        if args.config is None and not args.official_home:
            parser.error("derived install configuration requires --official-home")
        if args.config is None and args.model_config is None and not sys.stdin.isatty():
            parser.error("non-interactive install requires --model-config")
        if args.target == "recommended-cloud" and managed_ingress is None:
            print(json.dumps({
                "schema": "contextoctopus.install-result/1",
                "ok": False,
                "reason": managed_ingress_error or "managed-ingress-receipt-required",
            }, indent=2, sort_keys=True))
            return 1
        try:
            selected_release = _install_release(
                provided=args.release_dir,
                release_url=args.release_url,
            )
            configuration = _install_configuration(
                provided=args.config,
                model_file=args.model_config,
                target=args.target,
                official_home=args.official_home,
                private_public_origin=args.private_public_origin,
                browser_setup=(
                    args.target == "local"
                    and sys.stdin.isatty()
                    and not args.terminal_setup
                ),
            )
        except (AcquisitionError, ConfigError, OnboardingError, ReleaseError) as error:
            print(json.dumps({
                "schema": "contextoctopus.install-result/1",
                "ok": False,
                "reason": str(error),
            }, indent=2, sort_keys=True))
            return 1
        try:
            with selected_release as (release, signature), configuration as private_config:
                user_environment = load_config(private_config, release)
                doctor = run_doctor(
                    plan,
                    release_available=signature.get("verified") is True,
                    release_reason=str(signature.get("reason") or "signature-not-verified"),
                    managed_ingress=managed_ingress,
                )
                action = plan_install(
                    plan,
                    doctor,
                    release,
                    signature_verified=signature.get("verified") is True,
                )
                if not args.apply:
                    print(json.dumps(action, ensure_ascii=False, indent=2, sort_keys=True))
                    return 0 if action["allowed"] else 1
                docker_name = shutil.which("docker")
                if docker_name is None:
                    print(json.dumps({
                        "schema": "contextoctopus.install-result/1",
                        "ok": False,
                        "reason": "docker-unavailable",
                    }, indent=2, sort_keys=True))
                    return 1
                proposed_installed_at = datetime.datetime.now(
                    datetime.UTC,
                ).isoformat().replace("+00:00", "Z")
                instance_id, installed_at = _install_attempt_identity(
                    instance_root,
                    args.target,
                    proposed_instance_id=secrets.token_hex(16),
                    proposed_installed_at=proposed_installed_at,
                )
                receipt = execute_install(
                    plan,
                    doctor,
                    release,
                    signature,
                    private_config=private_config,
                    instance_id=instance_id,
                    installed_at=installed_at,
                    docker=Path(docker_name),
                    managed_ingress=managed_ingress,
                    apply=True,
                )
        except (
            AcquisitionError,
            ConfigError,
            InstallError,
            OnboardingError,
            ReleaseError,
            RuntimeError,
            ValueError,
        ) as error:
            print(json.dumps({
                "schema": "contextoctopus.install-result/1",
                "ok": False,
                "reason": str(error),
            }, indent=2, sort_keys=True))
            return 1
        if args.official_home:
            cockpit_url = args.cockpit_url
            private_origin = user_environment.get("OC_PRIVATE_PUBLIC_ORIGIN")
            if cockpit_url == "/cockpit" and private_origin:
                cockpit_url = private_origin + "/cockpit"
            try:
                pairing = pair_instance(
                    instance_root,
                    args.official_home,
                    instance_status(instance_root),
                    instance_name=args.instance_name,
                    cockpit_url=cockpit_url,
                )
            except (PairingError, RuntimeError, ValueError) as error:
                print(json.dumps({
                    "schema": "contextoctopus.first-boot-result/1",
                    "ok": False,
                    "installed": True,
                    "release_id": receipt["release_id"],
                    "pairing": {
                        "state": "failed",
                        "reason": str(error),
                        "retry": {
                            "action": "pair",
                            "instance_root": str(instance_root),
                            "official_home": args.official_home,
                        },
                    },
                }, ensure_ascii=False, indent=2, sort_keys=True))
                return 2
            if private_origin and sys.stdin.isatty() and not args.defer_finish_setup:
                try:
                    opener = (lambda url: False) if args.no_open_browser else webbrowser.open
                    completed = complete_first_boot(
                        instance_root,
                        user_environment["OC_PRIVATE_PUBLIC_ORIGIN"],
                        instance_status(instance_root),
                        docker=Path(docker_name),
                        timeout_seconds=args.claim_timeout,
                        open_browser=opener,
                        review_notifier=_notify_first_boot,
                        apply=True,
                    )
                    connection = (
                        _viewer_connection(instance_root)
                        if args.target != "local" and not args.json else None
                    )
                except (
                    FirstBootError,
                    OwnerBootstrapError,
                    PairingError,
                    RuntimeError,
                    ValueError,
                ) as error:
                    print(json.dumps({
                        "schema": "contextoctopus.first-boot-result/2",
                        "ok": False,
                        "installed": True,
                        "release_id": receipt["release_id"],
                        "pairing": pairing,
                        "reason": str(error),
                        "retry": {
                            "action": "finish-setup",
                            "instance_root": str(instance_root),
                        },
                    }, ensure_ascii=False, indent=2, sort_keys=True))
                    return 2
                print(json.dumps({
                    **completed,
                    "installed": True,
                    "release_id": receipt["release_id"],
                }, ensure_ascii=False, indent=2, sort_keys=True))
                if connection is not None:
                    print(_human_connection(connection), file=sys.stderr, flush=True)
                return 0
            print(json.dumps({
                "schema": "contextoctopus.first-boot-result/1",
                "ok": True,
                "installed": True,
                "release_id": receipt["release_id"],
                "pairing": pairing,
            }, ensure_ascii=False, indent=2, sort_keys=True))
            return 0
        print(json.dumps(receipt, ensure_ascii=False, indent=2, sort_keys=True))
        return 0

    release_available = False
    release_reason = "not-supplied"
    if args.release_dir is not None:
        try:
            selected_release = load_release(args.release_dir)
            selected_signature = verify_release_signature(selected_release)
            release_available = selected_signature.get("verified") is True
            release_reason = str(
                selected_signature.get("reason") or "signature-not-verified",
            )
        except ReleaseError:
            release_reason = "release-invalid"
    document = run_doctor(
        plan,
        release_available=release_available,
        release_reason=release_reason,
        managed_ingress=managed_ingress,
    )
    print(json.dumps(document, ensure_ascii=False, indent=2, sort_keys=True) if args.json else _human_doctor(document))
    return 0 if document["install_ready"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
