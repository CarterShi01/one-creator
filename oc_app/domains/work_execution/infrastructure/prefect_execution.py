"""WorkExecution's read/verify/resume adapter for Prefect-owned executions."""

from __future__ import annotations

import json
import os
from uuid import UUID

from prefect.client.orchestration import get_client


MARKER = "#prefect:"
CHECKPOINT_PREFIX = "oc-checkpoint-"


def split_runner_ref(value: str | None) -> tuple[str, str | None]:
    stable, mark, run_id = str(value or "").rpartition(MARKER)
    if not mark: return str(value or ""), None
    try: return stable, str(UUID(run_id))
    except (TypeError, ValueError): return str(value or ""), None


def is_prefect_run(value: str | None) -> bool:
    try: UUID(str(value or "")); return True
    except (TypeError, ValueError): return False


def _client():
    if not os.environ.get("PREFECT_API_URL"):
        raise RuntimeError("PREFECT_API_URL is required for Prefect execution authority")
    return get_client(sync_client=True)


def read_checkpoint(flow_run_id: str) -> dict:
    with _client() as client:
        rows = client.filter_flow_run_input(UUID(flow_run_id), key_prefix=CHECKPOINT_PREFIX,
                                            limit=200, exclude_keys=set())
    if not rows: return {}
    try: return json.loads(max(rows, key=lambda row: row.key).value)
    except (TypeError, ValueError): return {}


def flow_state(flow_run_id: str) -> str:
    with _client() as client: run = client.read_flow_run(UUID(flow_run_id))
    return str(run.state.type.value if run.state else "UNKNOWN")


def verify(flow_run_id: str, board: str, card_id: str) -> dict:
    if not is_prefect_run(flow_run_id): return {"ok": False, "reason": "not-prefect-run"}
    try: state, saved = flow_state(flow_run_id), read_checkpoint(flow_run_id)
    except Exception as error: return {"ok": False, "reason": f"prefect-unavailable:{type(error).__name__}"}
    card = saved.get("card") if isinstance(saved, dict) else None
    matches = isinstance(card, dict) and str(card.get("id")) == str(card_id) and str(card.get("board")) == str(board)
    live = state in {"RUNNING", "PAUSED", "SCHEDULED", "PENDING"}
    return {"ok": bool(matches and live), "state": state,
            "reason": "ok" if matches and live else "flow-or-card-superseded"}


def resume(flow_run_id: str, answer: dict) -> dict:
    try:
        with _client() as client: result = client.resume_flow_run(UUID(flow_run_id), run_input=answer)
        return {"ok": str(result.status).upper().endswith("ACCEPT") or not result.details,
                "flow_run_id": flow_run_id, "status": str(result.status)}
    except Exception as error:
        return {"ok": False, "error": f"prefect-resume:{type(error).__name__}:{error}"}


__all__ = ["CHECKPOINT_PREFIX", "MARKER", "flow_state", "is_prefect_run", "read_checkpoint",
           "resume", "split_runner_ref", "verify"]
