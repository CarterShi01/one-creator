#!/usr/bin/env python3
"""Deterministic external Agent turn for the isolated system-E2E Provider wire.

The process enters OC only through the authenticated MCP surface. It waits for
the browser-driven takeover/return cycle, then publishes the same Task result
documents a real Hand is instructed to produce. The token is read from the
process environment and is never accepted as a command-line argument.
"""

from __future__ import annotations

import argparse
import asyncio
import time

from oc_app.platform.connectors.oc_app_client import invoke


async def run(*, app: str, project: str, task: str) -> None:
    deadline = time.monotonic() + 240
    while time.monotonic() < deadline:
        view = await invoke(
            "work/task-attempts",
            {"project": project, "task_id": task},
            url=app,
            read_only=True,
        )
        attempts = view.get("attempts") if isinstance(view, dict) else None
        current = attempts[0] if isinstance(attempts, list) and attempts else {}
        if (
            current.get("control_mode") == "automation_control"
            and int(current.get("control_revision") or 0) >= 5
        ):
            break
        await asyncio.sleep(1)
    else:
        raise TimeoutError("Founder takeover/return cycle did not reach revision 5")

    # Leave enough time for Cockpit Next to render and persist the returned
    # control state before this external Agent publishes terminal evidence.
    await asyncio.sleep(12)
    subject_ref = f"kanban://{project}/_work/{task}"
    publication = "work/root-task-execution/root-task-result/task-result/write-result"
    await invoke(
        publication,
        {
            "subject_ref": subject_ref,
            "document": "findings.md",
            "body": (
                "# System E2E findings\n\n"
                "Cockpit Next created one automatic Task, Prefect dispatched one "
                "Attempt, and the same Omnigent Session survived Founder takeover "
                "and return without duplicate execution state.\n"
            ),
        },
        url=app,
    )

    await invoke(
        publication,
        {
            "subject_ref": subject_ref,
            "document": "acceptance.md",
            "body": (
                "# Acceptance evidence\n\n"
                "- PASS: exactly one Prefect Attempt exists.\n"
                "- PASS: exactly one automatic Session binding exists.\n"
                "- PASS: Founder takeover and return used the same CAS-controlled Attempt.\n\n"
                "OC-ACCEPTANCE: PASS\n"
            ),
        },
        url=app,
    )

    # The Provider wire changes the Session to idle only after both required
    # publications exist. That lets the real Prefect task run its normal
    # evidence gate before this helper exits.
    print("OC_E2E_EVIDENCE_PUBLISHED", flush=True)

    deadline = time.monotonic() + 120
    while time.monotonic() < deadline:
        view = await invoke(
            "work/task-attempts",
            {"project": project, "task_id": task},
            url=app,
            read_only=True,
        )
        attempts = view.get("attempts") if isinstance(view, dict) else None
        current = attempts[0] if isinstance(attempts, list) and attempts else {}
        if current.get("outcome") == "succeeded":
            return
        await asyncio.sleep(1)
    raise TimeoutError("Prefect did not acknowledge the published evidence")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--app", required=True)
    parser.add_argument("--project", required=True)
    parser.add_argument("--task", required=True)
    args = parser.parse_args()
    asyncio.run(run(app=args.app, project=args.project, task=args.task))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
