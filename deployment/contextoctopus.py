#!/usr/bin/env python3
"""Plan and inspect a ContextOctopus private-instance deployment."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from deployment.diagnostics import diagnostics_report
from deployment.doctor import run_doctor
from deployment.handoff import HandoffError, connection_handoff
from deployment.ingress import existing_ingress_plan
from deployment.model import TARGETS, build_plan, default_instance_root
from deployment.providers.digitalocean import launch_plan as digitalocean_launch_plan
from deployment.release import ReleaseError, load_release, rejected_inspection
from deployment.signature import verify_release_signature
from deployment.status import instance_status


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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "command", choices=(
            "plan", "doctor", "status", "diagnostics", "handoff",
            "ingress-plan", "inspect-release", "cloud-plan",
        ),
    )
    parser.add_argument("--target", choices=TARGETS, default="local")
    parser.add_argument("--instance-root", type=Path)
    parser.add_argument("--release-dir", type=Path)
    parser.add_argument("--provider", choices=("digitalocean",), default="digitalocean")
    parser.add_argument("--endpoint")
    parser.add_argument("--hostname")
    parser.add_argument("--json", action="store_true", help="emit the stable JSON contract")
    args = parser.parse_args(argv)

    if args.command == "cloud-plan":
        document = digitalocean_launch_plan()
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
    if args.command == "status":
        document = instance_status(instance_root)
        print(json.dumps(document, ensure_ascii=False, indent=2, sort_keys=True) if args.json else _human_status(document))
        return 0 if document["ready"] else 1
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
    try:
        plan = build_plan(args.target, instance_root)
    except ValueError as error:
        parser.error(str(error))

    if args.command == "plan":
        document = plan.to_dict()
        print(json.dumps(document, ensure_ascii=False, indent=2, sort_keys=True) if args.json else _human_plan(document))
        return 0

    document = run_doctor(plan)
    print(json.dumps(document, ensure_ascii=False, indent=2, sort_keys=True) if args.json else _human_doctor(document))
    return 0 if document["install_ready"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
