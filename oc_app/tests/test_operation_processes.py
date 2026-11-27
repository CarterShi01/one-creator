"""Real independent processes contend through the same Store and Operation."""

import json
from pathlib import Path
import queue
import subprocess
import sys
import tempfile
import threading
import unittest

from contexture import Principal
from contexture.core.principal import bound
from storage import FileConflict

from oc_app.kernel.failures import RevisionConflict
from oc_app.platform.change_operations import ChangeOperations, OperationConflict
from oc_app.platform.file_history import digest_of
from oc_app.tests.check_space import Space


ACTOR = Principal(
    subject="founder", client_id="same-test-client",
    claims={"credential_kind": "hand", "credential_id": "same-test-credential"},
)
NOW = "2026-11-26T12:00:00Z"
ETAG = digest_of(b"seed\n").removeprefix("sha256:")


def operations(space):
    def authorize(path, action):
        if path != "projects/demo" and not path.startswith("projects/demo/"):
            raise PermissionError("test Project scope required")
    return ChangeOperations(
        history=space.history, tenant_id="test", project_api=space.projects,
        authorize=authorize, clock=lambda: NOW,
    )


def worker():
    root, operation_id, key, action, body = sys.argv[1:]
    space = Space(Path(root))
    api = operations(space)
    try:
        with bound(ACTOR):
            current = space.projects.read_resource("project://demo", ref="resources/race.md")
            print(json.dumps({"ready": True, "etag": current["etag"]}), flush=True)
            if sys.stdin.readline().strip() != "go":
                raise RuntimeError("parent did not release the explicit process barrier")
            try:
                value = api.apply(
                    operation_id, key, action, "demo", "resources/race.md",
                    body=body, expected_etag=ETAG,
                )
            except (FileConflict, OperationConflict, RevisionConflict) as error:
                print(json.dumps({"status": "conflict", "type": type(error).__name__}), flush=True)
            else:
                print(json.dumps({"status": "ok", "replayed": value.get("replayed") is True}), flush=True)
    finally:
        space.repository.factory.close_pooled()


class OperationProcessTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(
            prefix="oc-operation-process-", dir=str(Path(tempfile.gettempdir()).resolve()),
        )
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.space = Space(self.root)
        self.addCleanup(self.space.repository.factory.close_pooled)
        self.space.project("demo")
        self.space.projects.write_resource("project://demo", ref="resources/race.md", body="seed\n")
        self.api = operations(self.space)

    def race(self, operation_id, *, same_key=False, action="write"):
        ready = queue.Queue()
        children = []
        for index in range(2):
            key = "same-call" if same_key else f"edit-{index}"
            body = "once\n" if same_key else f"writer-{index}\n"
            child = subprocess.Popen(
                [sys.executable, "-X", "utf8", "-c",
                 "from oc_app.tests.test_operation_processes import worker; worker()",
                 str(self.root), operation_id, key, action, body],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                text=True, encoding="utf-8",
            )
            children.append(child)
            threading.Thread(target=lambda process=child: ready.put(
                (process, process.stdout.readline())), daemon=True).start()
        try:
            for _ in children:
                _, line = ready.get(timeout=30)
                self.assertTrue(json.loads(line)["ready"])
            for child in children:
                child.stdin.write("go\n")
                child.stdin.flush()
            results = []
            for child in children:
                output, error = child.communicate(timeout=30)
                self.assertEqual(child.returncode, 0, error)
                results.append(json.loads(output.strip().splitlines()[-1]))
            return results
        finally:
            for child in children:
                if child.poll() is None:
                    child.kill()
                    child.wait(timeout=10)
                for stream in (child.stdin, child.stdout, child.stderr):
                    if stream is not None:
                        stream.close()

    def test_competing_processes_do_not_both_replace_the_same_etag(self):
        with bound(ACTOR):
            operation = self.api.begin("Concurrent CAS", ["projects/demo"])["id"]
            results = self.race(operation)
            self.assertEqual(sorted(row["status"] for row in results), ["conflict", "ok"])
            finished = self.api.finish(operation)
            self.assertEqual(finished["status"], "partial")
            detail = self.api.operation(operation)
            self.assertEqual(len([row for row in detail["mutations"] if row["state"] == "committed"]), 1)

    def test_same_call_key_across_processes_never_appends_twice(self):
        with bound(ACTOR):
            operation = self.api.begin("Concurrent retry", ["projects/demo"])["id"]
            results = self.race(operation, same_key=True, action="append")
            self.assertTrue(any(row["status"] == "ok" for row in results))
            replay = self.api.apply(
                operation, "same-call", "append", "demo", "resources/race.md",
                body="once\n", expected_etag=ETAG,
            )
            self.assertTrue(replay["replayed"])
            content = self.space.projects.read_resource("project://demo", ref="resources/race.md")
            self.assertEqual(content["content"], "seed\n\nonce\n")
            self.assertEqual(self.api.finish(operation)["status"], "completed")


if __name__ == "__main__":
    unittest.main()
