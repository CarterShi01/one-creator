from pathlib import Path
import subprocess
import sys
import tempfile
from unittest import TestCase, mock

import cryptography

from deployment import product_sources


def windows_permission_error(code: int) -> PermissionError:
    error = PermissionError("transient Windows directory lock")
    error.winerror = code
    return error


class PublishDirectoryTests(TestCase):
    @mock.patch.object(product_sources.time, "sleep")
    @mock.patch.object(product_sources.os, "rename")
    def test_windows_scanner_lock_is_retried(self, rename, sleep):
        rename.side_effect = [windows_permission_error(5), None]
        with mock.patch.object(product_sources, "_WINDOWS", True):
            product_sources._publish_directory(Path("scratch"), Path("absent"))
        self.assertEqual(rename.call_count, 2)
        sleep.assert_called_once_with(0.05)

    @mock.patch.object(product_sources.time, "sleep")
    @mock.patch.object(product_sources.os, "rename")
    def test_non_windows_or_non_transient_errors_fail_closed(self, rename, sleep):
        rename.side_effect = windows_permission_error(5)
        with mock.patch.object(product_sources, "_WINDOWS", False):
            with self.assertRaises(PermissionError):
                product_sources._publish_directory(Path("scratch"), Path("absent"))
        self.assertEqual(rename.call_count, 1)
        sleep.assert_not_called()

        rename.reset_mock()
        rename.side_effect = windows_permission_error(87)
        with mock.patch.object(product_sources, "_WINDOWS", True):
            with self.assertRaises(PermissionError):
                product_sources._publish_directory(Path("scratch"), Path("absent"))
        self.assertEqual(rename.call_count, 1)
        sleep.assert_not_called()


class SharingPayloadTests(TestCase):
    def test_application_payload_can_load_verified_instance_binding_without_repository_fallback(self):
        root = Path(__file__).resolve().parents[2]
        rules = product_sources.policy()
        names = (
            "deployment/__init__.py", "deployment/instance.py", "deployment/pairing.py",
            "deployment/portable.py", "deployment/timestamps.py",
        )
        with tempfile.TemporaryDirectory(prefix="oc-sharing-payload-") as directory:
            target = Path(directory).resolve()
            for name in names:
                self.assertTrue(any(product_sources.matches(name, pattern)
                                    for pattern in rules["payloads"]["oc-app"]["include"]), name)
                self.assertFalse(any(product_sources.matches(name, pattern) for pattern in rules["exclude"]), name)
                self.assertFalse(product_sources.violations(name, (root / name).read_bytes(), rules), name)
                path = target / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes((root / name).read_bytes())
            command = (
                "import sys; from pathlib import Path; "
                "root=Path(sys.argv[1]).resolve(); sys.path.insert(0,str(root)); "
                "sys.path.append(sys.argv[2]); "
                "from deployment import pairing; "
                "assert Path(pairing.__file__).resolve().is_relative_to(root); "
                "assert callable(pairing.official_binding); "
                "assert callable(pairing.sign_instance_message); "
                "assert 'deployment.native' not in sys.modules; print('isolated binding import OK')"
            )
            result = subprocess.run(
                [sys.executable, "-I", "-c", command, str(target),
                 str(Path(cryptography.__file__).resolve().parent.parent)],
                cwd=target, capture_output=True, text=True, encoding="utf-8", timeout=30, check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.strip(), "isolated binding import OK")
