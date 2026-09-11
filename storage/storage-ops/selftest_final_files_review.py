"""P5 real local File/Usage contracts, including unprivileged bind-RO reads."""
import contextlib
import json
import multiprocessing
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
from http.server import BaseHTTPRequestHandler, HTTPServer

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from storage.files import FileStore, FileLockUnavailable, FileDurabilityError
from storage.desk import Desk, DeskConflict
from storage.adapters.filesystem import DirectoryBoundary


def native_restore_racer(root, directory, ready, done):
    if ready.wait(10):
        path = Path(root) / 'entry'
        path.mkdir() if directory else path.write_bytes(b'native winner')
        done.set()


def mount_read(root):
    subprocess.run(['mount', '--bind', root, root], check=True, capture_output=True)
    subprocess.run(['mount', '-o', 'remount,bind,ro', root], check=True, capture_output=True)
    files = FileStore(root)
    assert files.read('body.md')['data'] == b'body'
    from oc_app.modules.notebook.adapters import MarkdownGitNotebook
    assert MarkdownGitNotebook(root).read('body.md')['body'] == 'body'
    from storage.api import StorageCatalog
    from oc_app.modules.project.context_storage import ProjectContextStorage
    from oc_app.modules.workspace.adapters import DeskFactory
    catalog = StorageCatalog(storage_root=Path(root) / 'catalog')
    project = ProjectContextStorage(catalog, desks=DeskFactory(catalog), authorize=lambda s,w:'founder')
    assert project.read('demo', 'design/a.md', byte_budget=10)['content'] == 'project'
    assert project.list('demo', 'design')['entries'][0]['name'] == 'a.md'
    assert DeskFactory(catalog).for_principal('founder').read('projects/demo/documents/design/a.md')['data'] == b'project'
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

    def test_real_chmod_and_bind_readonly_notebook(self):
        self.assertNotEqual(os.geteuid(), 0)
        files = FileStore(self.root)
        files.write('body.md', b'body')
        from storage.api import StorageCatalog
        from storage.context_cutover import initialize_fresh
        from oc_app.modules.project.context_storage import ProjectContextStorage
        from oc_app.modules.workspace.adapters import DeskFactory
        catalog = StorageCatalog(storage_root=self.root / 'catalog')
        initialize_fresh(catalog, owner='founder')
        project = ProjectContextStorage(catalog, desks=DeskFactory(catalog), authorize=lambda s,w:'founder')
        project.write('demo', 'design/a.md', 'project', expected_etag=None)
        lock = self.root / '.oc-storage/write.lock'
        inode = lock.stat().st_ino
        lock.chmod(0o400)
        (self.root / '.oc-storage').chmod(0o500)
        self.root.chmod(0o500)
        try:
            self.assertEqual(files.read('body.md')['data'], b'body')
            with self.assertRaises(PermissionError):
                files.write('other', b'x')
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

    def test_native_process_restore_race_file_and_directory(self):
        for directory in (False, True):
            with self.subTest(directory=directory):
                root = self.root / str(directory)
                desk = Desk(root, 'founder', free_reserve_bytes=0)
                if directory:
                    desk.mkdir('entry'); desk.write('entry/body', b'original')
                else:
                    desk.write('entry', b'original')
                receipt = desk.trash('entry', expected_etag=desk.stat('entry')['etag'])
                trash = root / '.oc-storage/trash' / receipt['trash_id']
                metadata = (trash / 'meta.json').read_bytes()
                ctx = multiprocessing.get_context('spawn')
                ready, done = ctx.Event(), ctx.Event()
                child = ctx.Process(target=native_restore_racer, args=(str(root), directory, ready, done))
                child.start()
                from storage.files import rename_noreplace_at
                def race(*args):
                    ready.set()
                    self.assertTrue(done.wait(10))
                    return rename_noreplace_at(*args)
                try:
                    with patch('storage.desk.rename_noreplace_at', side_effect=race):
                        with self.assertRaises(DeskConflict):
                            desk.restore(receipt['trash_id'])
                finally:
                    child.join(15)
                    if child.is_alive(): child.kill(); child.join()
                self.assertEqual(child.exitcode, 0)
                self.assertEqual((trash / 'meta.json').read_bytes(), metadata)
                self.assertEqual((trash / ('payload/body' if directory else 'payload')).read_bytes(), b'original')
                self.assertTrue((root / 'entry').is_dir()) if directory else self.assertEqual((root / 'entry').read_bytes(), b'native winner')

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

    def test_public_resolver_authorized_once_no_metadata_on_denial(self):
        from storage.api import StorageCatalog
        from storage.context_cutover import initialize_fresh
        from oc_app.modules.project.context_storage import ProjectContextStorage
        catalog = StorageCatalog(storage_root=self.root / 'catalog')
        initialize_fresh(catalog, owner='founder')
        calls = []
        def deny(*args):
            raise PermissionError('denied')
        denied = ProjectContextStorage(catalog, authorize=deny,
            policy=lambda s: self.fail('policy metadata leaked'), workspace=lambda s: self.fail('workspace leaked'))
        with self.assertRaises(PermissionError): denied.resolve('demo', 'design')
        allowed = ProjectContextStorage(catalog, authorize=lambda *args: calls.append(args) or 'founder')
        self.assertEqual(allowed.resolve('demo', 'design')['location'], 'desk')
        self.assertEqual(calls, [('demo', False)])

    def test_public_discovery_without_file_activation_and_internal_authorize_once(self):
        from storage.api import StorageCatalog
        from storage.context_cutover import initialize_fresh
        from oc_app.modules.project.context_storage import ProjectContextStorage
        from oc_app.modules.project.domain import ProjectDocumentPolicy
        from oc_app.modules.project.application import ProjectApplication
        from oc_app.capabilities.project.knowledge_tools import ResolveDocumentTarget
        from types import SimpleNamespace
        import asyncio
        catalog = StorageCatalog(storage_root=self.root / 'absent')
        calls = []
        policy = ProjectDocumentPolicy(design={'location':'project-git'})
        store = ProjectContextStorage(catalog, authorize=lambda *args: calls.append(args) or 'founder',
                    policy=lambda slug:policy, workspace=lambda slug:{'workspace':'/native/demo', 'verification':'confirmed'})
        app = ProjectApplication(None, None, context_storage=store)
        tool = ResolveDocumentTarget(); tool.channels = SimpleNamespace(project_api=app)
        self.assertEqual(asyncio.run(tool.invoke('demo', 'design', 'a.md'))['relative_path'], 'docs/design/a.md')
        self.assertEqual(calls, [('demo', False)])
        self.assertFalse(catalog.instance_root.exists())
        initialize_fresh(catalog, owner='founder')
        calls.clear()
        self.assertEqual(store.list('demo', 'design')['target']['workspace'], '/native/demo')
        self.assertEqual(calls, [('demo', False)])
        calls.clear()
        with self.assertRaisesRegex(ValueError, 'native workspace'):
            store.read('demo', 'design/a.md', byte_budget=10)
        self.assertEqual(calls, [('demo', False)])

    def test_counters_partial_full_observed_reset_and_stale_generation(self):
        from oc_app.tests.team_sql_fixture import fixture
        from oc_app.modules.team.adapters.sql_usage import UsageStore
        with fixture() as runtime:
            store = UsageStore(factory=runtime.relational)
            def collect(value):
                return store.counters(source='explicit-instance', observed=store.cursor('explicit-instance'),
                                      current=value, kind='skill', hand='fixture')
            collect({'a':5, 'b':8}); collect({'a':6}); collect({})
            self.assertEqual(collect({'a':6, 'b':10}), {'b':2})
            self.assertEqual(collect({'a':1, 'b':2}), {'a':1, 'b':2})
            self.assertEqual(store.usage_counts(), {'a':7, 'b':12})
            stale = store.cursor('explicit-instance'); collect({'a':2})
            with self.assertRaises(ValueError):
                store.counters(source='explicit-instance', observed=stale, current={'a':0}, kind='skill', hand='fixture')
            self.assertEqual(store.usage_counts(), {'a':8, 'b':12})

    def test_real_public_http_composition_frozen_and_multisource(self):
        from oc_app.tests.team_sql_fixture import fixture
        from oc_app.bootstrap.operations import build_team_operations
        from oc_app.modules.team.adapters import hermes_usage, otel_usage
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                assert self.path == '/v1/usage/skills'
                self.send_response(200); self.end_headers()
                self.wfile.write(json.dumps({'ok':True,'profiles':{'base':{'skill':{'use_count':4}}}}).encode())
            def log_message(self, *args): pass
        server = HTTPServer(('127.0.0.1', 0), Handler)
        thread = threading.Thread(target=server.serve_forever); thread.start()
        try:
            with fixture() as runtime:
                env = {'OC_HERMES_PROVIDER_URL':f'http://127.0.0.1:{server.server_port}', 'OC_USAGE_HERMES_SOURCE':'instance-a'}
                with patch.dict(os.environ, env, clear=True):
                    a = build_team_operations(storage_catalog=runtime.catalog, sql_runtime=runtime)
                    os.environ['OC_USAGE_HERMES_SOURCE'] = 'instance-b'
                    b = build_team_operations(storage_catalog=runtime.catalog, sql_runtime=runtime)
                    os.environ['OC_HERMES_PROVIDER_URL'] = 'http://127.0.0.1:1'
                    self.assertEqual(dict(a.usage_sweep.adapters)['hermes'](), {'base/skill':4})
                    self.assertEqual(dict(b.usage_sweep.adapters)['hermes'](), {'base/skill':4})
                    self.assertEqual(dict(a.usage_sweep.adapters)['hermes'](), {})
                self.assertEqual(a.usage.usage_counts(), {'skill':8})
                with patch.dict(os.environ, {}, clear=True):
                    missing = build_team_operations(storage_catalog=runtime.catalog, sql_runtime=runtime)
                    self.assertIn('__error__', dict(missing.usage_sweep.adapters)['hermes']())
                    with self.assertRaises(ValueError): missing.run_otel_ingest([])
                with self.assertRaises(ValueError): otel_usage.ingest({}, store=a.usage)
                self.assertIn('__error__', hermes_usage.scrape(store=a.usage))
        finally:
            server.shutdown(); thread.join(10); server.server_close()
            self.assertFalse(thread.is_alive())


if __name__ == '__main__':
    if '--mount-read' in sys.argv: mount_read(sys.argv[-1])
    else: unittest.main(verbosity=2)