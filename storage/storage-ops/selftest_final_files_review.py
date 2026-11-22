"""P5 real local File/Usage contracts, including unprivileged bind-RO reads."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from storage.files import FileStore, FileLockUnavailable, FileDurabilityError
from storage.adapters.filesystem import DirectoryBoundary


def mount_read(root):
    subprocess.run(['mount', '--bind', root, root], check=True, capture_output=True)
    subprocess.run(['mount', '-o', 'remount,bind,ro', root], check=True, capture_output=True)
    files = FileStore(root)
    assert files.read('body.md')['data'] == b'body'
    try:
        files.write('forbidden', b'x')
    except OSError:
        pass
    else:
        raise AssertionError('mount writable')
    print('READONLY PASS')


class FilesReview(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='oc-p5-files-', dir='/tmp')
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def test_absent_and_initialized_empty_context_without_read_writes(self):
        from oc_app.platform.context_storage import ContextTree
        root = self.root / 'new'
        tree = ContextTree(root, ref_prefix='context://test')
        self.assertEqual(tree.list()['entries'], [])
        self.assertFalse(root.exists())
        with self.assertRaises(FileNotFoundError):
            tree.read('missing.md')
        root.mkdir()
        with self.assertRaises(FileLockUnavailable):
            tree.list()
        self.assertEqual(list(root.iterdir()), [])
        FileStore(root).initialize()
        before = sorted(str(p) for p in root.rglob('*'))
        with patch('os.mkdir', side_effect=AssertionError('read mkdir')):
            self.assertEqual(tree.list()['entries'], [])
            with self.assertRaises(FileNotFoundError):
                tree.read('missing.md')
        self.assertEqual(before, sorted(str(p) for p in root.rglob('*')))
        tree.write('body.md', 'body')
        self.assertEqual(tree.read('body.md')['content'], 'body')

    def test_real_chmod_and_bind_readonly_files(self):
        self.assertNotEqual(os.geteuid(), 0)
        files = FileStore(self.root)
        files.write('body.md', b'body')
        lock = self.root / '.oc-storage/write.lock'
        inode = lock.stat().st_ino
        lock.chmod(0o400)
        (self.root / '.oc-storage').chmod(0o500)
        self.root.chmod(0o500)
        try:
            self.assertEqual(files.read('body.md')['data'], b'body')
            with self.assertRaises(PermissionError):
                files.write('other', b'x')
            probe = subprocess.run(['unshare', '--user', '--map-root-user', '--mount', 'true'],
                                   capture_output=True, text=True)
            if probe.returncode:
                self.skipTest('unshare unavailable: production mount gate remains BLOCKED')
            result = subprocess.run(['unshare', '--user', '--map-root-user', '--mount',
                sys.executable, '-B', str(Path(__file__).resolve()), '--mount-read', str(self.root)],
                capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(lock.stat().st_ino, inode)
        finally:
            self.root.chmod(0o700)
            (self.root / '.oc-storage').chmod(0o700)
            lock.chmod(0o600)
        lock.unlink()
        with self.assertRaises(FileLockUnavailable):
            files.read('body.md')
        self.assertFalse(lock.exists())

    def test_move_committed_receipt_identifies_both_names(self):
        files = FileStore(self.root); files.write('a', b'body')
        with patch.object(DirectoryBoundary, 'fsync_dir', side_effect=OSError('fsync')):
            with self.assertRaises(FileDurabilityError) as caught:
                files.move('a', 'b')
        receipt = caught.exception.reconciliation
        self.assertTrue(caught.exception.committed)
        self.assertEqual(receipt['source'], 'a'); self.assertEqual(receipt['target'], 'b')
        self.assertEqual(files.read('a')['data'], files.read('b')['data'])
        self.assertEqual((self.root / 'a').stat().st_ino, receipt['source_identity'][1])
        with self.assertRaises(FileExistsError): files.move('a', 'b')
        self.assertEqual(files.read('b')['data'], b'body')


if __name__ == '__main__':
    if '--mount-read' in sys.argv: mount_read(sys.argv[-1])
    else: unittest.main(verbosity=2)
