"""Real chain: OC → OC Autopilot → slim Omnigent → the real Claude Code / Codex → OC.

Creates one small unattended Task, runs the Autopilot's driver until the Task is
done, given back or the time limit is hit, and prints the Task's timeline.

Against a real OC that this machine's Autopilot is connected to (test machine):

    oc-autopilot connect https://<oc>          # once; then add the project folder
    oc-autopilot project add <project> <empty git folder>
    python autopilot/tests/real_chain.py --project <project> --agent claude

On a dev box without any OC deployment, ``--fixture`` starts OC App in-process
(needs OC's interpreter: PYTHONPATH=.:autopilot:autopilot/tests .venv/bin/python …).
"""

from __future__ import annotations

import argparse
import contextlib
import json
import tempfile
import time
from pathlib import Path

from oc_autopilot.config import Config, Credentials, Paths
from oc_autopilot.driver import Driver
from oc_autopilot.engine.omnigent import OmnigentEngine
from oc_autopilot.oc import LeaseClient, McpSession
from oc_autopilot.schedules import ANY_AGENT
from oc_autopilot.state import State

TASK = ("Create a file named SPRITE_CHECK.md in the working folder containing exactly the line "
        "'OC Autopilot real chain OK', then publish findings and acceptance evidence for this Task "
        "and submit it.")


def run(config: Config, token: str, project: str, agent: str, minutes: float,
        data_dir: Path, timeline) -> dict:
    client = LeaseClient(McpSession(config.oc_url, token), agent, machine=config.machine_ref)
    created = client.create_task({
        "project": project, "title": "OC Autopilot real chain check", "description": TASK,
        "execution_mode": "automatic", "allocation": ANY_AGENT,
        "acceptance": ["SPRITE_CHECK.md exists with the exact line"],
        "unattended": True, "machine": config.machine_ref, "agent": agent,
        "idempotency_key": f"autopilot-real-chain-{int(time.time())}",
    })["task"]
    print("created", created["ref"])
    engine = OmnigentEngine(url=config.omnigent_url, data_dir=data_dir,
                            full_access=config.full_access)
    driver = Driver(config, engine, {agent: client}, state=State(), mcp_token=token)
    deadline = time.monotonic() + minutes * 60
    seen_hold = False
    while time.monotonic() < deadline:
        driver.tick()
        seen_hold = seen_hold or bool(driver.state.holds)
        if seen_hold and not driver.state.holds:
            break
        time.sleep(config.poll_seconds)
    driver.shutdown()
    result = timeline(project, str(created["id"]))
    print(json.dumps(result, ensure_ascii=False, indent=1)[:6000])
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--project", default="apollo")
    parser.add_argument("--agent", default="claude", choices=("claude", "codex"))
    parser.add_argument("--minutes", type=float, default=20)
    parser.add_argument("--fixture", action="store_true", help="start OC App in-process (dev box)")
    args = parser.parse_args()
    paths = Paths.default()
    if not args.fixture:
        config = Config.load(paths)
        token = Credentials(paths).machine
        if not (config.connected and token and args.project in config.projects):
            raise SystemExit("connect first and add the project folder (see the docstring)")
        session = McpSession(config.oc_url, token)
        timeline = lambda project, task_id: session.invoke(  # noqa: E731
            "work/task-lease", {"project": project, "task_id": task_id})
        result = run(config, token, args.project, args.agent, args.minutes,
                     paths.state_dir / "omnigent", timeline)
        return 0 if result.get("task_status") == "done" else 1
    from test_e2e_real_oc import MACHINE, real_oc
    with contextlib.ExitStack() as stack:
        services, tokens, base, root = stack.enter_context(real_oc())
        folder = Path(tempfile.mkdtemp(prefix="autopilot-real-chain-"))
        config = Config(oc_url=base, machine_label="build-01", machine_ref=MACHINE,
                        agents=[args.agent], projects={"apollo": str(folder)},
                        max_rounds=3, stall_minutes=3, max_restarts=1, poll_seconds=3)
        token = tokens["build-01-autopilot"]
        timeline = lambda project, task_id: services.work_lease_api.task_lease(  # noqa: E731
            task_id, project=project)
        result = run(config, token, "apollo", args.agent, args.minutes,
                     Path.home() / ".omnigent", timeline)
        print("task status:", result.get("task_status"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
