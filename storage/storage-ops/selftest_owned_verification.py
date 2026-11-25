#!/usr/bin/env python3
"""Source-lock and complete, non-nested acceptance manifest red tests."""
from pathlib import Path
import contextlib
import io
import json
import tempfile
import unittest
from unittest.mock import patch

import verify_owned_storage as runner


class VerificationTests(unittest.TestCase):
    def test_full_manifest_retains_old_suites_without_nested_batches(self):
        cases = runner.cases()
        # Project Resource now owns the former Desk/Context content paths. The
        # one-time Project Tree cutover and its check left with the retired
        # command; the remaining product file boundaries stay explicit here.
        self.assertEqual(runner.FILE_CHECKS, (
            "check_project_resources", "check_work_context", "check_platform_boundaries",
        ))
        self.assertEqual(len([v for v in cases.values() if "file-business" in v]), 3)
        # Team usage collection and suggestion writers were retired in D10.
        # Keep the remaining business contracts and the storage selftest exact.
        self.assertEqual(runner.TEAM_CHECKS, (
            "check_team_drafts", "check_team_learning", "check_team_domain",
            "check_team_assignment", "check_team_selectors", "check_operational_hosts",
            "check_product_topology",
        ))
        self.assertEqual(len([v for v in cases.values() if "TeamUsage" in v]), 8)
        # The retired Project Tree command and obsolete usage/suggestion suites
        # left the flat manifest; current SQL/storage coverage must not shrink.
        self.assertGreaterEqual(len([v for v in cases.values() if "SQL/storage" in v]), 44)
        for name in runner.CONTENT_CHECKS:
            self.assertIn("OpenViking/content", cases[("-m", name)])
        for test in ("selftest_final_sql_review", "selftest_final_files_review", "selftest_files",
                     "selftest_backup_snapshot", "selftest_doctor", "selftest_tree_inventory",
                     "selftest_desk_contract"):
            self.assertIn((f"storage/storage-ops/{test}.py",), cases)
        for test in ("selftest_desk", "selftest_desk_metadata", "selftest_migrate_context_storage"):
            self.assertNotIn((f"storage/storage-ops/{test}.py",), cases)
        for test in ("selftest_recovery", "selftest_final_recovery_review", "selftest_openviking_recovery_dispatch"):
            self.assertIn((f"ops/tests/{test}.py",), cases)
        self.assertEqual(cases[('ops/tests/ssh_loopback.py',)], ['Ops/SSH loopback'])
        self.assertFalse(any("_batch.py" in arg for case in cases for arg in case))

    def test_source_drift_added_removed_changed_and_reverted(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as tmp:
            root = Path(tmp)
            (root / "storage").mkdir()
            p = root / "storage/new.py"
            p.write_text("x=1\n")
            initial = runner.snapshot(root)
            p.write_text("x=2\n")
            self.assertNotEqual(initial, runner.snapshot(root))
            p.write_text("x=1\n")
            self.assertNotEqual(initial, runner.snapshot(root))
            p.unlink()
            self.assertNotEqual(initial, runner.snapshot(root))
            (root / 'ops/recovery').mkdir(parents=True)
            (root / 'ops/tests').mkdir()
            for name in ('ops/recovery/ssh_client.py', 'ops/recovery/transport.py',
                         'ops/tests/ssh_fixture.py', 'ops/tests/selftest_remote_git.py', 'ops/tests/ssh_loopback.py'):
                (root / name).write_text('x=1\n')
                self.assertIn(name, runner.snapshot(root))
            provider = root / 'storage/providers/openviking'
            provider.mkdir(parents=True)
            (provider / 'recovery.py').write_text('x=1\n')
            self.assertIn('storage/providers/openviking/recovery.py', runner.snapshot(root))

    def test_snapshot_does_not_open_private_or_provider_inputs(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as tmp:
            root = Path(tmp)
            for name in ("oc_app/.env", "oc_app/live.db", "oc_app/providers/vendor/private.py",
                         ".claude/secret.py", "team/user.py"):
                p = root / name
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text("private")
            with patch.object(Path, "read_bytes", side_effect=AssertionError("private file opened")):
                self.assertEqual(runner.snapshot(root), {})

    def test_clean_environment_never_inherits_tokens_or_proxy(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as tmp:
            with patch.dict(runner.os.environ, {"OC_TOKEN": "fake", "HTTPS_PROXY": "fake", "HERMES_HOME": "fake"}):
                env = runner.isolated_environment(Path(tmp), Path(tmp))
            self.assertNotIn("fake", env.values())
            self.assertEqual(env["GIT_ALLOW_PROTOCOL"], "file")

    def test_real_child_source_mutation_invalidates_whole_run(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as tmp:
            root = Path(tmp)
            (root / "storage").mkdir()
            source = root / "storage/example.py"
            source.write_text("x=1\n")
            logs = root / "logs"
            logs.mkdir()
            take_snapshot = runner.snapshot
            make_temp = tempfile.mkdtemp
            script = f"from pathlib import Path; Path({str(source)!r}).write_text('x=2\\n')"
            with (patch.object(runner, "cases", return_value={("-c", script): ["mutation-fixture"]}),
                  patch.object(runner, "snapshot", side_effect=lambda: take_snapshot(root)),
                  patch.object(runner.tempfile, "mkdtemp", side_effect=lambda *a, **kw:
                               str(logs) if kw.get("prefix") == "oc-owned-acceptance-" else make_temp(*a, **kw)),
                  contextlib.redirect_stdout(io.StringIO())):
                self.assertEqual(runner.main(["--tier", "quick"]), 1)
            result = json.loads((logs / "summary.json").read_text())
            self.assertEqual(result["status"], "invalid")
            self.assertEqual(result["passed"], 1)
            self.assertEqual(result["changed"], ["storage/example.py"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
