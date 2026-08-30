#!/usr/bin/env python3
"""GJ02 — Prefect executes one Kanboard Task through an Omnigent Session."""
from __future__ import annotations

import json
import os
import sqlite3
import urllib.request
from pathlib import Path

from .lib import Harness, JourneyFailure, JourneySkip


def _token(path: Path) -> str:
    raw = path.read_text(encoding="utf-8").strip()
    try:
        return str(json.loads(raw).get("access_token") or "")
    except (json.JSONDecodeError, AttributeError):
        return raw


def run(h: Harness) -> None:
    with h.journey("GJ02", "Kanboard Task → Prefect → Omnigent Session"):
        for name in ("check_task_sessions.py", "check_task_automation.py",
                     "check_runtime_provider.py"):
            h.check(name, lambda name=name: h.command(
                "gj02-" + name.removesuffix(".py"),
                [os.sys.executable, "oc_app/tests/" + name], timeout=300,
            ).stdout[-500:])

        if not h.full:
            h.check("real paid phase", lambda: (_ for _ in ()).throw(
                JourneySkip("contract mode stops before paid evidence verification")
            ), required=False)
            return

        project = os.environ.get("OC_GOLDEN_AUTOMATION_PROJECT", "").strip()
        task_id = os.environ.get("OC_GOLDEN_AUTOMATION_TASK_ID", "").strip()
        storage = Path(os.environ.get(
            "OC_STORAGE_ROOT", str(Path.home() / ".local/share/one-creator/storage")
        ))
        if not project or not task_id.isdigit():
            raise JourneyFailure(
                "set OC_GOLDEN_AUTOMATION_PROJECT and OC_GOLDEN_AUTOMATION_TASK_ID"
            )

        database = storage / "state" / "oc.db"
        token_file = storage / "providers" / "omnigent" / "oc-app-token"

        def paid_evidence() -> dict:
            with sqlite3.connect(database) as connection:
                connection.row_factory = sqlite3.Row
                attempt = connection.execute(
                    "SELECT * FROM automation_attempt_binding "
                    "WHERE project=? AND task_id=? AND task_session_binding_id IS NOT NULL "
                    "ORDER BY created_at DESC LIMIT 1", (project, task_id),
                ).fetchone()
                if attempt is None:
                    raise JourneyFailure("no completed Task/Prefect attempt binding")
                binding = connection.execute(
                    "SELECT provider_session_ref FROM task_session_binding WHERE binding_id=?",
                    (attempt["task_session_binding_id"],),
                ).fetchone()
                if binding is None:
                    raise JourneyFailure("attempt has no Task/Session binding")
                session_id = str(binding[0])

            request = urllib.request.Request(
                "http://127.0.0.1:6767/v1/sessions/" + session_id
                + "?include_items=true&include_liveness=true&refresh_state=true",
                headers={"Authorization": "Bearer " + _token(token_file)},
            )
            with urllib.request.urlopen(request, timeout=15) as response:
                session = json.load(response)
            output = ""
            for item in session.get("items") or []:
                data = item.get("data") if isinstance(item, dict) else None
                if not isinstance(data, dict) or data.get("role") != "assistant":
                    continue
                output = "".join(
                    str(part.get("text") or "") for part in data.get("content") or []
                    if isinstance(part, dict)
                ).strip()
            expected = os.environ.get("OC_GOLDEN_AUTOMATION_EXPECTED", "OC_PAID_E2E_OK")
            cost = float(session.get("total_cost_usd") or 0)
            usage = session.get("usage_by_model") or {}
            tokens = sum(int(bucket.get("total_tokens") or 0)
                         for bucket in usage.values() if isinstance(bucket, dict))
            if session.get("status") != "idle" or output != expected:
                raise JourneyFailure("Omnigent Session lacks the expected terminal output")
            if tokens <= 0 or cost <= 0:
                raise JourneyFailure("paid Session has no nonzero token/cost evidence")
            return {
                "project": project, "task_id": task_id,
                "prefect_flow_run_ref": attempt["prefect_flow_run_ref"],
                "session_ref": session_id, "status": session["status"],
                "total_tokens": tokens, "total_cost_usd": cost,
                "output_verified": True,
            }

        h.check("real paid Task/Prefect/Session terminal evidence", paid_evidence)
