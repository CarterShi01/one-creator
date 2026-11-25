#!/usr/bin/env python3
"""Isolated P0 contract tests. No application/provider execution or live data."""

from __future__ import annotations

import ast
import contextlib
import copy
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.dont_write_bytecode = True
import preflight_oc_owned as p


class PreflightTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.document = p.load_registry()

    def setUp(self):
        # WSL may inherit a Windows TEMP. Exercise Linux fd/atime semantics on
        # Linux tmpfs/ext4 rather than a host-scanned DrvFS fixture.
        self.temporary = tempfile.TemporaryDirectory(prefix="oc-p0-fixture-", dir="/tmp")
        self.root = Path(self.temporary.name)
        self.addCleanup(self.temporary.cleanup)

    def inspect(self, *sources, root=None):
        return p.preflight(self.document, root=str(root or self.root), isolated=True, sources=sources)

    def cli(self, args):
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = p.main(args)
        return code, stdout.getvalue(), stderr.getvalue()

    def test_registry_covers_current_catalog_and_sql_declarations(self):
        tables = set()
        for ref in ("oc_app/platform/persistence/object_db.py", "oc_app/bootstrap/retired_schemas.py",
                    "oc_app/platform/messaging/sqlite_store.py",
                    "oc_app/modules/account/adapters/sql_store.py",
                    "oc_app/modules/automation/inbox/adapters/migrations.py",
                    "oc_app/modules/automation/router/adapters/sql_repository.py",
                    "oc_app/modules/automation/schedules/adapters/sql_repository.py",
                    "oc_app/modules/agent/adapters/schema.py",
                    "oc_app/modules/automation/reports/adapters/reports.py",
                    "oc_app/modules/work/adapters/objectdb_store.py",
                    "oc_app/modules/work/adapters/objectdb_leases.py"):
            text = (p.REPO / ref).read_text(encoding="utf-8")
            created = set(re.findall(r"CREATE TABLE (?:IF NOT EXISTS\s+)?(\w+)", text))
            dropped = set(re.findall(r"DROP TABLE (?:IF EXISTS\s+)?(\w+)", text))
            renamed = re.findall(r"ALTER TABLE\s+(\w+)\s+RENAME TO\s+(\w+)", text)
            tables.update((created - dropped - {source for source, _ in renamed}) |
                          {target for _, target in renamed})
        declared = {table for row in self.document["datasets"] if row["dataset_id"].startswith("sql.")
                    for table in row["schema_or_format"]}
        # Inspect declarations only: do not import business/provider modules.
        team_text = (p.REPO / "oc_app/modules/team/adapters/sql_state.py").read_text(encoding="utf-8")
        team_tree = ast.parse(team_text)
        kinds = next(node.value for node in team_tree.body if isinstance(node, ast.Assign)
                     and any(isinstance(target, ast.Name) and target.id == "KINDS"
                             for target in node.targets))
        self.assertIn("CREATE TABLE oc_team_{kind} (", team_text)
        self.assertIn("for kind in KINDS", team_text)
        team_sql = team_text
        for kind in ast.literal_eval(kinds):
            team_sql += team_text.replace("{kind}", kind)
        usage_sql = (p.REPO / "oc_app/modules/team/adapters/sql_usage.py").read_text(encoding="utf-8")
        team_created = set(re.findall(r"CREATE TABLE (\w+)\s*\(", team_sql))
        team_dropped = set(re.findall(r"DROP TABLE (?:IF EXISTS\s+)?(\w+)", team_sql))
        tables.update(team_created - team_dropped)
        tables.update(re.findall(r"CREATE TABLE (\w+)\s*\(", usage_sql))
        # retired.drop.v1 builds its DROP statements from a closed tuple rather
        # than spelling the table names in SQL. Read that source declaration
        # without importing the application module, then remove the exact five.
        automation_text = (p.REPO / "oc_app/modules/automation/router/adapters/sql_repository.py").read_text(
            encoding="utf-8"
        )
        automation_tree = ast.parse(automation_text)
        retired = next(node.value for node in automation_tree.body if isinstance(node, ast.Assign)
                       and any(isinstance(target, ast.Name) and target.id == "RETIRED_TABLES"
                               for target in node.targets))
        tables.difference_update(ast.literal_eval(retired))
        # The round-one drops (retired.drop.v2 onward) are a closed tuple too.
        retired_text = (p.REPO / "oc_app/bootstrap/retired_schemas.py").read_text(encoding="utf-8")
        drops = next(node.value for node in ast.parse(retired_text).body if isinstance(node, ast.Assign)
                     and any(isinstance(target, ast.Name) and target.id == "RETIRED_DROPS"
                             for target in node.targets))
        for _, names, *_prelude in ast.literal_eval(drops):
            tables.difference_update(names)
        self.assertEqual(declared, tables)
        # The source inventory includes retained append-only schemas, but removes
        # the tables retired.drop.v1 and later drops explicitly remove before
        # comparing it with the registry. The Storage migration ledger remains excluded.
        self.assertEqual(len(tables), 46)
        self.assertEqual(len(declared), 46)

    def test_account_registry_exposes_only_passwordless_identity_storage(self):
        account = next(row for row in self.document["datasets"] if row["dataset_id"] == "sql.account")
        self.assertEqual(set(account["schema_or_format"]), {
            "oc_account_authority", "oc_account_user", "oc_account_identity",
            "oc_account_identity_claim", "oc_account_credential", "oc_account_device",
            "oc_account_oauth_client", "oc_account_oauth_code", "oc_account_oauth_refresh",
            "oc_account_session_revocation",
        })
        self.assertEqual(account["owner"], "account")
        self.assertEqual(account["sensitivity"], "identity-metadata-and-credential-digests")
        self.assertEqual(account["backup_recipe"], "sqlite")
        self.assertEqual(account["resource_ids"], ["store:oc.object-db"])
        for access in ("readers", "writers"):
            self.assertIn("oc_app/modules/account/adapters/users.py", account[access])
            self.assertIn("oc_app/modules/account/adapters/oauth.py", account[access])

    def test_notification_owner_registration_and_whole_db_backup(self):
        row = next(row for row in self.document["datasets"] if row["dataset_id"] == "sql.notifications")
        adapter = "oc_app/modules/automation/delivery/adapters/push.py"
        for key, expected in {
            "owner": "automation", "schema_or_format": ["notification_subscription"],
            "store_ids": ["oc.object-db"], "resource_ids": ["store:oc.object-db"],
            "authority_kind": "authority", "media": "sqlite", "backup_recipe": "sqlite",
            "sensitivity": "secret", "evidence_refs": ["app"],
            "readers": [adapter], "writers": [adapter], "migration_batch": "notification.v1",
        }.items():
            with self.subTest(field=key):
                self.assertEqual(row[key], expected)
        # Static wiring checks: never import push/pywebpush, call bootstrap,
        # instantiate repositories, connect to SQLite or inspect live data.
        bootstrap = ast.parse((p.REPO / "oc_app/bootstrap/storage.py").read_text(encoding="utf-8"))
        registration = next(node for node in bootstrap.body if isinstance(node, ast.FunctionDef)
                            and node.name == "registered_schemas")
        self.assertTrue(any(isinstance(node, ast.ImportFrom)
                            and node.module == "oc_app.modules.automation.delivery.adapters"
                            and any(alias.name == "schema_contributions" and alias.asname == "notification_schemas"
                                    for alias in node.names) for node in registration.body))
        returned = next(node.value for node in registration.body if isinstance(node, ast.Return))
        self.assertTrue(any(isinstance(node, ast.Starred) and isinstance(node.value, ast.Call)
                            and isinstance(node.value.func, ast.Name)
                            and node.value.func.id == "notification_schemas" for node in returned.elts))
        exports = ast.parse((p.REPO / "oc_app/modules/automation/delivery/adapters/__init__.py").read_text(encoding="utf-8"))
        self.assertTrue(any(isinstance(node, ast.ImportFrom) and node.module == "push" and node.level == 1
                            and any(alias.name == "schema_contributions" and alias.asname is None
                                    for alias in node.names) for node in exports.body))
        source = ast.parse((p.REPO / adapter).read_text(encoding="utf-8"))
        contribution = next(node for node in source.body if isinstance(node, ast.FunctionDef)
                            and node.name == "schema_contributions")
        migrations = [node for node in ast.walk(contribution) if isinstance(node, ast.Call)
                      and isinstance(node.func, ast.Name) and node.func.id == "Migration"]
        self.assertEqual(len(migrations), 1)
        # The ledger owner stays the migration's own byte-identical "notification";
        # the registry names the business module that owns the table (Automation).
        self.assertEqual([ast.literal_eval(arg) for arg in migrations[0].args[:3]],
                         [row["migration_batch"], "notification", 1])
        self.assertEqual(migrations[0].args[3].id, "NOTIFICATION_SCHEMA_SQL")

    def test_duplicate_dataset_rejected(self):
        document = copy.deepcopy(self.document)
        document["datasets"].append(copy.deepcopy(document["datasets"][0]))
        with self.assertRaisesRegex(p.Invalid, "duplicate_dataset"):
            p.validate_registry(document)

    def test_only_explicit_json_recipe_references_allowed(self):
        p.source_reference("storage/storage-ops/recovery.json")
        p.source_reference("storage/providers/openviking/recovery.json")
        p.source_reference("storage/providers/openviking/recovery.py")
        for ref in ("storage/core/oc-owned-resources.json", "oc_app/providers/private.json",
                    "oc_app/modules/notebook/operations/recovery.json"):
            with self.assertRaises(p.Invalid):
                p.source_reference(ref)

    def test_invalid_references_and_missing_catalog_coverage(self):
        mutations = [
            lambda d: d["datasets"][0].update(store_ids=["missing"]),
            lambda d: d["datasets"][0].update(resource_ids=["store:platform.users"]),
            lambda d: d["datasets"][0].update(backup_recipe="missing"),
            lambda d: d["datasets"][0].update(retirement_gate="missing"),
            lambda d: d["datasets"][0].update(evidence_refs=["missing"]),
            lambda d: d["evidence_groups"]["app"].update(unit_refs=["missing"]),
            lambda d: d.update(datasets=[row for row in d["datasets"] if row["dataset_id"] != "cache.local"]),
            lambda d: d["datasets"][0].update(physical_path="not-allowed"),
            lambda d: d["datasets"][0].update(size=0),
            lambda d: d["datasets"][0].update(readers=["oc_app/missing.py"]),
        ]
        for mutate in mutations:
            with self.subTest(mutation=mutations.index(mutate)):
                document = copy.deepcopy(self.document)
                mutate(document)
                with self.assertRaises((p.Invalid, OSError)):
                    p.validate_registry(document)

    def test_provider_reference_rejected(self):
        document = copy.deepcopy(self.document)
        document["datasets"][0]["store_ids"] = ["provider.hermes.home"]
        with self.assertRaisesRegex(p.Invalid, "excluded_store"):
            p.validate_registry(document)

    def test_only_public_oc_owned_provider_operation_references_allowed(self):
        for ref in p.PROVIDER_SOURCE_REFS:
            p.source_reference(ref)
        for ref in ("storage/providers/openviking/store.py", "storage/providers/openviking/config.example.json",
                    "oc_app/providers/private.py"):
            with self.assertRaises(p.Invalid):
                p.source_reference(ref)
        with self.assertRaises(p.Invalid):
            p.source_bindings(self.document, ["store:desk.files=providers/openviking/home"])

    def test_no_default_root_or_environment_lookup(self):
        poison = {"OC_STORAGE_ROOT": str(self.root / "secret-live"),
                  "OC_PLATFORM_ROOT": "SECRET-VALUE", "OC_NOTEBOOK_DIR": "SECRET-VALUE"}
        with patch.dict(os.environ, poison), patch.object(p, "isolated_root", side_effect=AssertionError):
            result = p.preflight(self.document)
        self.assertEqual(result["mode"], "declarations-only")
        self.assertIsNone(result["selected_source_union"])
        self.assertNotIn("SECRET-VALUE", json.dumps(result))
        self.assertEqual(list(self.root.iterdir()), [])

    def test_root_without_source_never_opened_or_created(self):
        root = self.root / "absent"
        with patch.object(p, "isolated_root", side_effect=AssertionError):
            result = p.preflight(self.document, root=str(root), isolated=True)
        self.assertEqual(result["root_status"], "declared_not_inspected")
        self.assertFalse(root.exists())

    def test_missing_root_blocked_not_created(self):
        root = self.root / "missing" / "nested"
        result = self.inspect("store:oc.object-db=db", root=root)
        self.assertEqual(result["root_status"], "missing_root")
        self.assertFalse(root.parent.exists())
        self.assertIsNone(result["selected_source_union"])

    def test_missing_source_not_empty_success(self):
        result = self.inspect("store:oc.object-db=missing")
        row = result["resources"]["store:oc.object-db"]
        self.assertEqual(row["reason"], "missing_source")
        self.assertIsNone(row["size"])
        self.assertFalse((self.root / "missing").exists())

    def test_source_requires_explicit_isolation(self):
        for options in ({}, {"root": str(self.root)}, {"isolated": True}):
            with self.assertRaisesRegex(p.Invalid, "isolated_root_required"):
                p.preflight(self.document, sources=["store:oc.object-db=db"], **options)

    def test_no_content_db_network_or_write_operations(self):
        payload = self.root / "db"
        payload.write_bytes(b"not-even-a-sqlite-database SECRET-DIGEST")
        before = payload.stat()
        original_open = os.open

        def directories_only(path, flags, *args, **kwargs):
            self.assertTrue(flags & os.O_DIRECTORY)
            self.assertFalse(flags & (os.O_CREAT | os.O_WRONLY | os.O_RDWR | os.O_TRUNC))
            return original_open(path, flags, *args, **kwargs)

        with contextlib.ExitStack() as stack:
            for target in ("builtins.open", "io.open", "sqlite3.connect", "socket.socket",
                           "subprocess.run", "os.mkdir", "os.remove", "os.unlink", "os.replace",
                           "storage.activation.activate_scope"):
                stack.enter_context(patch(target, side_effect=AssertionError(target)))
            stack.enter_context(patch("os.open", side_effect=directories_only))
            result = self.inspect("store:oc.object-db=db")
        self.assertEqual(result["selected_source_union"]["logical_bytes"], before.st_size)
        self.assertIsNone(result["selected_source_union"]["row_count"])
        self.assertEqual(payload.stat().st_mtime_ns, before.st_mtime_ns)
        # Metadata reads can update filesystem access times. The contract is
        # no content open/write, not suppressing kernel/host atime accounting.
        self.assertEqual(payload.read_bytes(), b"not-even-a-sqlite-database SECRET-DIGEST")
        self.assertNotIn("SECRET-DIGEST", json.dumps(result))
        self.assertEqual(sorted(x.name for x in self.root.iterdir()), ["db"])

    def test_shared_db_many_datasets_counted_once(self):
        (self.root / "db").write_bytes(b"x" * 19)
        result = self.inspect("store:oc.object-db=db", "store:oc.object-db=db")
        self.assertEqual(result["selected_source_union"]["logical_bytes"], 19)
        self.assertEqual(result["selected_source_union"]["files"], 1)
        self.assertGreater(sum("store:oc.object-db" in row["resource_ids"] for row in result["datasets"]), 10)

    def test_parent_child_and_hardlink_multiple_stores_deduplicated(self):
        tree = self.root / "tree"
        tree.mkdir()
        (tree / "first").write_bytes(b"A" * 7)
        (tree / "second").write_bytes(b"B" * 11)
        (tree / "empty-directory").mkdir()
        os.link(tree / "first", self.root / "alias")
        result = self.inspect("store:storage.repository=tree", "store:platform.users=tree/first",
                              "store:platform.credentials=alias")
        self.assertEqual(result["selected_source_union"]["logical_bytes"], 18)
        self.assertEqual(result["selected_source_union"]["files"], 2)
        self.assertEqual(result["selected_source_union"]["directories"], 2)
        self.assertEqual(result["resources"]["store:platform.users"]["size"]["logical_bytes"], 7)

    def test_equal_content_different_files_are_not_deduplicated(self):
        (self.root / "one").write_bytes(b"same")
        (self.root / "two").write_bytes(b"same")
        result = self.inspect("store:platform.users=one", "store:platform.credentials=two")
        self.assertEqual(result["selected_source_union"]["logical_bytes"], 8)
        self.assertEqual(result["selected_source_union"]["files"], 2)

    def test_conflicting_bindings_rejected_not_silently_overwritten(self):
        with self.assertRaisesRegex(p.Invalid, "binding_conflict"):
            self.inspect("store:oc.object-db=one", "store:oc.object-db=two")

    def test_traversal_absolute_backslash_and_reserved_source_rejected(self):
        for relative in ("../secret", "a/../secret", "/tmp/secret", "a\\secret", "a//b", ".",
                         "a/./b", "C:/secret", ".oc-storage-internal", "a\x00b"):
            with self.subTest(relative=repr(relative)), self.assertRaises(p.Invalid):
                self.inspect("store:oc.object-db=" + relative)

    def test_symlink_root_and_ancestor_are_rejected(self):
        real = self.root / "real"
        real.mkdir()
        (real / "child").mkdir()
        (self.root / "link").symlink_to(real, target_is_directory=True)
        for root in (self.root / "link", self.root / "link" / "child"):
            result = self.inspect("store:oc.object-db=db", root=root)
            self.assertEqual(result["root_status"], "unsafe_root")

    def test_leaf_and_nested_symlinks_never_followed(self):
        (self.root / "target").write_text("SENSITIVE-TARGET")
        tree = self.root / "tree"
        tree.mkdir()
        (tree / "link").symlink_to(self.root / "target")
        for source in ("tree/link", "tree"):
            result = self.inspect("store:desk.files=" + source)
            self.assertEqual(result["resources"]["store:desk.files"]["reason"], "symlink_forbidden")
            self.assertIsNone(result["selected_source_union"])

    def test_symlink_swap_between_stat_and_open_cannot_escape(self):
        tree = self.root / "tree"
        tree.mkdir()
        outside = self.root / "unselected"
        outside.mkdir()
        original_open = os.open

        def swap(path, flags, *args, **kwargs):
            if path == "tree":
                tree.rename(self.root / "moved")
                tree.symlink_to(outside, target_is_directory=True)
            return original_open(path, flags, *args, **kwargs)

        with patch("os.open", side_effect=swap):
            result = self.inspect("store:desk.files=tree")
        self.assertEqual(result["resources"]["store:desk.files"]["status"], "blocked")

    def test_special_files_are_blocked_without_open(self):
        os.mkfifo(self.root / "fifo")
        result = self.inspect("store:desk.files=fifo")
        self.assertEqual(result["resources"]["store:desk.files"]["reason"], "special_file_forbidden")

    def test_entry_budget_and_unsupported_platform_fail_closed(self):
        (self.root / "x").write_bytes(b"x")
        with p.isolated_root(str(self.root)) as fd:
            with self.assertRaisesRegex(p.Invalid, "metadata_limit"):
                p.inspect_source(fd, "x", max_entries=0)
        with patch.object(p.os, "name", "nt"):
            result = self.inspect("store:desk.files=x")
        self.assertEqual(result["root_status"], "unsupported_safe_metadata_platform")

    def test_provider_and_secret_sources_forbidden(self):
        for source in ("provider.hermes.home=x", "store:provider.hermes.home=x",
                       "store:oc.object-db=providers/private", "external:account-session-secret=x"):
            with self.assertRaises(p.Invalid):
                self.inspect(source)
        (self.root / "tree" / "providers").mkdir(parents=True)
        result = self.inspect("store:storage.repository=tree")
        self.assertEqual(result["resources"]["store:storage.repository"]["reason"], "excluded_source")

    def test_permission_failure_is_redacted_and_union_unknown(self):
        (self.root / "x").write_bytes(b"x")
        with patch.object(p, "inspect_source", side_effect=PermissionError(13, "SECRET-PATH")):
            result = self.inspect("store:desk.files=x")
        self.assertEqual(result["resources"]["store:desk.files"]["reason"], "metadata_permission_denied")
        self.assertIsNone(result["selected_source_union"])
        self.assertNotIn("SECRET-PATH", json.dumps(result))

    def test_cross_device_metadata_is_blocked(self):
        (self.root / "x").write_bytes(b"x")
        original_stat = p.os.stat

        def different_device(*args, **kwargs):
            value = original_stat(*args, **kwargs)
            if args[0] == "x" and "dir_fd" in kwargs:
                from types import SimpleNamespace
                return SimpleNamespace(st_dev=value.st_dev + 1)
            return value

        with patch.object(p.os, "stat", side_effect=different_device):
            result = self.inspect("store:desk.files=x")
        self.assertEqual(result["resources"]["store:desk.files"]["reason"], "mount_boundary")

    def test_changed_alias_does_not_publish_misleading_union(self):
        first = {(1, 2): (5, 100, 100)}
        second = {(1, 2): (9, 200, 200)}
        with patch.object(p, "inspect_source", side_effect=[(first, set()), (second, set())]):
            result = self.inspect("store:platform.users=one", "store:platform.credentials=two")
        self.assertIsNone(result["selected_source_union"])
        self.assertTrue(any(row["reason"] == "source_changed" for row in result["resources"].values()))

    def test_default_and_measured_results_never_pass_production_gate(self):
        (self.root / "empty").mkdir()
        for result in (p.preflight(self.document), self.inspect("store:desk.files=empty")):
            self.assertEqual(result["production_gate"], "blocked")
            self.assertEqual(result["p0_exit_gate"], "blocked")
            unknown = next(row for row in result["datasets"] if row["dataset_id"] == "sql.legacy-direction")
            self.assertIn("source_writer_unknown", unknown["blockers"])
            self.assertIn("recovery_destination_unverified", unknown["blockers"])

    def test_cli_exit_status_and_no_secret_path_or_exception_leak(self):
        secret_name = "PRIVATE-TOKEN-FILENAME"
        (self.root / secret_name).write_text("PRIVATE-PAYLOAD")
        code, output, errors = self.cli(["--root", str(self.root), "--isolated", "--source",
                                         "store:oc.object-db=" + secret_name])
        self.assertEqual(code, 2)
        self.assertEqual(errors, "")
        for forbidden in (str(self.root), secret_name, "PRIVATE-PAYLOAD"):
            self.assertNotIn(forbidden, output)
        self.assertEqual(json.loads(output)["side_effects"], "disabled")
        for args in (["--source", "UNKNOWN-SECRET=x"], ["--bad-SECRET-ARG"],
                     ["--root", "/SECRET-NONEXISTENT", "--source", "bad=x"]):
            code, output, errors = self.cli(args)
            self.assertEqual(code, 1)
            self.assertNotIn("SECRET", output + errors)

    def test_side_effect_flags_are_not_accepted(self):
        for flag in ("--apply", "--restore", "--backup", "--sweep", "--repair", "--env-file", "--execute"):
            with self.subTest(flag=flag):
                code, output, _ = self.cli([flag])
                self.assertEqual(code, 1)
                self.assertEqual(json.loads(output)["production_gate"], "blocked")

    def test_cold_cli_audit_disallows_writes_db_network_and_data_reads(self):
        # Guard installed BEFORE import, not just around the already-loaded API.
        script = r'''
import sys, os, runpy
from pathlib import Path
repo = Path(sys.argv[1])
fixture = Path(sys.argv[2])
allowed = [Path(sys.prefix), Path(sys.base_prefix), repo / 'storage']
unit_file = repo / 'ops/environments/core.yaml'
for name in ('OC_STORAGE_ROOT', 'OC_PLATFORM_ROOT', 'OC_NOTEBOOK_DIR'):
    os.environ[name] = str(fixture / 'POISON-LIVE-ROOT')
def audit(event, args):
    if event in {'sqlite3.connect', 'socket.connect', 'socket.bind', 'subprocess.Popen',
                 'os.system', 'os.mkdir', 'os.remove', 'os.rename', 'os.rmdir'}:
        raise AssertionError('side effect forbidden')
    if event == 'open':
        name, mode, flags = args
        if flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC):
            raise AssertionError('write forbidden')
        if not isinstance(name, int):
            path = Path(name).absolute()
            if path != unit_file and not any(path.is_relative_to(base) for base in allowed):
                raise AssertionError('non-declaration read forbidden')
    if event == 'os.scandir':
        name = args[0]
        # jsonschema loads its packaged schemas by listing site-packages;
        # this is declaration/dependency I/O, not a runtime data scan.
        if isinstance(name, int) or not Path(name).absolute().is_relative_to(Path(sys.prefix)):
            raise AssertionError('default data scan forbidden')
sys.addaudithook(audit)
sys.argv = [str(repo / 'storage/storage-ops/preflight_oc_owned.py')]
runpy.run_path(sys.argv[0], run_name='__main__')
'''
        result = subprocess.run([sys.executable, "-B", "-c", script, str(p.REPO), str(self.root)],
                                capture_output=True, text=True, cwd=self.root)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(json.loads(result.stdout)["mode"], "declarations-only")
        self.assertNotIn("POISON-LIVE-ROOT", result.stdout)
        self.assertEqual(list(self.root.iterdir()), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
