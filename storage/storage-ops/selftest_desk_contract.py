"""Desk public errors/references remain backend-independent and I/O-free."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import storage
from storage import desk_contract as contract
from storage.model import StorageLocationError


class DeskContractTests(unittest.TestCase):
    def test_public_exports_and_error_identity(self):
        self.assertFalse(hasattr(storage, "Desk"))
        self.assertFalse(hasattr(contract, "Desk"))
        for name in ("DeskError", "DeskNotFound", "DeskConflict", "DeskQuotaExceeded",
                     "DeskTypeError", "DeskAuditError", "desk_ref", "parse_desk_ref"):
            self.assertIs(getattr(storage, name), getattr(contract, name))
        self.assertIsInstance(contract.DeskNotFound(), FileNotFoundError)
        self.assertTrue(contract.DeskAuditError.committed)

    def test_references_are_pure_and_roundtrip(self):
        with patch("os.open", side_effect=AssertionError("contract file I/O")):
            for path in ("", "资料/图 1.png", "notes/100%.md"):
                self.assertEqual(contract.parse_desk_ref(contract.desk_ref("founder", path)),
                                 ("founder", path))

    def test_unsafe_references_rejected(self):
        for ref in ("file://founder/a", "desk:///a", "desk://founder/a?b", "desk://founder/a#b",
                    "desk://founder/a%2fb", "desk://founder/a%5cb", "desk://founder/../x",
                    "desk://founder/.oc-storage/trash"):
            with self.subTest(ref=ref), self.assertRaises((ValueError, StorageLocationError)):
                contract.parse_desk_ref(ref)


if __name__ == "__main__":
    unittest.main(verbosity=2)