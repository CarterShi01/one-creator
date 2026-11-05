"""Native status hook: copy scalar execution evidence, never transcript fields."""
import os
from pathlib import Path
from .reported import EvidenceOutbox
from .resident_sender import digest


def observe_execution(record):
    """Native ledger identifiers are the run subjects; never inspect output/error."""
    if not record or not os.environ.get("HERMES_NATIVE_REPORT_STATE"):
        return
    status = {"claimed": "queued", "running": "running", "completed": "completed",
              "failed": "failed", "unknown": "unknown"}.get(record.get("status"))
    if status is None:
        return
    root = Path(os.environ["HERMES_NATIVE_REPORT_STATE"])
    box = EvidenceOutbox(root / "provider-evidence.sqlite3", "hermes-mock",
                         os.environ.get("HERMES_INSTANCE", "cron"))
    definition, run = str(record["job_id"]), str(record["id"])
    # Definition ownership belongs to the schedule inventory, not execution
    # replay: never re-enable a paused/edited schedule from a run observation.
    box.put("cron:" + digest([run, status]), "run", run,
            {"definition_id": definition, "status": status})


def replay_executions():
    """Repair the ledger-commit/outbox gap without re-running any native work."""
    if not os.environ.get("HERMES_NATIVE_REPORT_STATE"):
        return
    from cron.executions import _transaction
    with _transaction() as db:
        rows = db.execute("SELECT * FROM executions ORDER BY claimed_at,id").fetchall()
    for row in rows:
        observe_execution(dict(row))


def observe(row):
    root = os.environ.get("HERMES_NATIVE_REPORT_STATE")
    if not root:
        return
    instance = os.environ.get("HERMES_INSTANCE", "conversation")
    box = EvidenceOutbox(Path(root) / "provider-evidence.sqlite3", "hermes-mock", instance)
    run_id = str(row["run_id"])
    definition = str(row.get("session_id") or "native")
    facts = {"definition_id": definition, "enabled": True, "state": "configured"}
    box.put("definition:" + digest(facts), "definition", definition, facts, snapshot=True)
    facts = {"definition_id": definition, "status": str(row["status"])}
    usage = row.get("usage") or {}
    for key in ("input_tokens", "output_tokens", "total_tokens"):
        if type(usage.get(key)) is int and usage[key] >= 0:
            facts[key] = usage[key]
    # Adjacent equal snapshots are suppressed durably; running -> approval ->
    # running remains a new event, including across reporter process restarts.
    key = "run:" + digest([run_id, row.get("updated_at"), facts])
    box.put(key, "run", run_id, facts, snapshot=True)