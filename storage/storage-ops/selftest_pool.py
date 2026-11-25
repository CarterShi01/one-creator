#!/usr/bin/env python3
"""Connection reuse contracts of SQLiteFactory. Only disposable /tmp data."""

from __future__ import annotations

import os
from pathlib import Path
import shutil
import sys
import tempfile
import threading
import unittest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from storage.migrations import Migration, MigrationRegistry, migrate
from storage.relational import SQLiteFactory


def registry(*extra: Migration) -> MigrationRegistry:
    return MigrationRegistry((
        Migration("pool.items", "pool", 1, "CREATE TABLE pool_item (id INTEGER PRIMARY KEY, name TEXT)"),
        *extra,
    ))


class PoolTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="oc-pool-", dir="/tmp")
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "oc.db"
        migrate(SQLiteFactory(self.path, registry()), initialize=True)
        self.factory = SQLiteFactory(self.path, registry())
        self.addCleanup(self.factory.close_pooled)
        self.opened = 0
        connect = self.factory.connect

        def counting(*, readonly=False):
            self.opened += 1
            return connect(readonly=readonly)
        self.factory.connect = counting

    def read(self):
        with self.factory.read() as connection:
            connection.execute("SELECT count(*) FROM pool_item").fetchone()
            return connection

    def test_reads_and_writes_reuse_one_handle_per_thread(self):
        first, second = self.read(), self.read()
        self.assertIs(first, second)
        for name in ("a", "b"):
            with self.factory.transaction() as connection:
                connection.execute("INSERT INTO pool_item(name) VALUES (?)", (name,))
        self.assertEqual(self.opened, 2)  # one reader, one writer
        with self.factory.read() as connection:
            self.assertEqual(connection.execute("SELECT count(*) FROM pool_item").fetchone()[0], 2)

    def test_threads_never_share_a_handle(self):
        mine = self.read()
        seen = []
        thread = threading.Thread(target=lambda: seen.append(self.read()))
        thread.start()
        thread.join()
        self.assertIsNot(seen[0], mine)

    def test_failed_lease_and_open_transaction_drop_the_handle(self):
        first = self.read()
        with self.assertRaises(RuntimeError):
            with self.factory.read():
                raise RuntimeError("caller failure")
        self.assertIsNot(self.read(), first)
        held = self.read()
        with self.factory.read() as connection:
            connection.execute("BEGIN")
        self.assertIsNot(self.read(), held)
        with self.assertRaises(RuntimeError):
            with self.factory.transaction() as connection:
                connection.execute("INSERT INTO pool_item(name) VALUES ('rolled back')")
                raise RuntimeError("caller failure")
        with self.factory.read() as connection:
            self.assertEqual(connection.execute("SELECT count(*) FROM pool_item").fetchone()[0], 0)

    def test_schema_change_reopens_with_the_full_ledger_check(self):
        first = self.read()
        upgraded = registry(Migration("pool.extra", "pool", 2, "CREATE TABLE pool_extra (id INTEGER)"))
        migrate(SQLiteFactory(self.path, upgraded))
        # The old runtime's next read must see the newer ledger and refuse it,
        # exactly as a freshly opened handle would.
        with self.assertRaisesRegex(Exception, "unknown migration"):
            self.read()
        self.assertGreater(self.opened, 1)
        del first

    def test_replaced_file_is_reopened(self):
        first = self.read()
        copy = self.path.with_name("copy.db")
        shutil.copyfile(self.path, copy)
        os.replace(copy, self.path)
        self.assertIsNot(self.read(), first)

    def test_close_pooled_releases_every_idle_handle(self):
        first = self.read()
        with self.factory.transaction():
            pass
        self.factory.close_pooled()
        self.assertIsNot(self.read(), first)


if __name__ == "__main__":
    unittest.main(verbosity=2)
