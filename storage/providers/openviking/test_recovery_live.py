"""Opt-in original OV 0.4.20 -> GPG/file Git -> isolated OV recovery.

Run under WSL/Linux with OC_OPENVIKING_LIVE=1 using unittest. Requires the
already-pulled test_live.IMAGE, local Docker socket, Git and GPG. Never pulls,
loads .env, uses a real remote/key, or changes the checkout. All subprocesses
use the existing fixtures' pure environments. No production acceptance claim.

Only counts and safe phase failures go to stdout. Owner CLI failures currently
surface through Ops as command-failed, not the provider's internal reason.
Project notes/resources and Goal context use their owner adapters; only binary
attachment retention uses Store directly. Both default and approved relocated
restore cases use two isolated containers and the same business/search probes.
"""

from contextlib import ExitStack, contextmanager, redirect_stdout
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import socketserver
import stat
import sys
import tempfile
import threading
from types import SimpleNamespace
import unittest

from ops.recovery import orchestrator as ops, payload
from ops.recovery.process import Commands
from oc_app.modules.desk.adapters.openviking import OpenVikingDeskFactory
from oc_app.modules.memory.adapters.openviking import (
    OpenVikingMemoryRepository, OpenVikingTaskContextStorage,
)
from oc_app.modules.memory.domain import MemoryRef, task_context_ref
from oc_app.modules.goal.application import GoalApplication
from oc_app.modules.goal.context_storage import GoalContextStorage
from oc_app.modules.project.context_storage import ProjectContextStorage
from oc_app.modules.project.adapters.openviking import OpenVikingProjectContextStorage
from . import OpenVikingConfig, OpenVikingStore
from .errors import OpenVikingError, OpenVikingUnknownOutcome
from .fixture_models import FixtureModels
from .pack import PackClient, validate_pack
from .recovery import (
    DESTINATION_SCHEMA, SOURCES_SCHEMA, RecoveryError, _inventory,
    destination_challenge, package_inventory, validate_sources,
)
from .test_live import IMAGE, ROOT, LiveRuntime

JOB = "openviking-content"
COORD = Path("providers/openviking/coordination")
CAP = 16 * 1024 * 1024


class _CheckFailed(AssertionError):
    """Only fixture-authored diagnostics, never compared values or payloads."""


class _ContactTrap(socketserver.TCPServer):
    """Observe an unavailable loopback endpoint; any connection is a failure.

    No request bytes/headers are read or retained. This observes real child
    processes, unlike patching the parent's HTTP client or checking runtime.wire.
    """

    allow_reuse_address = True

    def __init__(self, port):
        class Reject(socketserver.BaseRequestHandler):
            def handle(self):
                pass

        self.contacts = 0
        super().__init__(("127.0.0.1", port), Reject)

    def get_request(self):
        request = super().get_request()
        self.contacts += 1
        return request


@unittest.skipUnless(os.environ.get("OC_OPENVIKING_LIVE") == "1",
                     "opt in with OC_OPENVIKING_LIVE=1")
class LiveRecoveryTests(unittest.TestCase):
    def check(self, condition, reason):
        if not condition:
            raise _CheckFailed(reason)
        self.checks += 1

    @contextmanager
    def phase(self, name):
        before = self.checks
        try:
            yield
        except Exception as exc:
            self.phase_errors += 1
            # Do not let unittest print values, HTTP bodies, hashes or keys.
            if isinstance(exc, (_CheckFailed, ops.RecoveryError, RecoveryError, OpenVikingError)):
                reason = str(exc)  # These classes carry fixed safe diagnostics.
            elif isinstance(exc, AssertionError):
                # LiveRuntime.ok includes only method/route/status/schema shape.
                reason = str(exc) if str(exc).startswith(("POST /api/", "GET /api/")) else "assertion failed"
            elif isinstance(exc, OSError):
                reason = f"{type(exc).__name__} errno={exc.errno}"
            elif isinstance(exc, RuntimeError) and str(exc) in {
                "OpenViking exited before readiness", "fixture server failed to start",
            }:
                reason = str(exc)
            elif isinstance(exc, RuntimeError) and str(exc).startswith("Docker operation failed:"):
                reason = "Docker operation failed (upstream stderr withheld)"
            else:
                reason = type(exc).__name__ + " (untrusted detail withheld)"
            print(f"OV_RECOVERY_PHASE name={name} checks={self.checks - before} errors=1 reason={reason}", flush=True)
            raise _CheckFailed(f"{name}: {reason}") from None
        else:
            self.phases += 1
            print(f"OV_RECOVERY_PHASE name={name} checks={self.checks - before} errors=0", flush=True)

    def private(self, path, data):
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
        self.check(stat.S_IMODE(path.stat().st_mode) == 0o600, "fixture file must be mode 0600")

    def owned_directory(self, name):
        path = self.base / name
        path.mkdir(mode=0o700)
        info = path.lstat()
        self.owned[path] = (info.st_dev, info.st_ino)
        return path

    def remove_owned_directory(self, path):
        info = path.lstat()
        self.check(path.parent == self.base and self.base.parent == Path("/tmp")
                   and not self.base.is_symlink() and stat.S_ISDIR(info.st_mode)
                   and info.st_uid == os.geteuid()
                   and self.owned.get(path) == (info.st_dev, info.st_ino),
                   "refusing cleanup outside owned fixture directory")
        shutil.rmtree(path)
        self.check(not path.exists(), "owned fixture cleanup incomplete")

    def close_runtime(self, runtime):
        if runtime.name in self.closed:
            return
        with self.phase("close-source" if runtime is self.source else "close-restore"):
            # close() already redacts logs and removes the container in finally.
            # Discard its output privately: warnings may still contain bodies or
            # generated IDs. Never print the helper's summary a second time.
            with tempfile.TemporaryFile(mode="w+", dir=self.base) as output:
                with redirect_stdout(output):
                    runtime.close()
            self.closed.add(runtime.name)

    def drain(self, runtime):
        # The public endpoint performs the bounded wait; no sleep or busy polling.
        waited = runtime.ok("POST", "/api/v1/system/wait",
                            payload={"timeout": 60}, timeout=65)
        self.check(isinstance(waited, dict), "wait result must be an object")
        for queue in ("Embedding", "Semantic"):
            row = waited.get(queue)
            self.check(isinstance(row, dict), f"wait missing {queue} queue")
            self.check(row.get("error_count") == 0 and row.get("errors") == [],
                       f"{queue} queue reported errors")

    @contextmanager
    def contact_trap(self, port, name):
        with self.phase(f"observe-stopped-{name}"):
            trap = _ContactTrap(port)
            thread = threading.Thread(target=trap.serve_forever,
                                      kwargs={"poll_interval": 0.05}, daemon=True)
            try:
                thread.start()
            except BaseException:
                trap.server_close()
                raise
        try:
            self.check(thread.is_alive(), "contact observer did not start")
            yield trap
        finally:
            trap.shutdown()
            thread.join(5)
            trap.server_close()
            with self.phase(f"{name}-contact-check"):
                self.check(not thread.is_alive(), "contact observer did not stop")
                self.check(trap.contacts == 0, f"stopped {name} received a connection attempt")
                print(f"OV_RECOVERY_{name.upper().replace('-', '_')} contact_attempts={trap.contacts}", flush=True)

    def configure_ops(self, *, relocate=False):
        self.source_key = self.keys / "source.key"
        self.restore_key = self.keys / "restore.key"
        encryption_key = self.keys / "encryption.key"
        for path, value in ((self.source_key, self.source.key),
                            (self.restore_key, secrets.token_urlsafe(48) if relocate else self.destination.key),
                            (encryption_key, secrets.token_urlsafe(48))):
            self.private(path, (value + "\n").encode("ascii"))
        restore_endpoint = self.destination.endpoint
        if relocate:
            restore_endpoint = f"http://127.0.0.1:{self.old_restore_trap.server_address[1]}"
            self.check(restore_endpoint not in (self.source.endpoint, self.destination.endpoint),
                       "original restore trap must have a separate endpoint")
            self.destination_key = self.keys / "destination.key"
            self.private(self.destination_key, (self.destination.key + "\n").encode("ascii"))
            self.restore_destination = {
                "schema": DESTINATION_SCHEMA, "endpoint": self.destination.endpoint,
                "root_uri": ROOT, "api_key_file": str(self.destination_key),
            }
            self.restore_destination_file = self.keys / "destination.json"
            self.private(self.restore_destination_file, json.dumps(self.restore_destination).encode())
        self.sources = validate_sources({
            "schema": SOURCES_SCHEMA, "code_version": "synthetic-live-recovery-v1",
            "source": {"endpoint": self.source.endpoint, "root_uri": ROOT,
                       "api_key_file": str(self.source_key),
                       "coordination_dir": str(self.live / COORD)},
            "restore": {"endpoint": restore_endpoint, "root_uri": ROOT,
                        "api_key_file": str(self.restore_key)},
            "max_pack_bytes": CAP, "max_entries": 4096,
            "max_unpacked_bytes": 2 * CAP, "uncovered": [],
        })
        sources_file = self.keys / "sources.json"
        self.private(sources_file, json.dumps(self.sources).encode())
        # Commands supplies a pure child env; no ambient Git config or key env.
        self.remote = self.base / "remote.git"
        commands = Commands(self.command_home, 60)
        commands.run(["git", "--no-pager", "init", "--bare", "-q",
                      "--template=", str(self.remote)])
        self.remote.chmod(0o700)
        config = {
            "schema": "oc.ops-recovery-config/1", "state_root": str(self.state),
            "jobs": {JOB: {"root": str(self.live), "sources": str(sources_file),
                           "timeout": 300, "publication": {
                               "transport": "file", "remote": str(self.remote),
                               "key_ref": "synthetic-key", "lfs": False,
                               "max_bytes": 4 * CAP}}},
            "secret_refs": {"synthetic-key": str(encryption_key)},
        }
        config_file = self.keys / "ops.json"
        self.private(config_file, json.dumps(config).encode())
        self.config = ops.load_config(config_file)
        for path in (self.live, self.state, self.remote, self.keys):
            self.check(path.parent == self.base and stat.S_IMODE(path.stat().st_mode) == 0o700,
                       "fixture roots must be independent private siblings")
        self.check(self.sources["source"]["root_uri"] == self.sources["restore"]["root_uri"] == ROOT,
                   "source and restore must retain the same root leaf")

    def seed(self, store):
        store.initialize()
        desk = OpenVikingDeskFactory(store, "fixture-owner").for_principal("fixture-owner")
        self.text = b"Deterministic offline fixture for byte storage and embedding protocol."
        self.binary = bytes(range(256)) * 32 + b"\x00\xff\xfe\r\n\x80"
        self.expected = {}
        self.empty_dirs = ["content/desk/empty"]
        desk.mkdir("empty")
        for name, body in (("search/note.txt", self.text), ("binary.bin", self.binary),
                   ("tasks", self.binary), ("_system/proof.bin", self.binary)):
            row = desk.write(name, body)
            self.check(row["etag"] == "sha256:" + hashlib.sha256(body).hexdigest(),
                       "source Desk content hash mismatch")
            self.expected["content/desk/" + name] = body
            self.drain(self.source)
        self.trash = []
        # Retain both a binary file and a directory containing an empty directory.
        for name in ("deleted.bin", "deleted-tree"):
            if name == "deleted-tree":
                desk.mkdir(name + "/empty")
                desk.write(name + "/binary.bin", self.binary)
            else:
                desk.write(name, self.binary)
            self.drain(self.source)
            old = desk.stat(name)
            receipt = desk.trash(name, expected_etag=old["etag"])
            self.drain(self.source)
            self.trash.append((name, receipt["trash_id"], old["etag"]))
            base = "content/desk/.oc-meta/trash/" + receipt["trash_id"]
            self.expected[base + "/meta.json"] = store.read(base + "/meta.json")["data"]
            body_path = base + "/payload"
            if name == "deleted-tree":
                self.empty_dirs.append(body_path + "/empty")
                body_path += "/binary.bin"
            self.expected[body_path] = self.binary

        # Reserved names inside a trashed tree need raw companion materials,
        # since OVPack cannot export a hidden .oc-meta root independently.
        desk.mkdir("reserved-tree/tasks/empty")
        desk.write("reserved-tree/tasks/proof.bin", self.binary)
        self.drain(self.source)
        row = desk.stat("reserved-tree")
        receipt = desk.trash("reserved-tree", expected_etag=row["etag"])
        self.drain(self.source)
        self.reserved_trash = receipt["trash_id"]
        base = "content/desk/.oc-meta/trash/" + self.reserved_trash
        self.expected[base + "/meta.json"] = store.read(base + "/meta.json")["data"]
        self.expected[base + "/payload/tasks/proof.bin"] = self.binary
        self.empty_dirs.append(base + "/payload/tasks/empty")

        memory = OpenVikingMemoryRepository(store)
        self.memories = []
        for ref, path in ((MemoryRef("global", "MEMORY.md"), "content/memory/global/MEMORY.md"),
                          (MemoryRef("project", "demo"), "content/memory/projects/demo/memory.md")):
            appended = memory.append(ref, "Synthetic recovery Memory entry.", title="Recovery")
            self.drain(self.source)
            read = memory.read(ref, byte_budget=4096)
            self.check(appended["ref"] == read["ref"] == ref.uri, "source Memory ref mismatch")
            self.check(not read["truncated"], "source Memory unexpectedly truncated")
            self.memories.append((ref, read["body"]))
            self.expected[path] = read["body"].encode()
        tasks = OpenVikingTaskContextStorage(store)
        self.task_docs = {}
        for name, body in (("notes.md", "Synthetic task recovery notes."),
                           ("result.md", "Synthetic task recovery result.")):
            row = tasks.write("demo", "1", name, body, expected_etag=None)
            self.check(row["ref"] == task_context_ref("demo", "1", name), "source Task ref mismatch")
            self.drain(self.source)
            self.task_docs[name] = body
            self.expected["content/memory/projects/demo/tasks/1/context/" + name] = body.encode()
        self.direct = {
            "content/projects/demo/notes/note.md": b"Synthetic project notes recovery.\n",
            "content/projects/demo/resources/resource.txt": b"Synthetic project resource recovery.\n",
            "content/goals/demo/context/goal.md": b"Synthetic goal context recovery.\n",
        }
        project, goal = self.context_owners(store)
        for collection, name in (("notes", "note.md"), ("resources", "resource.txt")):
            path = f"content/projects/demo/{collection}/{name}"
            result = project.write("demo", collection + "/" + name,
                                   self.direct[path].decode(), expected_etag=None)
            self.check(result["ref"] == f"project://demo/context/{collection}/{name}",
                       "Project owner fixture ref mismatch")
            self.expected[path] = self.direct[path]
            self.drain(self.source)
        path = "content/goals/demo/context/goal.md"
        result = goal.write_context("goal://demo", ref="goal.md", body=self.direct[path].decode())
        self.check(result["ref"] == "goal://demo/context/goal.md", "Goal owner fixture ref mismatch")
        self.expected[path] = self.direct[path]
        self.drain(self.source)
        resource = "content/projects/demo/resources/attachment.bin"
        store.write(resource, self.binary, create_only=True)
        self.expected[resource] = self.binary  # Raw attachment retention, not a new public text API.
        self.drain(self.source)
        for path in self.empty_dirs:
            self.check(store.stat(path)["kind"] == "directory" and store.list(path) == [],
                       "source empty directory mismatch")
        self.drain(self.source)
        print(f"OV_RECOVERY_FIXTURE files={len(self.expected)} empty_dirs={len(self.empty_dirs)} "
              f"trash={len(self.trash)} memory_refs={len(self.memories)} task_docs={len(self.task_docs)} "
              f"owner_context_docs={len(self.direct)}", flush=True)

    def receipt(self, report, level):
        self.check(len(report.get("jobs", [])) == 1, "Ops must select exactly one recovery job")
        row = report["jobs"][0]
        if report.get("ok") is not True:
            # These are Ops' safe reason codes, not owner stdout or upstream text.
            raise _CheckFailed("Ops failure_stage=" + str(row.get("failure_stage"))
                               + " reason=" + str(row.get("reason", row.get("status"))))
        self.check(row["job_id"] == JOB and row["status"] == "verified", "Ops job not verified")
        self.check(row["verification_level"] == level, "Ops verification level mismatch")
        self.check(all(row.get(flag) is True for flag in ("exported", "published", "verified")),
                   "Ops missing export/publication/verification evidence")
        if level != "remote-payload":
            self.check(row.get("decrypted_verified") is True, "Ops missing decrypted owner verification")
        self.check(report["production_gate"] == "blocked", "fixture must not open production gate")
        return row

    def context_owners(self, store):
        def authorize(slug, write):
            if slug != "demo":
                raise PermissionError("fixture project denied")
            return "fixture-owner"
        project = ProjectContextStorage(authorize=authorize,
            context_factory=OpenVikingProjectContextStorage(store).project_context,
            require_content_ready=store.require_ready)
        goal = GoalApplication(SimpleNamespace(goal=lambda slug: SimpleNamespace(status="active")),
                               context_storage=GoalContextStorage(store))
        return project, goal

    def inspect_capture(self, report, row):
        bundle = self.state / report["run_id"] / JOB
        pack_file = bundle / "content.ovpack"
        checked = validate_pack(pack_file, expected_root=ROOT, max_bytes=CAP,
                                max_entries=4096, max_unpacked_bytes=2 * CAP)
        document = json.loads((bundle / "manifest.json").read_text())
        self.check(checked == document["pack"], "primary pack differs from owner manifest")
        ledger = package_inventory(document)
        for path, body in self.expected.items():
            self.check(ledger.get(path) == {"kind": "file", "size": len(body),
                                           "sha256": hashlib.sha256(body).hexdigest()},
                       "captured authority file/hash mismatch")
        for path in self.empty_dirs:
            self.check(ledger.get(path) == {"kind": "directory"}, "captured empty directory missing")
        self.check(row["publication"]["format"] == "gpg-symmetric-aes256", "publication not GPG AES256")
        commands = Commands(self.command_home, 60)
        names = payload.git(commands, self.remote, "ls-tree", "--name-only", row["publication"]["head"])
        self.check(names == "payload.gpg", "bare Git must contain only encrypted payload")
        self.check(payload.git(commands, self.remote, "rev-parse", "--is-bare-repository") == "true",
                   "fixture remote must be a bare repository")
        for path in (bundle / "manifest.json", pack_file):
            self.check(stat.S_IMODE(path.stat().st_mode) == 0o600, "owner artifact must be private")

    def readback(self, store):
        # Reconstruct adapters; never initialize or rewrite the restored authority.
        store.require_ready()
        for path, body in self.expected.items():
            row = store.read(path)
            self.check(row["data"] == body and not row["truncated"], "restored authority bytes mismatch")
            self.check(row["etag"] == "sha256:" + hashlib.sha256(body).hexdigest(),
                       "restored authority hash mismatch")
        for path in self.empty_dirs:
            self.check(store.stat(path)["kind"] == "directory" and store.list(path) == [],
                       "restored empty directory mismatch")
        desk = OpenVikingDeskFactory(store, "fixture-owner").for_principal("fixture-owner")
        for name, body in (("search/note.txt", self.text), ("binary.bin", self.binary)):
            row = desk.read(name)
            self.check(row["data"] == body, "restored Desk bytes mismatch")
            self.check(row["ref"] == "desk://fixture-owner/" + name, "restored Desk ref mismatch")
            self.check(row["etag"] == "sha256:" + hashlib.sha256(body).hexdigest(),
                       "restored Desk hash mismatch")
        self.check(desk.list_metadata("empty")["entries"] == [], "restored Desk empty directory not empty")
        for name, trash_id, _old_etag in self.trash:
            self.check(name not in {row["name"] for row in desk.list_metadata()["entries"]},
                       "trashed content unexpectedly visible before restore")
            base = "content/desk/.oc-meta/trash/" + trash_id
            meta = json.loads(store.read(base + "/meta.json")["data"])
            self.check(meta["state"] == "prepared" and meta["original_path"] == name
                       and meta["principal"] == "fixture-owner", "restored trash receipt identity/state mismatch")
            body_path = base + "/payload/binary.bin" if name == "deleted-tree" else base + "/payload"
            self.check(store.read(body_path)["data"] == self.binary, "restored trash payload bytes mismatch")
            if name == "deleted-tree":
                self.check(store.stat(base + "/payload/empty")["kind"] == "directory"
                           and store.list(base + "/payload/empty") == [],
                           "restored trash payload lost empty directory")
        memory = OpenVikingMemoryRepository(store)
        for ref, body in self.memories:
            row = memory.read(ref, byte_budget=4096)
            self.check(row["ref"] == ref.uri and row["body"] == body and not row["truncated"],
                       "restored Memory ref/body mismatch")
        tasks = OpenVikingTaskContextStorage(store)
        listing = tasks.list("demo", "1")["entries"]
        self.check({row["name"] for row in listing} == set(self.task_docs), "restored Task document listing mismatch")
        for name, body in self.task_docs.items():
            row = tasks.read("demo", "1", name, byte_budget=4096)
            self.check(row["ref"] == task_context_ref("demo", "1", name)
                       and row["content"] == body and not row["truncated"], "restored Task ref/body mismatch")
            self.check(row["etag"] == hashlib.sha256(body.encode()).hexdigest(), "restored Task hash mismatch")
        project, goal = self.context_owners(store)
        for collection, name in (("notes", "note.md"), ("resources", "resource.txt")):
            row = project.read("demo", collection + "/" + name, byte_budget=4096)
            self.check(row["ref"] == f"project://demo/context/{collection}/{name}" and
                       row["content"].encode() == self.direct[f"content/projects/demo/{collection}/{name}"],
                       "restored Project owner ref/body mismatch")
        row = goal.read_context("goal://demo", ref="goal.md")
        self.check(row["ref"] == "goal://demo/context/goal.md" and
                   row["content"].encode() == self.direct["content/goals/demo/context/goal.md"],
                   "restored Goal owner ref/body mismatch")
        reserved = "content/desk/.oc-meta/trash/" + self.reserved_trash + "/payload/tasks"
        self.check(store.read(reserved + "/proof.bin")["data"] == self.binary,
                   "reserved-name trash payload lost after restore")
        self.check(store.stat(reserved + "/empty")["kind"] == "directory"
                   and store.list(reserved + "/empty") == [],
                   "reserved-name trash payload lost empty directory")
        self.check(store._record("pending.json") is None,
                   "read-only recovery probes must not create a pending mutation")

    def search_readback(self, store, models):
        self.drain(self.destination)
        before = len(models.calls)
        desk = OpenVikingDeskFactory(store, "fixture-owner").for_principal("fixture-owner")
        result = desk.search(self.text.decode(), path="search", limit=20)
        hits = result["hits"]
        self.check(len(models.calls) > before, "scoped Desk query did not invoke fixture embedder")
        self.check(any(row["path"] == "search/note.txt" for row in hits),
                   "restored indexed text absent from scoped Desk search")
        self.check(all(row["path"].startswith("search/") for row in hits), "Desk search escaped requested scope")
        memory = OpenVikingMemoryRepository(store)
        hits = memory.find("Synthetic recovery Memory entry.", projects=["demo"], include_global=False, limit=100)
        expected = {MemoryRef("project", "demo").uri}
        expected.update(task_context_ref("demo", "1", name) for name in self.task_docs)
        self.check(bool(hits), "restored project-scoped Memory search returned no indexed documents")
        self.check(all(row["project"] == "demo" and row["ref"] in expected for row in hits),
                   "Memory search escaped authorized project or lost stable refs")
        self.check(not models.errors, "fixture model protocol errors recorded")
        print(f"OV_RECOVERY_SEARCH queries=2 memory_hits={len(hits)} "
              f"embedding_requests={len(models.calls) - before}", flush=True)

    def test_encrypted_git_recovery_after_source_loss(self):
        self.encrypted_git_recovery_after_source_loss(relocate=False)

    def test_encrypted_git_recovery_after_source_loss_with_approved_relocation(self):
        self.encrypted_git_recovery_after_source_loss(relocate=True)

    def encrypted_git_recovery_after_source_loss(self, *, relocate):
        self.checks = self.phases = self.phase_errors = 0
        self.closed, self.owned = set(), {}
        with self.phase("preflight"):
            # An explicitly enabled test must fail, not quietly skip, if misrun.
            self.check(sys.platform == "linux", "run live recovery inside WSL/Linux, not native Windows")
            self.check(Path("/var/run/docker.sock").is_socket(), "local Docker Unix socket required")
            for tool in ("git", "gpg", "docker"):
                search_path = "/usr/local/bin:/usr/bin:/bin" if tool == "docker" else "/usr/bin:/bin"
                self.check(shutil.which(tool, path=search_path) is not None,
                           f"required fixture executable missing: {tool}")
            self.check(IMAGE == "ghcr.io/volcengine/openviking@sha256:"
                       "b9827753d035f4157b5b318865907fd18f738924ad6398c86feb1182f209825b",
                       "live runtime must use the reviewed original v0.4.20 image")
        self.base = Path(tempfile.mkdtemp(prefix="oc-ov-recovery-live-", dir="/tmp"))
        base_info = self.base.lstat()
        runtimes = []
        try:
            with ExitStack() as cleanup:
                with self.phase("start-two-isolated-runtimes"):
                    self.live = self.owned_directory("live")
                    self.state = self.owned_directory("state")
                    self.keys = self.owned_directory("keys")
                    self.command_home = self.owned_directory("commands")
                    source_dir = self.owned_directory("source-runtime")
                    restore_dir = self.owned_directory("restore-runtime")
                    models = cleanup.enter_context(FixtureModels())
                    self.source = LiveRuntime(models, source_dir)
                    self.destination = LiveRuntime(models, restore_dir)
                    runtimes = [self.source, self.destination]
                    for runtime in runtimes:
                        cleanup.callback(self.close_runtime, runtime)
                        runtime.start()
                        runtime.provision()
                    self.check(self.source.endpoint != self.destination.endpoint, "runtimes share an endpoint")
                    self.check(self.source.name != self.destination.name, "runtimes share a container")
                    status, _ = self.destination.http("GET", "/api/v1/fs/stat",
                                                      key=self.destination.key, query={"uri": ROOT})
                    self.check(status == 404, "restore remote root must initially be absent")
                with self.phase("configure-private-ops"):
                    if relocate:
                        self.old_restore_trap = cleanup.enter_context(self.contact_trap(0, "original-restore"))
                    self.configure_ops(relocate=relocate)
                    sources_bytes = (self.keys / "sources.json").read_bytes()
                    store = OpenVikingStore(OpenVikingConfig(
                        self.source.endpoint, self.source.key, ROOT, self.live / COORD))
                with self.phase("seed-and-drain-source"):
                    self.seed(store)
                with self.phase("public-source-pack-parity"):
                    source_map = _inventory(store.client, self.sources)
                    probe = self.base / "source-probe.ovpack"
                    PackClient(store.config).export_pack(probe, max_bytes=CAP)
                    report = validate_pack(probe, expected_root=ROOT, max_bytes=CAP,
                                           max_entries=self.sources["max_entries"],
                                           max_unpacked_bytes=self.sources["max_unpacked_bytes"])
                    self.check(all(source_map.get(path) == value
                                   for path, value in report["content_inventory"].items()),
                               "primary pack differs from its publicly visible source subset")
                    self.check("content/memory/projects/demo/tasks" in source_map,
                               "explicit reserved-name probe lost Task Context")
                    self.check("content/memory/projects/demo/tasks" not in report["content_inventory"],
                               "pinned provider exclusion changed; review backup partition contract")
                with self.phase("ops-run-encrypt-publish"):
                    run = ops.execute(self.config, [JOB], apply=True, approved_window=True, source_stopped=True)
                    row = self.receipt(run, "remote-payload")
                    self.inspect_capture(run, row)
                    manifest_file = self.state / run["run_id"] / JOB / "manifest.json"
                    manifest_bytes = manifest_file.read_bytes()

                def check_sources_unchanged():
                    self.check((self.keys / "sources.json").read_bytes() == sources_bytes
                               and self.sources == json.loads(sources_bytes),
                               "immutable sources declaration changed")
                    self.check(manifest_file.read_bytes() == manifest_bytes
                               and json.loads(manifest_bytes)["sources"] == self.sources,
                               "captured manifest or immutable sources changed")

                with self.phase("ops-decrypted-owner-verify"):
                    verified = ops.execute(self.config, [JOB], action="verify", run_id=run["run_id"],
                                           verification_level="decrypted-owner-verify")
                    self.receipt(verified, "decrypted-owner-verify")
                with self.phase("source-loss"):
                    self.close_runtime(self.source)
                    self.source_key.unlink()
                    if relocate:
                        self.restore_key.unlink()
                        self.check(not self.restore_key.exists() and self.destination_key.is_file(),
                                   "old restore key survived or new destination key was lost")
                    self.remove_owned_directory(self.live)
                    self.remove_owned_directory(source_dir)
                    self.check(not self.source_key.exists() and not self.live.exists(), "source material survived loss")
                with self.contact_trap(self.source.port, "source") as source_trap:
                    with self.phase("verify-with-source-gone"):
                        verified = ops.execute(self.config, [JOB], action="verify", run_id=run["run_id"],
                                               verification_level="decrypted-owner-verify")
                        self.receipt(verified, "decrypted-owner-verify")
                    target = self.base / "restored"
                    destination_options = {}
                    if relocate:
                        with self.phase("relocation-requires-exact-approval"):
                            denied = ops.execute(
                                self.config, [JOB], action="restore", run_id=run["run_id"],
                                target=target, apply=True, approved_window=True,
                                restore_destination=self.restore_destination_file)
                            self.check(denied.get("ok") is False and len(denied.get("jobs", [])) == 1,
                                       "unapproved relocation must fail with one job receipt")
                            rejected = denied["jobs"][0]
                            self.check(rejected.get("job_id") == JOB and rejected.get("status") == "failed"
                                       and rejected.get("reason") == "destination-approval-required"
                                       and rejected.get("failure_stage") == "destination-approval",
                                       "unapproved relocation failed at the wrong gate")
                            approval = rejected.get("required_destination_approval_sha256")
                            self.check(approval == destination_challenge(
                                self.sources, run["jobs"][0]["owner_evidence"]["manifest_sha256"],
                                self.restore_destination), "destination approval challenge mismatch")
                            destination_sha256 = ops.fingerprint(self.restore_destination)
                            self.check(rejected.get("restore_destination_sha256") == destination_sha256,
                                       "approval request does not bind the actual destination")
                            self.check(denied["production_gate"] == "blocked"
                                       and rejected.get("restored") is False
                                       and rejected.get("decrypted_verified") is False,
                                       "unapproved relocation crossed the restore gate")
                            self.check(not os.path.lexists(target), "unapproved relocation created a local target")
                            self.check(source_trap.contacts == self.old_restore_trap.contacts == 0,
                                       "unapproved relocation contacted an unavailable endpoint")
                            status, _ = self.destination.http("GET", "/api/v1/fs/stat",
                                                              key=self.destination.key, query={"uri": ROOT})
                            self.check(status == 404, "unapproved relocation created the remote root")
                            check_sources_unchanged()
                            destination_options = {"restore_destination": self.restore_destination_file,
                                                   "approve_destination": approval}
                    with self.phase("ops-isolated-restore"):
                        restored = ops.execute(self.config, [JOB], action="restore", run_id=run["run_id"],
                                               target=target, apply=True, approved_window=True,
                                               **destination_options)
                        row = self.receipt(restored, "isolated-owner-restore")
                        self.check(row["restored"] is True, "Ops did not record owner restore")
                        marker = json.loads((target / "restore-state.json").read_text())
                        self.check(marker["state"] == "SUCCEEDED", "owner restore state not SUCCEEDED")
                        if relocate:
                            self.check(restored["source_run_id"] == row["capture_run_id"] == run["run_id"],
                                       "relocation did not restore the original capture run")
                            self.check(row.get("restore_destination_sha256") == destination_sha256
                                       and row.get("destination_approval_sha256") == approval,
                                       "Ops receipt does not bind the approved destination")
                            evidence = json.loads((target / "recovery-evidence.json").read_text())
                            for document in (marker, evidence):
                                self.check(document.get("destination_sha256") == destination_sha256
                                           and document.get("destination_approval_sha256") == approval,
                                           "owner evidence does not bind the approved destination")
                                self.check(document["production_gate"] == "blocked",
                                           "relocation must not open production gate")
                            self.check(evidence["target_identity_sha256"] == ops.fingerprint({
                                "endpoint": self.destination.endpoint, "root_uri": ROOT}),
                                "owner readback evidence identifies the wrong endpoint")
                            self.check(row["identity"] == run["jobs"][0]["identity"],
                                       "relocation changed immutable capture identity")
                            check_sources_unchanged()
                            self.check(source_trap.contacts == self.old_restore_trap.contacts == 0,
                                       "approved relocation contacted an unavailable endpoint")
                    with self.phase("existing-target-rejected"):
                        for existing in (self.owned_directory("existing-empty"), target):
                            with self.assertRaisesRegex(ops.RecoveryError, "^restore-target-must-not-exist$"):
                                ops.execute(self.config, [JOB], action="restore", run_id=run["run_id"],
                                            target=existing, apply=True, approved_window=True,
                                            **destination_options)
                            self.checks += 1
                        self.check(json.loads((target / "restore-state.json").read_text()) == marker,
                                   "rejected restore changed existing target evidence")
                    restored_store = OpenVikingStore(OpenVikingConfig(
                        self.destination.endpoint, self.destination.key, ROOT, target / COORD))
                    with self.phase("owner-business-readback"):
                        self.drain(self.destination)
                        try:
                            self.readback(restored_store)
                        except OpenVikingUnknownOutcome:
                            # Keep the live failure actionable without printing credentials,
                            # content, response bodies, or full coordination records.
                            pending = restored_store._record("pending.json") or {}
                            print("OV_RECOVERY_PENDING operation=" + str(pending.get("operation"))
                                  + " phase=" + str(pending.get("phase"))
                                  + " state=" + str(pending.get("state"))
                                  + " paths=" + str(len(pending.get("paths") or [])), flush=True)
                            try:
                                result = restored_store._aftercheck(pending)
                                print("OV_RECOVERY_PENDING_AFTER matches="
                                      + str(result.get("matches")), flush=True)
                            except Exception as diagnostic:
                                print("OV_RECOVERY_PENDING_AFTER error="
                                      + type(diagnostic).__name__, flush=True)
                            raise
                    with self.phase("restored-scoped-index-query"):
                        self.search_readback(restored_store, models)
                    with self.phase("private-receipts-and-source-still-gone"):
                        self.check(not self.source_key.exists() and not self.live.exists() and not source_dir.exists(),
                                   "restore recreated source paths")
                        if relocate:
                            check_sources_unchanged()
                            self.check(not self.restore_key.exists()
                                       and self.destination_key.read_text().strip() == self.destination.key,
                                       "relocation recreated the old key or changed the new key")
                            self.check(source_trap.contacts == self.old_restore_trap.contacts == 0,
                                       "readback contacted an unavailable endpoint")
                        encryption_secret = (self.keys / "encryption.key").read_text().strip()
                        for path in self.state.glob("*.json"):
                            self.check(stat.S_IMODE(path.stat().st_mode) == 0o600, "Ops receipt not private")
                            raw = path.read_text()
                            self.check(all(key not in raw for runtime in runtimes for key in runtime.secrets),
                                       "Ops receipt contains fixture credentials")
                            self.check(encryption_secret not in raw and self.text.decode().strip() not in raw,
                                       "Ops receipt contains encryption material or fixture body")
        finally:
            with self.phase("cleanup-owned-tmp"):
                self.check(all(not runtime.created or runtime.name in self.closed for runtime in runtimes),
                           "retain fixture paths because container cleanup did not complete")
                info = self.base.lstat()
                self.check(self.base.parent == Path("/tmp") and stat.S_ISDIR(info.st_mode)
                           and (info.st_dev, info.st_ino) == (base_info.st_dev, base_info.st_ino),
                           "refusing cleanup of replaced temporary root")
                shutil.rmtree(self.base)
                self.check(not self.base.exists(), "temporary root cleanup incomplete")
            print(f"OV_RECOVERY_COUNTS completed_phases={self.phases} checks={self.checks} "
                f"phase_errors={self.phase_errors}", flush=True)


if __name__ == "__main__":
    unittest.main()
