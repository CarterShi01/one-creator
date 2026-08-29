"""A vertical slice proving durable ACP/HITL orchestration with Prefect."""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel
from prefect import flow, task
from prefect.cache_policies import INPUTS
from prefect.flow_runs import suspend_flow_run


class HumanAnswer(BaseModel):
    approved: bool
    note: str = ""


def _record(journal_path: str, step: str, payload: dict) -> None:
    with Path(journal_path).open("a", encoding="utf-8") as stream:
        stream.write(json.dumps({"step": step, **payload}, sort_keys=True) + "\n")


@task(persist_result=True, cache_policy=INPUTS)
def claim(journal_path: str) -> dict:
    """Stand-in for the OC App claim REST operation during the isolated proof."""
    result = {"card": "TASK-1", "claim_run_id": "claim-1"}
    _record(journal_path, "claim", result)
    return result


@task(persist_result=True, cache_policy=INPUTS)
def acp_run(claimed: dict, journal_path: str) -> dict:
    """The Phase-1 ACP boundary; its live transport has a separate canary."""
    result = {**claimed, "gateway_run_id": "acp-shadow-1", "status": "needs-human"}
    _record(journal_path, "acp_run", result)
    return result


@task(persist_result=True, cache_policy=INPUTS)
def signal_done(execution: dict, answer: dict, journal_path: str) -> dict:
    result = {**execution, "answer": answer, "status": "done"}
    _record(journal_path, "signal_done", result)
    return result


@flow(name="oc-0119-durable-probe", persist_result=True)
def durable_probe(journal_path: str) -> dict:
    claimed = claim(journal_path)
    execution = acp_run(claimed, journal_path)
    answer = suspend_flow_run(
        wait_for_input=HumanAnswer,
        timeout=None,
        key="oc-0119-hitl",
    )
    return signal_done(execution, answer.model_dump(), journal_path)


__all__ = ["HumanAnswer", "durable_probe"]
