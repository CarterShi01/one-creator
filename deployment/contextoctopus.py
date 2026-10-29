#!/usr/bin/env python3
"""Plan and inspect a ContextOctopus private-instance deployment."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from deployment.doctor import run_doctor  # noqa: E402
from deployment.model import TARGETS, build_plan, default_instance_root  # noqa: E402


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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("plan", "doctor"))
    parser.add_argument("--target", choices=TARGETS, default="local")
    parser.add_argument("--instance-root", type=Path)
    parser.add_argument("--json", action="store_true", help="emit the stable JSON contract")
    args = parser.parse_args(argv)

    instance_root = args.instance_root or default_instance_root(args.target, Path.home())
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
