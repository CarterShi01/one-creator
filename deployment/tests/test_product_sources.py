from pathlib import Path
from unittest import TestCase, mock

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
