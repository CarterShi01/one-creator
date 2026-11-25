"""One unattended Task done by a real, signed-in Agent through the whole chain.

WARNING: run this only with a dedicated test account on the test machine, never
with someone's personal Agent account. Driving a subscription login through an
adapter, the Agent SDK or ``claude -p`` may break the vendor's terms and get the
account suspended.

Real OC App MCP over HTTP -> hosting driver -> ACP engine -> bundled adapter ->
the Agent the person installed. The person's side (answering a permission
question in OC) is played by this script. It spends the Agent account's quota,
so it is never part of the unit tests. Needs Node, the fetched adapters
(``hosting/packaging/fetch_adapters.py``) and the Agent installed and signed in.

    OC_HOSTING_ADAPTER_ROOT=<folder containing adapters/> \\
    PYTHONPATH=.:hosting:hosting/tests .venv/bin/python hosting/tests/real_agent_chain.py claude
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

from oc_hosting.config import Config
from oc_hosting.driver import Driver
from oc_hosting.engine.acp import AcpEngine
from oc_hosting.oc import LeaseClient, McpSession
from oc_hosting.state import State

from test_e2e_real_oc import ANY_AGENT, MACHINE, real_oc


def main(agent: str) -> int:
    root = Path(os.environ["OC_HOSTING_ADAPTER_ROOT"])
    with real_oc() as (services, tokens, base, workdir):
        work, leases = services.work_api, services.work_lease_api
        folder = workdir / "apollo-checkout"
        folder.mkdir()
        os.system(f"git -C {folder} init -q")
        task = work.create_task(
            "Write the greeting file", project="apollo", execution_mode="automatic",
            allocation=ANY_AGENT, unattended=True,
            description="Create a file named hello.txt in the project folder containing exactly the word hi.",
            acceptance=["hello.txt exists in the project folder and contains hi"],
        )["task"]
        config = Config(oc_url=base, machine_label="build-01", machine_ref=MACHINE,
                        agents=[agent], projects={"apollo": str(folder)}, max_rounds=3,
                        stall_minutes=10, poll_seconds=5, confirm="ask")
        token = tokens["build-01-hosting"]
        client = LeaseClient(McpSession(base, token), agent, machine=MACHINE)
        engine = AcpEngine(state_dir=workdir / "engine", root=root)
        print("agents:", {key: value["state"] for key, value in engine.probe(force=True).items()
                          if key == agent})
        driver = Driver(config, engine, {agent: client}, state=State(), mcp_token=token)
        answered: set[str] = set()
        started = time.monotonic()
        last = ""
        while time.monotonic() - started < 15 * 60:
            driver.tick()
            view = leases.task_lease(str(task["id"]))
            lease = view.get("lease") or {}
            line = f"{lease.get('state')} · {(lease.get('last_progress') or {}).get('summary', '')}"
            if line != last:
                print(f"[{int(time.monotonic() - started):4d}s] {line}")
                last = line
            if os.environ.get("OC_HOSTING_TRACE"):
                for hold in driver.state.holds:
                    if hold.session:
                        state = engine.state(hold.session)
                        trace = f"      engine {state.status} {state.activity[:90]} {state.detail} {bool(state.request)}"
                        if trace != getattr(main, "_trace", ""):
                            print(trace)
                            main._trace = trace
            question = lease.get("question") or {}
            if lease.get("state") == "waiting_human" and question.get("id") not in answered:
                print("    person sees:", question.get("kind"), question.get("tool"), "->", "allow_once")
                leases.answer_question(str(task["id"]), "allow_once" if question.get("kind") == "permission"
                                       else "Go ahead.")
                answered.add(question.get("id"))
            current = work.get_task(str(task["id"]))
            if current.get("status") in {"done", "review"} or lease.get("state") in {"succeeded", "released", "expired", "revoked"}:
                break
            time.sleep(2)
        current = work.get_task(str(task["id"]))
        greeting = folder / "hello.txt"
        print("task status:", current.get("status"), "| lease:", (leases.task_lease(str(task["id"])).get("lease") or {}).get("state"))
        print("hello.txt:", repr(greeting.read_text()) if greeting.exists() else None)
        for hold in list(driver.state.holds):
            if hold.session:
                engine.stop(hold.session)
        return 0 if greeting.exists() else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "claude"))
