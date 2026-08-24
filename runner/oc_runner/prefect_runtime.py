"""Runner-owned Prefect flow identity and recovery checkpoint helpers."""

from __future__ import annotations

import json
import os
import time
from uuid import UUID

from prefect.client.orchestration import get_client


MARKER = "#prefect:"
CHECKPOINT_PREFIX = "oc-checkpoint-"


def runner_ref(stable: str, flow_run_id: str) -> str:
    return f"{stable}{MARKER}{flow_run_id}"


def _client():
    if not os.environ.get("PREFECT_API_URL"):
        raise RuntimeError("PREFECT_API_URL is required for Prefect execution authority")
    return get_client(sync_client=True)


def write_checkpoint(flow_run_id: str, value: dict) -> None:
    key = CHECKPOINT_PREFIX + str(time.time_ns())
    with _client() as client:
        client.create_flow_run_input(UUID(flow_run_id), key, json.dumps(value, sort_keys=True))


def read_checkpoint(flow_run_id: str) -> dict:
    with _client() as client:
        rows = client.filter_flow_run_input(UUID(flow_run_id), key_prefix=CHECKPOINT_PREFIX,
                                            limit=200, exclude_keys=set())
    if not rows: return {}
    try: return json.loads(max(rows, key=lambda row: row.key).value)
    except (TypeError, ValueError): return {}


__all__ = ["CHECKPOINT_PREFIX", "MARKER", "read_checkpoint", "runner_ref", "write_checkpoint"]
