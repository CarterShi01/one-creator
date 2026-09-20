"""Opt-in P3 business contracts on the real, pinned OpenViking service.

WSL/Linux: OC_OPENVIKING_LIVE=1 uv run --python 3.14 python -m
oc_app.tests.check_openviking_live

Only fixture credentials and loopback model HTTP; no secrets, Notebook or DB.
Independent roots isolate failures without modifying any pending receipt.
"""

import base64
from contextlib import redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

from storage import (DeskConflict, DeskQuotaExceeded, FileTooLarge,
                     OpenVikingConfig, OpenVikingStore, UnsafePath)
from storage.providers.openviking.test_live import LiveRuntime, FixtureModels, IMAGE
from oc_app.modules.desk.adapters.openviking import OpenVikingDeskFactory
from oc_app.modules.goal.context_storage import GoalContextStorage
from oc_app.modules.memory.adapters.openviking import (
    OpenVikingMemoryRepository, OpenVikingTaskContextStorage,
)
from oc_app.modules.memory.domain import MemoryRef
from oc_app.modules.project.adapters.openviking import OpenVikingProjectContextStorage
from oc_app.modules.project.context_storage import ProjectContextStorage


@unittest.skipUnless(os.environ.get("OC_OPENVIKING_LIVE") == "1",
                     "opt in with OC_OPENVIKING_LIVE=1")
class LiveContentTests(unittest.TestCase):
    """No response normalization, mocks, private mutations or pending resets."""

    def live_cases(self):
        # Kept separate so search/HTTP contracts reuse the exact lifecycle,
        # without rerunning the content corpora.
        return (
            self.check_initialize, self.check_desk_cas,
            self.check_binary_move, self.check_empty_directory_move,
            self.check_binary_trash, self.check_directory_trash,
            self.check_hidden_metadata, self.check_wire_hidden_json,
            self.check_memory_global, self.check_memory_project,
            self.check_task_context, self.check_project_context,
            self.check_goal_context,
            self.check_directory_hash_budget,
        )

    def test_live_content(self):
        if sys.platform != "linux":
            self.skipTest("requires WSL/Linux and Linux /tmp")
        self.assertTrue(Path("/var/run/docker.sock").is_socket(),
                        "requires local Docker socket and pre-pulled pinned image")
        directory = Path(tempfile.mkdtemp(prefix="oc-p3-live-", dir="/tmp"))
        try:
            with FixtureModels() as models:
                runtime = LiveRuntime(models, directory)
                self.runtime = runtime
                try:
                    runtime.start()
                    runtime.provision()
                    print("P3_RUNTIME image=" + IMAGE + " loopback=true paid_tokens=0", flush=True)
                    cases = self.live_cases()
                    for case in cases:
                        with self.subTest(stage=case.__name__):
                            store = OpenVikingStore(OpenVikingConfig(
                                runtime.endpoint, runtime.key,
                                "viking://resources/p3-" + case.__name__.removeprefix("check_"),
                                directory / case.__name__, timeout=30))
                            try:
                                store.initialize()
                                case(store)
                            except Exception:
                                # Read-only public diagnostics, never alter the failure.
                                self.diagnose(store)
                                raise
                            print("P3_PASS " + case.__name__, flush=True)
                    with self.subTest(stage="fixture_models"):
                        self.assertEqual(models.errors, [])
                    print(f"P3_MODEL requests={len(models.calls)} errors={len(models.errors)} paid_tokens=0",
                          flush=True)
                finally:
                    # Reuse the fixture cleanup unchanged; keep its repetitive
                    # model warnings out of normal stdout, not out of failures.
                    output = io.StringIO()
                    try:
                        with redirect_stdout(output):
                            runtime.close()
                    except Exception:
                        print(runtime.redact(output.getvalue()), flush=True)
                        raise
                    print("P3_CLEANUP owned container removed", flush=True)
        finally:
            shutil.rmtree(directory)
            self.assertFalse(directory.exists())
            print("P3_CLEANUP Linux /tmp removed", flush=True)

    def diagnose(self, store):
        for path in ("", "content/desk", "content/desk/.oc-meta/trash"):
            try:
                status, value = self.runtime.http(
                    "GET", "/api/v1/fs/ls", key=self.runtime.key,
                    query={"uri": store.config.root_uri + ("/" + path if path else ""),
                           "simple": "false", "output": "original", "show_all_hidden": "true"})
                print("P3_DIAGNOSTIC " + path + " HTTP=" + str(status) + " "
                      + self.runtime.redact(json.dumps(value))[:1800], flush=True)
            except Exception as exc:
                print("P3_DIAGNOSTIC unavailable=" + type(exc).__name__, flush=True)
        try:
            logs = self.runtime.docker("logs", "--tail", "100", self.runtime.name, check=False)
            lines = self.runtime.redact(logs.stdout + logs.stderr).splitlines()
            errors = [line for line in lines if "ResourceBusyError:" in line or "Error:" in line]
            print("P3_SERVICE_ERRORS " + "\n".join(errors[-4:]), flush=True)
        except Exception as exc:
            print("P3_SERVICE_ERRORS unavailable=" + type(exc).__name__, flush=True)

    def desk(self, store):
        return OpenVikingDeskFactory(store, "founder").for_principal("member")

    def check_initialize(self, store):
        store.initialize()
        for path in ("content/desk", "content/memory/global", "content/memory/projects"):
            store.mkdir(path)
            self.assertEqual(store.stat(path)["kind"], "directory")
            self.assertEqual(store.list(path), [])

    def check_desk_cas(self, store):
        desk = self.desk(store)
        desk.mkdir("folder")
        data = b"\x00\xff\r\noriginal"
        row = desk.write("folder/a.bin", data)
        self.assertEqual(row["ref"], "desk://member/folder/a.bin")
        self.assertEqual(row["etag"], "sha256:" + hashlib.sha256(data).hexdigest())
        self.assertEqual(desk.stat("folder/a.bin")["etag"], row["etag"])
        self.assertEqual(desk.read("folder/a.bin")["data"], data)
        self.assertTrue(desk.read("folder/a.bin", byte_budget=2)["truncated"])
        before = desk.stat("folder")["etag"]
        changed = desk.write("folder/a.bin", b"next", expected_etag=row["etag"])
        with self.assertRaises(DeskConflict):
            desk.write("folder/a.bin", b"stale", expected_etag=row["etag"])
        with self.assertRaises(DeskConflict):
            desk.write("folder/a.bin", b"clobber")
        self.assertEqual(desk.read("folder/a.bin")["data"], b"next")
        self.assertEqual(desk.stat("folder/a.bin")["etag"], changed["etag"])
        self.assertNotEqual(before, desk.stat("folder")["etag"])
        listing = desk.list_metadata("folder")["entries"]
        self.assertEqual([r["name"] for r in listing], ["a.bin"])
        self.assertIsNone(listing[0]["etag"])

    def check_binary_move(self, store):
        desk = self.desk(store)
        data = bytes(range(256)) + b"\r\n\x00\xff"
        row = desk.write("source.bin", data)
        moved = desk.move("source.bin", "nested/target.bin", expected_etag=row["etag"])
        self.assertEqual(moved["etag"], row["etag"])
        self.assertEqual(desk.read("nested/target.bin")["data"], data)
        with self.assertRaises(FileNotFoundError):
            desk.stat("source.bin")

    def raw_stat(self, store, path):
        return self.runtime.ok("GET", "/api/v1/fs/stat",
                               query={"uri": store.config.root_uri + "/" + path})

    def drain(self):
        result = self.runtime.ok("POST", "/api/v1/system/wait",
                                 payload={"timeout": 30}, timeout=35)
        for queue in ("Semantic", "Embedding"):
            self.assertEqual(result[queue]["error_count"], 0)
            self.assertEqual(result[queue]["errors"], [])

    def check_empty_directory_move(self, store):
        desk = self.desk(store)
        empty = desk.mkdir("source/empty")
        raw = self.raw_stat(store, "content/desk/source/empty")
        print("P3_EMPTY raw_stat=" + self.runtime.redact(json.dumps(raw)), flush=True)
        self.assertEqual(empty["size"], 0, "directory metadata size is not content bytes")
        self.assertEqual(desk.list_metadata("source/empty")["entries"], [])
        desk.write("source/note.txt", b"Offline P3 summary sidecar fixture.")
        before = desk.stat("source")
        self.drain()
        children = self.runtime.ok("GET", "/api/v1/fs/ls", query={
            "uri": store.config.root_uri + "/content/desk/source",
            "simple": "false", "output": "original", "show_all_hidden": "true"})
        print("P3_DIRECTORY raw_names=" + json.dumps([r["name"] for r in children]), flush=True)
        self.assertEqual(desk.stat("source")["etag"], before["etag"],
                         "provider metadata/summary sidecars must not change the content manifest")
        moved = desk.move("source", "target", expected_etag=before["etag"])
        self.assertEqual(moved["etag"], before["etag"])
        self.assertEqual(desk.stat("target/empty")["etag"], empty["etag"])
        self.assertEqual(desk.read("target/note.txt")["data"], b"Offline P3 summary sidecar fixture.")

    def receipt(self, store, trash_id):
        row = store.read(f"content/desk/.oc-meta/trash/{trash_id}/meta.json")
        meta = json.loads(row["data"])
        self.assertEqual(meta["principal"], "founder")
        self.assertEqual(meta["deleted_by"], "member")
        self.assertEqual(meta["trash_id"], trash_id)
        return meta

    def check_binary_trash(self, store):
        desk = self.desk(store)
        data = bytes(range(256)) + b"\x00\xff\r\n"
        old = desk.write("original.bin", data)
        receipt = desk.trash("original.bin", expected_etag=old["etag"])
        self.assertEqual(desk.list_metadata()["entries"], [])
        self.assertEqual(self.receipt(store, receipt["trash_id"])["state"], "prepared")
        # Reconstructed public adapter must use the same remote durable receipt.
        restored_desk = self.desk(OpenVikingStore(store.config))
        restored = restored_desk.restore(receipt["trash_id"])
        self.assertEqual(restored["etag"], old["etag"])
        self.assertEqual(restored_desk.read("original.bin")["data"], data)
        self.assertEqual(self.receipt(store, receipt["trash_id"])["state"], "restored")
        with self.assertRaises(DeskConflict):
            restored_desk.restore(receipt["trash_id"])

    def check_directory_trash(self, store):
        desk = self.desk(store)
        desk.mkdir("tree/empty")
        desk.write("tree/bytes.bin", b"\x00\xff\r\n")
        original = desk.stat("tree")
        receipt = desk.trash("tree", expected_etag=original["etag"])
        with self.assertRaises(FileNotFoundError):
            desk.stat("tree")
        restored = self.desk(OpenVikingStore(store.config)).restore(receipt["trash_id"])
        self.assertEqual(restored["etag"], original["etag"])
        self.assertEqual(desk.stat("tree/empty")["kind"], "directory")
        self.assertEqual(desk.read("tree/bytes.bin")["data"], b"\x00\xff\r\n")

    def check_hidden_metadata(self, store):
        files = store.scope("content/desk")
        payload = b'{"version":1,"state":"prepared"}'
        files.write("tree/.oc-meta/meta.json", payload, create_only=True)
        self.assertEqual(files.read("tree/.oc-meta/meta.json")["data"], payload)
        self.assertEqual(files.list("tree"), [])
        self.drain()
        # Internal move validation must include .oc-meta without rejecting it
        # or comparing volatile provider metadata/summary sidecar dictionaries.
        files.move("tree", "renamed")
        self.assertEqual(files.read("renamed/.oc-meta/meta.json")["data"], payload)
        self.drain()
        files.move("renamed/.oc-meta/meta.json", "renamed/.oc-meta/moved.json")
        self.assertEqual(files.read("renamed/.oc-meta/moved.json")["data"], payload)

    def check_wire_hidden_json(self, store):
        # Independent raw PUBLIC API evidence preserves real HTTP error text
        # when Store intentionally hides the original unknown-outcome cause.
        store.mkdir("content/desk/.oc-meta/probe")
        uri = store.config.root_uri + "/content/desk/.oc-meta/probe/meta.json"
        body = b'{"version":1,"state":"prepared"}'
        status, value = self.runtime.http("POST", "/api/v1/content/batch-write",
            key=self.runtime.key, payload={"root_uri": store.config.root_uri,
                "operations": [{"uri": uri, "mode": "create",
                                "content_base64": base64.b64encode(body).decode()}], "wait": False})
        self.assertEqual(status, 200, self.runtime.redact(json.dumps(value)))
        self.assertEqual(value["status"], "ok", self.runtime.redact(json.dumps(value)))
        self.assertEqual(store.read("content/desk/.oc-meta/probe/meta.json")["data"], body)

    def check_memory_global(self, store):
        self.memory_contract(store, MemoryRef("global", "MEMORY.md"))

    def check_memory_project(self, store):
        self.memory_contract(store, MemoryRef("project", "demo"))

    def memory_contract(self, store, ref):
        memory = OpenVikingMemoryRepository(store)
        appended = memory.append(ref, "真实 fixture memory", title="Live")
        first = memory.read(ref, byte_budget=4096)
        self.assertEqual(appended["appended_bytes"], first["bytes"])
        self.assertIn("真实 fixture memory", first["body"])
        self.assertFalse(first["truncated"])
        one = memory.append_under_heading(ref, "## ADR", "- unique fixture")
        two = OpenVikingMemoryRepository(OpenVikingStore(store.config)).append_under_heading(
            ref, "## ADR", "- unique fixture")
        self.assertFalse(one["deduped"])
        self.assertTrue(two["deduped"])
        self.assertEqual(two["appended_bytes"], 0)
        self.assertEqual(memory.read(ref, byte_budget=4096)["body"].count("- unique fixture"), 1)
        self.assertTrue(memory.read(ref, byte_budget=2)["truncated"])

    def check_task_context(self, store):
        tasks = OpenVikingTaskContextStorage(store)
        first = tasks.write("demo", "1", "notes.md", "initial", expected_etag=None)
        second = tasks.append("demo", "1", "notes.md", "next", title="Progress",
                              expected_etag=first["etag"])
        expected = b"initial\n\n## Progress\n\nnext\n"
        read = tasks.read("demo", "1", "notes.md", byte_budget=4096)
        self.assertEqual(read["content"].encode(), expected)
        self.assertEqual(read["etag"], second["etag"])
        self.assertEqual(store.read("content/memory/projects/demo/tasks/1/context/notes.md")["data"], expected)
        with self.assertRaisesRegex(RuntimeError, "etag mismatch"):
            tasks.append("demo", "1", "notes.md", "stale", title=None, expected_etag=first["etag"])
        self.assertEqual([r["name"] for r in tasks.list("demo", "1")["entries"]], ["notes.md"])

    def check_project_context(self, store):
        events, delegated = [], []
        desks = OpenVikingDeskFactory(store, "founder", audit=events.append)
        memory = OpenVikingMemoryRepository(store)
        projects = OpenVikingProjectContextStorage(store)

        def factory(principal, project, collection):
            delegated.append((principal, project, collection))
            if collection == "memory":
                return memory.project_context(principal, project, collection)
            if collection in ("notes", "resources"):
                return projects.project_context(principal, project, collection)
            return desks.project_context(principal, project, collection)

        def authorize(slug, write):
            if slug != "demo":
                raise PermissionError("project not authorized")
            return "member"

        local = self.runtime.directory / "durable"
        project = ProjectContextStorage(
            authorize=authorize, context_factory=factory, require_content_ready=store.require_ready)
        first = project.write("demo", "design/spec.md", "first", expected_etag=None)
        second = project.write("demo", "design/spec.md", "same Desk bytes", expected_etag=first["etag"])
        desk = desks.for_principal("founder")
        path = "projects/demo/documents/design/spec.md"
        self.assertEqual(desk.read(path)["data"], b"same Desk bytes")
        self.assertEqual(events[-1]["principal"], "member")
        desk.write(path, b"changed via Desk", expected_etag="sha256:" + second["etag"])
        self.assertEqual(project.read("demo", "design/spec.md", byte_budget=4096)["content"], "changed via Desk")
        with self.assertRaisesRegex(RuntimeError, "etag mismatch"):
            project.write("demo", "design/spec.md", "stale", expected_etag=first["etag"])
        project.write("demo", "memory/memory.md", "one source", expected_etag=None)
        ref = MemoryRef("project", "demo")
        self.assertEqual(memory.read(ref, byte_budget=4096)["body"], "one source")
        memory.append(ref, "next")
        content = project.read("demo", "memory/memory.md", byte_budget=4096)["content"]
        self.assertEqual(content, memory.read(ref, byte_budget=4096)["body"])
        self.assertEqual(content.encode(), store.read("content/memory/projects/demo/memory.md")["data"])
        OpenVikingTaskContextStorage(store).write("demo", "1", "notes.md", "task", expected_etag=None)
        self.assertNotIn("tasks", [r["name"] for r in project.list("demo", "memory")["entries"]])
        with self.assertRaises(PermissionError):
            project.read("demo", "memory/tasks/1/context/notes.md", byte_budget=4096)
        for collection in ("notes", "resources"):
            with self.subTest(collection=collection):
                path = collection + "/nested/evidence.md"
                first = project.write("demo", path, "initial", expected_etag=None)
                second = project.append("demo", path, "next", title="Progress",
                                        expected_etag=first["etag"])
                expected = b"initial\n\n## Progress\n\nnext\n"
                read = project.read("demo", path, byte_budget=4096)
                self.assertEqual(read["ref"], f"project://demo/context/{path}")
                self.assertEqual(read["content"].encode(), expected)
                self.assertEqual(read["etag"], second["etag"])
                self.assertEqual(store.read(f"content/projects/demo/{path}")["data"], expected)
                self.assertEqual([r["name"] for r in project.list("demo", collection + "/nested")["entries"]],
                                 ["evidence.md"])
                with self.assertRaisesRegex(RuntimeError, "etag mismatch"):
                    project.write("demo", path, "stale", expected_etag=first["etag"])
                with self.assertRaises(UnsafePath):
                    project.read("demo", collection + "/.oc-meta/private.md", byte_budget=4096)
                with self.assertRaises(PermissionError):
                    project.read("private", path, byte_budget=4096)
                self.assertEqual(project.read("demo", path, byte_budget=4096), read)
        self.assertTrue(delegated)
        self.assertTrue(all(p == "member" and slug == "demo" for p, slug, _ in delegated))
        self.assertFalse(local.exists(), "callback composition must not create a local DB/content mirror")

    def check_goal_context(self, store):
        goals = GoalContextStorage(store=store)
        first = goals.write("ship", "summary.md", "initial", expected_etag=None)
        second = goals.append("ship", "summary.md", "next", title="Progress",
                              expected_etag=first["etag"])
        expected = b"initial\n\n## Progress\n\nnext\n"
        reopened = GoalContextStorage(store=OpenVikingStore(store.config))
        read = reopened.read("ship", "summary.md", byte_budget=4096)
        self.assertEqual(read["ref"], "goal://ship/context/summary.md")
        self.assertEqual(read["content"].encode(), expected)
        self.assertEqual(read["etag"], second["etag"])
        self.assertEqual(store.read("content/goals/ship/context/summary.md")["data"], expected)
        self.assertEqual([r["name"] for r in reopened.list("ship")["entries"]], ["summary.md"])
        self.assertTrue(reopened.read("ship", "summary.md", byte_budget=2)["truncated"])
        with self.assertRaisesRegex(RuntimeError, "etag mismatch"):
            reopened.write("ship", "summary.md", "stale", expected_etag=first["etag"])
        with self.assertRaisesRegex(RuntimeError, "etag mismatch"):
            reopened.append("ship", "summary.md", "stale", title=None, expected_etag=first["etag"])
        for path in ("../escape.md", ".oc-meta/private.md", "nested/.abstract.md"):
            with self.subTest(path=path), self.assertRaises((UnsafePath, ValueError)):
                reopened.read("ship", path, byte_budget=4096)
        self.assertEqual(reopened.read("ship", "summary.md", byte_budget=4096), read)

    def check_directory_hash_budget(self, store):
        # This is the distinct aggregate 64 MiB P3 boundary, NOT another 8 MiB
        # per-file test. Use public Store writes for bulk fixture setup only.
        files = store.scope("content/desk")
        mib = 1024 * 1024
        chunk = bytes(range(256)) * (7 * mib // 256)
        for index in range(9):
            files.write(f"large/{index}.bin", chunk, create_only=True)
            # Public queue drain only between bulk fixture writes; business
            # scenarios above intentionally exercise normal immediate writes.
            self.drain()
        files.write("large/last.bin", chunk[:mib], create_only=True)
        self.drain()
        desk = self.desk(store)
        self.assertEqual(desk.stat("large")["size"], 64 * mib)
        files.write("large/over.bin", b"x", create_only=True)
        with self.assertRaises(DeskQuotaExceeded):
            desk.stat("large")
        with self.assertRaises(FileTooLarge):
            files.move("large", "too-large")
        self.assertEqual(files.stat("large", hash_content=False)["kind"], "directory")
        with self.assertRaises(FileNotFoundError):
            files.stat("too-large")
        # Rejected preflight must not poison future writes; never clear pending.
        files.write("still-writable.bin", b"ok", create_only=True)
        print("P3_BUDGET 64MiB=accepted 64MiB+1=stat/move-rejected pending-not-cleared", flush=True)

if __name__ == "__main__":
    unittest.main(verbosity=1)
