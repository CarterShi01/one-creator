import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from deployment.release_host import ReleaseHostError
from deployment.server_acquisition import prepare_acquisition, render_bootstrap

ORIGIN = "https://oc.enjoyapier.cloud"
BASE = ORIGIN + "/releases/personal/1.2.3/"
RECEIPT = {
    "version": "1.2.3",
    "installer_url": BASE + "contextoctopus-installer-1.2.3",
    "installer_sha256": "a" * 64,
    "release_url": BASE + "contextoctopus-personal-1.2.3.tar.gz",
    "release_sha256": "b" * 64,
}


class ServerAcquisitionTests(unittest.TestCase):
    def test_bootstrap_is_bound_headless_glue_not_an_unsigned_runtime(self):
        script = render_bootstrap(RECEIPT, 5120, ORIGIN).decode()
        self.assertNotIn("@@", script)
        for text in [
            "sha256sum --check --status", "--target existing-server",
            "--no-open-browser", "</dev/tty", "connection|status|finish-setup",
            RECEIPT["installer_sha256"], RECEIPT["release_url"],
        ]:
            self.assertIn(text, script)
        self.assertNotIn("sudo curl", script)
        self.assertNotIn("--location", script)
        self.assertNotIn("get.docker.com", script)

    def test_unsafe_bootstrap_material_is_rejected(self):
        for field, value in [
            ("version", "1.2.3'; touch /tmp/unsafe"),
            ("installer_sha256", "not-a-digest"),
            ("installer_url", "https://private.example/installer"),
            ("release_url", RECEIPT["release_url"] + "?token=private"),
        ]:
            with self.subTest(field=field), self.assertRaises(ReleaseHostError):
                render_bootstrap({**RECEIPT, field: value}, 5120, ORIGIN)
        with self.assertRaises(ReleaseHostError):
            render_bootstrap(RECEIPT, 5120, "https://unknown.example")

    def test_preparation_runs_both_public_gates_before_creating_output(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            destination = root / "entry"
            public = {"artifacts": [{"url": RECEIPT["installer_url"], "size": 5120}]}
            with (
                patch("deployment.server_acquisition.verify_receipt", return_value=RECEIPT) as receipt,
                patch("deployment.server_acquisition.verify_publication", return_value=public) as files,
                patch("deployment.server_acquisition.verify_publication_images", return_value={"ok": True}) as images,
            ):
                catalog = prepare_acquisition(root / "receipt", root / "package", destination, origin=ORIGIN)
            receipt.assert_called_once()
            files.assert_called_once()
            images.assert_called_once()
            self.assertEqual(catalog["command"], f"curl -fsSL {ORIGIN}/install.sh | bash")
            self.assertEqual(catalog["cloud"]["status"], "coming-soon")
            script = (destination / "install.sh").read_bytes()
            self.assertEqual(hashlib.sha256(script).hexdigest(), catalog["bootstrap"]["sha256"])
            self.assertEqual(json.loads((destination / "catalog.json").read_text()), catalog)
            self.assertTrue((destination / "verification.json").is_file())

    def test_failed_public_gate_leaves_no_success_or_stale_destination(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            destination = root / "entry"
            with (
                patch("deployment.server_acquisition.verify_receipt", return_value=RECEIPT),
                patch("deployment.server_acquisition.verify_publication", side_effect=ReleaseHostError("private files")),
                patch("deployment.server_acquisition.verify_publication_images") as images,
                self.assertRaisesRegex(ReleaseHostError, "private files"),
            ):
                prepare_acquisition(root / "receipt", root / "package", destination, origin=ORIGIN)
            self.assertFalse(destination.exists())
            images.assert_not_called()

    def test_preparation_never_overwrites_an_existing_entry(self):
        with tempfile.TemporaryDirectory() as raw, self.assertRaisesRegex(ReleaseHostError, "absent"):
            prepare_acquisition(Path(raw) / "receipt", Path(raw) / "package", Path(raw), origin=ORIGIN)
