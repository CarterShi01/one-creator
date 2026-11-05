"""Execute locked upstream functions with I/O/model boundaries replaced, not their logic."""
import ast
import contextlib
import concurrent.futures
import contextvars
from datetime import datetime, timezone
import logging
import os
from pathlib import Path
import sys
import threading
import time
import types
from unittest.mock import patch


def functions(path, names, namespace):
    tree = ast.parse(path.read_text())
    nodes = [n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name in names]
    assert {n.name for n in nodes} == set(names)
    # Postponed annotations preserve the exact body without importing providers.
    nodes.insert(0, ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0))
    exec(compile(ast.fix_missing_locations(ast.Module(body=nodes, type_ignores=[])), str(path), "exec"), namespace)
    return namespace


def verify(checkout):
    from hermes.reported import EvidenceOutbox
    from hermes.tests.test_report_delivery import RealClient, REFS
    from hermes.mcp_client import MCPError
    from hermes.instances.cron import run_now
    home = checkout / "native-home"
    home.mkdir()
    (home / "config.yaml").write_text("model: {}\n")
    env = {"HERMES_HOME": str(home), "HERMES_MOCK_ISOLATED_ENV": "1",
           "HERMES_NATIVE_REPORT_STATE": str(checkout / "cron-receipts"),
           "HERMES_INSTANCE": "cron", "OC_TOKEN": "private-test-only",
           "HERMES_MODEL_API_KEY": "model-test-only"}
    with patch.dict(os.environ, env):
        loader = functions(checkout / "hermes_cli/env_loader.py", ["load_hermes_dotenv"], {"os": os, "Path": Path})
        config = functions(checkout / "hermes_cli/config.py", ["load_env", "reload_env"],
                           {"os": os, "Path": Path, "OPTIONAL_ENV_VARS": {"HERMES_MODEL_API_KEY": None}, "_EXTRA_ENV_KEYS": set()})
        assert loader["load_hermes_dotenv"](hermes_home=home) == []
        assert config["reload_env"]() == 0
        scope = functions(checkout / "agent/secret_scope.py", ["build_profile_secret_scope"], {"os": os, "Path": Path})
        assert scope["build_profile_secret_scope"](home)["OC_TOKEN"] == env["OC_TOKEN"]
        for key in ("OC_TOKEN", "HERMES_MODEL_API_KEY", "API_SERVER_KEY"):
            with patch.dict(os.environ, {key: "new"}):
                (home / ".env").write_text(key + "=old\n")
                before = (home / ".env").read_bytes()
                for call in (lambda: loader["load_hermes_dotenv"](hermes_home=home), config["reload_env"]):
                    try:
                        call()
                    except RuntimeError as error:
                        assert "old" not in str(error)
                    else:
                        raise AssertionError("conflicting Home accepted")
                assert (home / ".env").read_bytes() == before
        (home / ".env").unlink()

        # Real upstream SQLite ledger module, with only platform dependencies stubbed.
        jobs = types.ModuleType("cron.jobs")
        jobs._ensure_cron_dir = lambda p: p.mkdir(parents=True, exist_ok=True)
        constants = types.ModuleType("hermes_constants")
        constants.get_hermes_home = lambda: home
        clock = types.ModuleType("hermes_time")
        clock.now = lambda: datetime.now(timezone.utc)
        state = types.ModuleType("hermes_state")
        state.apply_wal_with_fallback = lambda conn, **kw: None
        cron = types.ModuleType("cron")
        cron.__path__ = []
        ledger = types.ModuleType("cron.executions")
        modules = {"cron": cron, "cron.jobs": jobs, "cron.executions": ledger,
                   "hermes_constants": constants, "hermes_time": clock, "hermes_state": state}
        with patch.dict(sys.modules, modules):
            exec(compile((checkout / "cron/executions.py").read_text(), "locked-executions", "exec"), ledger.__dict__)
            ledger.EXECUTIONS_FILE = home / "executions.db"
            ledger._process_start_time = lambda pid: 1
            native = functions(checkout / "cron/scheduler.py", ["run_job"], {
                "Path": Path, "logger": logging.getLogger("fixture"), "_get_hermes_home": lambda: home,
                "_hermes_now": clock.now, "SILENT_MARKER": "silent", "_parse_wake_gate": lambda text: True,
                "_run_job_script_with_claim_heartbeat": lambda job, *a, **k: (job["fixture_success"], "PRIVATE OUTPUT")})
            loader_module = types.ModuleType("hermes_cli.env_loader")
            loader_module.load_hermes_dotenv = loader["load_hermes_dotenv"]
            with patch.dict(sys.modules, {"hermes_cli.env_loader": loader_module}):
                secret_scope = types.ModuleType("agent.secret_scope")
                secret_scope.build_profile_secret_scope = lambda p: {}
                secret_scope.set_secret_scope = lambda value: object()
                secret_scope.reset_secret_scope = lambda token: None
                sys.modules["agent.secret_scope"] = secret_scope
                logger = logging.getLogger("fixture")
                scheduler = functions(checkout / "cron/scheduler.py", ["tick", "run_one_job", "_run_one_job_body"], {
                    "os": os, "Path": Path, "time": time, "contextlib": contextlib,
                    "contextvars": contextvars, "concurrent": concurrent, "logger": logger,
                    "fcntl": __import__("fcntl"), "msvcrt": None,
                    "_get_hermes_home": lambda: home, "_hermes_now": clock.now,
                    "_get_lock_paths": lambda: (home, home / "tick.lock"),
                    "_ensure_cron_dir": jobs._ensure_cron_dir,
                    "_should_yield_tick_to_fresh_gateway": lambda: None,
                    "_last_dead_owner_reap_at": time.monotonic(), "_DEAD_OWNER_REAP_INTERVAL_SECONDS": 9999,
                    "_maybe_run_worktree_maintenance": lambda: None, "_running_job_ids": set(),
                    "_running_futures": {}, "_running_lock": threading.RLock(), "_running_fire_owners": {},
                    "advance_next_runs": lambda ids: None, "load_config": lambda: {},
                    "_interpreter_shutting_down": lambda *a: False,
                    "try_register_running_job": lambda ident: True, "release_running_job": lambda ident: None,
                    "claim_job_for_fire": lambda ident, **kw: dict(active[0]), "claim_dispatch": lambda ident: True,
                    "_run_with_fire_claim_heartbeat": lambda job, fn: fn(None),
                    "create_execution": ledger.create_execution, "mark_execution_running": ledger.mark_execution_running,
                    "finish_execution": ledger.finish_execution, "save_job_output": lambda *a: "fixture-output",
                    "mark_job_run": lambda *a, **kw: True, "_is_interrupted": lambda *a: False,
                    "_consume_interrupted_flag": lambda *a: False, "_normalize_deliver_value": lambda v: v,
                    "_is_cron_silence_response": lambda v: False, "_deliver_result": lambda *a, **kw: None,
                    "_upsert_incident_for_failure": lambda *a, **kw: (False, None),
                    "_summarize_cron_failure_for_delivery": lambda *a: "failure",
                    "_failure_streak_nudge": lambda *a: "", "_mark_incident_alerted": lambda *a: None,
                    "SILENT_MARKER": "silent", "BLOCKED_CONFIG_MARKER": "[blocked]",
                    "BLOCKED_CONFIG_SILENT_MARKER": "[blocked-silent]", "DRIFT_SKIP_MARKER": "[drift]",
                    "DRIFT_SKIP_SILENT_MARKER": "[drift-silent]"})
                active = []
                # Both actual upstream no_agent function results and a model
                # boundary fixture traverse the SAME real durable ledger hook.
                for source in ("manual", "scheduled"):
                    for no_agent in (True, False):
                        for success in (True, False):
                            job = {"id": f"{source}-{no_agent}-{success}", "no_agent": no_agent,
                                   "script": "fixture", "fixture_success": success}
                            def run(job, **kwargs):
                                if job["no_agent"]:
                                    return native["run_job"](job, **kwargs)
                                return success, "PRIVATE MODEL OUTPUT", "response", None
                            store = types.SimpleNamespace(save_job_output=lambda *a: None, mark_job_run=lambda *a: None)
                            if source == "manual":
                                provider = types.SimpleNamespace(cron_jobs=lambda: store,
                                    cron_scheduler=lambda: types.SimpleNamespace(run_job=run))
                                with patch.object(run_now, "_hermes_provider", lambda: provider):
                                    run_now._execute(job)
                            else:
                                active[:] = [job]
                                scheduler["get_due_jobs"] = lambda: list(active)
                                scheduler["run_job"] = run
                                with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                                    scheduler["_get_parallel_pool"] = lambda workers: pool
                                    assert scheduler["tick"](False) == 1
                sys.modules.pop("agent.secret_scope", None)
            box = EvidenceOutbox(checkout / "cron-receipts/provider-evidence.sqlite3", "hermes-mock", "cron")
            events = box.pending(100)
            assert "PRIVATE" not in str(events)
            runs = [r for r in events if r["kind"] == "run"]
            assert len(runs) == 24
            groups = {}
            for row in runs:
                groups.setdefault(row["subject"], []).append(row["facts"]["status"])
            assert len(groups) == 8
            assert all(v in (["queued", "running", "completed"], ["queued", "running", "failed"]) for v in groups.values())
            client = RealClient(checkout / "cron-oc.db")
            # Lost acknowledgement retries byte-identical persisted arguments.
            while box.pending() and box.pending()[0]["kind"] != "run":
                box.deliver_one(client, REFS, "hermes-test")
            client.calls.clear()
            client.lose = True
            try:
                box.deliver_one(client, REFS, "hermes-test")
            except MCPError:
                pass
            box.deliver_one(client, REFS, "hermes-test")
            assert client.calls[0] == client.calls[1]
            while box.deliver_one(client, REFS, "hermes-test"):
                pass
            assert len({args["run_ref"] for kind, args in client.calls if kind == "run"}) == 8
            from hermes.native_reporting import replay_executions
            replay_executions()
            assert box.pending() == []
            # A committed ledger row whose outbox write failed is recovered
            # by replay, without a second execution or changed run reference.
            with patch("hermes.native_reporting.observe_execution", side_effect=OSError("fixture disk failure")):
                try:
                    ledger.create_execution("outbox-gap", source="builtin")
                except OSError:
                    pass
            gap = ledger.latest_execution("outbox-gap")
            assert gap and gap["status"] == "claimed"
            replay_executions()
            assert box.pending()[0]["subject"] == gap["id"]
            ledger.mark_execution_running(gap["id"])
            with ledger._transaction() as db:
                db.execute("UPDATE executions SET process_id='dead-owner',pid=-1 WHERE id=?", (gap["id"],))
            with patch.object(ledger, "_owner_is_live", return_value=False):
                assert ledger.recover_interrupted_executions() == 1
                assert ledger.recover_interrupted_executions() == 0
            assert [r["facts"]["status"] for r in box.pending()] == ["queued", "running", "unknown"]
            replay_executions()
            assert len(box.pending()) == 3
        print("LOCKED_DOTENV_RELOAD_CRON_LEDGER_REAL_SQL_PASS")