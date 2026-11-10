"""Tests for the native runtime measurement contract."""

from __future__ import annotations

import json
import os
import tarfile
import tempfile
import unittest
from pathlib import Path

from deployment.tests import measure_bundle


class MeasureBundleTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.bundle = self.root / "bundle"
        (self.bundle / "python" / "lib").mkdir(parents=True)
        (self.bundle / "product").mkdir()
        (self.bundle / "python" / "lib" / "stdlib.py").write_bytes(b"a" * 20)
        (self.bundle / "product" / "native.so").write_bytes(b"b" * 40)
        os.symlink("native.so", self.bundle / "product" / "current.so")

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def test_storage_has_sections_totals_links_and_largest_files(self) -> None:
        result = measure_bundle.measure_storage(self.bundle)
        self.assertEqual(result["total"]["logical_bytes"], 60)
        self.assertEqual(result["total"]["file_count"], 2)
        self.assertEqual(result["total"]["symlink_count"], 1)
        self.assertEqual(result["top_level"]["python"]["logical_bytes"], 20)
        self.assertEqual(result["top_level"]["product"]["logical_bytes"], 40)
        self.assertEqual(result["largest_files"][0], {"path": "product/native.so", "bytes": 40})

    def test_archive_is_extracted_and_bad_archives_are_refused(self) -> None:
        archive = self.root / "bundle.tar.xz"
        with tarfile.open(archive, "w:xz") as package:
            package.add(self.bundle / "product", arcname="product")
        result = measure_bundle.measure_archive(archive)
        self.assertEqual(result["bytes"], archive.stat().st_size)
        self.assertGreaterEqual(result["extract_seconds"], 0)
        broken = self.root / "broken.tar.xz"
        broken.write_bytes(b"not an archive")
        with self.assertRaises(measure_bundle.MeasurementError):
            measure_bundle.measure_archive(broken)

    def test_measurement_requires_a_complete_startup_probe_contract(self) -> None:
        with self.assertRaisesRegex(measure_bundle.MeasurementError, "together"):
            measure_bundle.measurement(self.bundle, start_command=["true"])

    def test_main_writes_the_same_json_it_prints(self) -> None:
        output = self.root / "report.json"
        self.assertEqual(measure_bundle.main([
            "--bundle", str(self.bundle), "--output", str(output),
        ]), 0)
        document = json.loads(output.read_text())
        self.assertEqual(document["schema"], "contextoctopus.bundle-measurement/1")
        self.assertIsNone(document["archive"])


if __name__ == "__main__":
    unittest.main()
