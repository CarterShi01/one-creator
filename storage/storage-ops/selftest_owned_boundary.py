#!/usr/bin/env python3
"""Mutation contracts for the OC boundary, not a frozen-source pass fixture."""
import json
from pathlib import Path
import tempfile
import unittest

import check_owned_boundary as gate


class BoundaryTests(unittest.TestCase):
    def rules(self, text, path="oc_app/modules/new_owner/repository.py"):
        return {f["rule"] for f in gate.scan_text(path, text)}

    def test_new_driver_aliases(self):
        for text in ("import sqlite3 as sql\nsql.connect('bad.db')",
                     "from sqlite3 import connect as c\nc('bad.db')",
                     "from sqlite3 import dbapi2 as db\ndb.connect('bad.db')"):
            with self.subTest(text=text):
                self.assertIn("sqlite-connect", self.rules(text))

    def test_new_runtime_ddl_pragma_and_indirect_constant(self):
        for sql in ("CREATE TABLE x(id)", "pragma journal_mode=WAL", "ALTER TABLE x ADD y", "DROP INDEX x"):
            for text in (f"db.execute({sql!r})", f"SQL={sql!r}\ndb.executescript(SQL)"):
                with self.subTest(text=text):
                    self.assertIn("runtime-sql-mechanics", self.rules(text))

    def test_schema_declaration_and_business_payload_not_violations(self):
        self.assertEqual(self.rules("SQL='CREATE TABLE x(id)'\nimport json\npayload=json.dumps({'body':'native proposal'})\ndb.execute('INSERT INTO x VALUES(?)', (payload,))"), set())

    def test_new_ambient_root_and_json_writer(self):
        for text in ("import os\np=os.environ['OC_STORAGE_ROOT'] + '/state.json'",
                     "from os import getenv as g\np=g('OC_STORAGE_ROOT')"):
            self.assertIn("ambient-storage-root", self.rules(text))
        for text in ("import json\njson.dump({}, stream)", "p.write_text(payload)",
                     "open(p, 'a').write(payload)", "p.open(mode='wb')"):
            self.assertIn("raw-file-write", self.rules(text))

    def test_reverse_import_relative_dynamic_and_direct(self):
        for text in ("from oc_app.bootstrap import storage", "import hands.adapters.catalog",
                     "import importlib\nimportlib.import_module('oc_app.bootstrap.storage')"):
            self.assertIn("storage-reverse-import", self.rules(text, "storage/new_backend.py"))

    def test_legacy_mechanics_import_and_alias(self):
        for text in ("from oc_app.platform.persistence.object_db import connect",
                     "from ..persistence.atomic_file import write_text",
                     "import oc_app.platform.persistence.object_db as old\nold.connect()"):
            self.assertIn("legacy-mechanics", self.rules(text, "oc_app/platform/messaging/new.py"))

    def test_exception_does_not_allow_added_call_or_new_function(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as tmp:
            root = Path(tmp)
            p = root / "storage/backend.py"
            p.parent.mkdir()
            original = "import sqlite3\ndef approved():\n    sqlite3.connect(':memory:')\n"
            finding = gate.scan_text("storage/backend.py", original)[0]
            policy = root / "policy.json"
            policy.write_text(json.dumps({"exceptions": [{**finding, "expressions": [finding["expression"]], "owner": "test", "reason": "isolated memory", "count": 1}]}))
            p.write_text(original)
            self.assertTrue(gate.check(root, policy)["ok"])
            for addition in ("    sqlite3.connect('production.db')\n", "    sqlite3.connect(':memory:')\n",
                             "def new():\n    sqlite3.connect(':memory:')\n"):
                p.write_text(original + addition)
                self.assertFalse(gate.check(root, policy)["ok"])
            p.write_text("pass\n")
            self.assertFalse(gate.check(root, policy)["ok"])

    def test_provider_not_scanned_but_new_owner_is(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as tmp:
            root = Path(tmp)
            for name in ("oc_app/providers/vendor/secret.py", "oc_app/modules/new_owner/repository.py"):
                p = root / name
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text("not valid Python")
            self.assertEqual([p.relative_to(root).as_posix() for p in gate.source_paths(root)],
                             ["oc_app/modules/new_owner/repository.py"])

    def test_current_production_boundary(self):
        report = gate.check()
        self.assertTrue(report["ok"], report)


if __name__ == "__main__":
    unittest.main(verbosity=2)