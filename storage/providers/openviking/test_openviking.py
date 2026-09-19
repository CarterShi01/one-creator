"""Isolated original-shape HTTP contract/failure tests; no real OV or secrets.

Run: uv run --python 3.14 python -m unittest storage.providers.openviking.test_openviking -v
"""

import base64
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import hashlib
import json
import multiprocessing
from pathlib import Path
import socket
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from storage.adapters.filesystem import UnsafePath
from storage.files import FileStore, FileLockOrderError
from . import (MAX_FILE_BYTES, FileConflict, FileTooLarge, OpenVikingClient,
               OpenVikingConfig, OpenVikingHTTPError, OpenVikingNotReady,
               OpenVikingProtocolError, OpenVikingStore, OpenVikingUnknownOutcome)

ROOT = "viking://resources/oc-content"
FAKE_KEY = "isolated-test-key-not-a-secret"


def _cas_worker(config, revision, queue):
    store = OpenVikingStore(config).scope("desk")
    try:
        store.write("race", b"winner", expected_etag=revision)
        queue.put("ok")
    except FileConflict:
        queue.put("conflict")


class FakeOV:
    """HTTP boundary double, not an SDK mock; recognizes only the pinned routes."""

    def __init__(self):
        self.nodes = {"viking://resources": None}
        self.revisions = {"viking://resources": 1}
        self.requests = []
        self.fault = None
        self.faults = []
        self.extra_rows = []
        self.release = threading.Event()
        self.guard = threading.RLock()
        fixture = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                fixture.handle(self)

            do_POST = do_GET
            do_DELETE = do_GET

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def close(self):
        self.release.set()
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()

    @property
    def endpoint(self):
        return f"http://127.0.0.1:{self.server.server_port}"

    def put(self, uri, data):
        self.nodes[uri] = data
        self.revisions[uri] = self.revisions.get(uri, 0) + 1

    def row(self, uri):
        data = self.nodes[uri]
        return {"uri": uri, "name": uri.rsplit("/", 1)[-1], "isDir": data is None,
                "size": len(data) if data is not None else 0,
                "modTime": f"2026-09-17T01:02:03.{self.revisions[uri]:09d}+00:00",
                "meta": {"Content": {"local_path": "opaque-never-return-this"}}}

    def response(self, handler, result=None, *, status=200, raw=None, location=None):
        data = raw if raw is not None else json.dumps({"status": "ok", "result": result}).encode()
        handler.send_response(status)
        handler.send_header("Content-Length", str(len(data)))
        if location:
            handler.send_header("Location", location)
        handler.end_headers()
        try:
            handler.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def handle(self, handler):
        url = urlsplit(handler.path)
        query = {key: value[0] for key, value in parse_qs(url.query).items()}
        payload = json.loads(handler.rfile.read(int(handler.headers["Content-Length"]))) if handler.headers.get("Content-Length") else None
        mutation = handler.command in ("POST", "DELETE")
        with self.guard:
            self.requests.append((handler.command, url.path, query, payload,
                                  handler.headers.get("X-API-Key") == FAKE_KEY))
            fault = (self.faults.pop(0) if self.faults else self.fault) if mutation else None
            if fault:
                self.fault = None
            if fault in ("401", "redirect"):
                self.response(handler, status=401 if fault == "401" else 307,
                              raw=FAKE_KEY.encode(), location=self.endpoint + "/credential-sink")
                return
            uri = query.get("uri", (payload or {}).get("uri"))
            if isinstance(fault, dict) and not fault.get("after"):
                self.response(handler, status=fault.get("status", 409),
                              raw=fault.get("raw", json.dumps(fault.get("envelope")).encode()))
                return
            try:
                if handler.command == "GET" and url.path == "/api/v1/fs/stat":
                    result = self.row(uri)
                elif handler.command == "GET" and url.path == "/api/v1/content/download":
                    self.response(handler, raw=self.nodes[uri])
                    return
                elif handler.command == "GET" and url.path == "/api/v1/fs/ls":
                    if uri not in self.nodes:
                        raise KeyError
                    result = [self.row(key) for key in sorted(self.nodes)
                              if key.startswith(uri + "/") and "/" not in key[len(uri) + 1:]]
                    result = self.extra_rows + result
                    offset = int(query["offset"])
                    result = result[offset:offset + int(query["node_limit"])]
                elif handler.command == "POST" and url.path == "/api/v1/fs/mkdir":
                    self.put(uri, None)
                    result = {"uri": uri}
                elif handler.command == "POST" and url.path == "/api/v1/content/batch-write":
                    assert set(payload) == {"root_uri", "operations", "wait"}
                    assert payload["wait"] is False
                    assert len(payload["operations"]) == 1
                    op = payload["operations"][0]
                    assert set(op) == {"uri", "mode", "content_base64"}
                    uri = op["uri"]
                    assert payload["root_uri"] == uri.rpartition("/")[0]
                    assert payload["root_uri"] == ROOT or payload["root_uri"].startswith(ROOT + "/")
                    assert payload["root_uri"] in self.nodes and self.nodes[payload["root_uri"]] is None
                    data = base64.b64decode(op["content_base64"], validate=True)
                    assert len(data) <= MAX_FILE_BYTES
                    assert op["mode"] in ("upsert", "create")
                    if op["mode"] == "create" and uri in self.nodes:
                        self.response(handler, status=409)
                        return
                    assert uri.rpartition("/")[0] in self.nodes
                    self.put(uri, b"wrong" if fault == "corrupt" else data)
                    result = {"root_uri": payload["root_uri"], "created": [uri], "updated": [], "unchanged": [], "queue_status": "queued"}
                elif handler.command == "POST" and url.path == "/api/v1/fs/mv":
                    assert set(payload) == {"from_uri", "to_uri"}
                    source, target = payload["from_uri"], payload["to_uri"]
                    assert source in self.nodes and target not in self.nodes
                    for key in list(self.nodes):
                        if key == source or key.startswith(source + "/"):
                            self.put(target + key[len(source):], self.nodes.pop(key))
                    result = {"from": source, "to": target}
                elif handler.command == "DELETE" and url.path == "/api/v1/fs":
                    children = [key for key in self.nodes if key.startswith(uri + "/")]
                    if children and query["recursive"] != "true":
                        self.response(handler, status=400)
                        return
                    for key in [uri] + children:
                        del self.nodes[key]
                    result = {"uri": uri}
                else:
                    self.response(handler, status=404)
                    return
            except KeyError:
                self.response(handler, status=404)
                return
        if fault == "timeout":
            self.release.wait(5)
        if fault == "disconnect":
            handler.connection.shutdown(socket.SHUT_RDWR)
            handler.connection.close()
            return
        if isinstance(fault, dict):
            self.response(handler, status=fault.get("status", 409),
                          raw=fault.get("raw", json.dumps(fault.get("envelope")).encode()))
        elif fault in ("500", "partial400"):
            self.response(handler, status=500 if fault == "500" else 400, raw=FAKE_KEY.encode())
        else:
            self.response(handler, result)


class ProviderTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.http = FakeOV()
        self.addCleanup(self.http.close)
        self.config = OpenVikingConfig(self.http.endpoint, FAKE_KEY, ROOT, Path(self.temp.name) / "coord", timeout=2)
        self.store = OpenVikingStore(self.config)

    def active(self):
        self.store.initialize()
        return self.store

    def mutation_count(self):
        return sum(row[0] in ("POST", "DELETE") for row in self.http.requests)

    def pending(self):
        return json.loads(FileStore(self.config.coordination_dir).read("pending.json")["data"])

    def busy(self, resource=ROOT, *, retryable=True, status=409, after=False):
        return {"status": status, "after": after, "envelope": {"status": "error", "error": {
            "code": "CONFLICT", "message": FAKE_KEY,
            "details": {"conflict_type": "path_busy", "retryable": retryable,
                        "resource": resource, "upstream_message": FAKE_KEY, "credential": FAKE_KEY}}}}

    def assert_no_pending(self):
        self.assertFalse((Path(self.config.coordination_dir) / "pending.json").exists())

    def test_batch_root_is_existing_target_parent_including_flat_and_scope(self):
        store = self.active()
        store.write("flat", b"flat")
        store.scope("desk").scope("alice").write("nested/file", b"nested")
        requests = [row[3] for row in self.http.requests if row[1].endswith("/batch-write")]
        self.assertEqual([row["root_uri"] for row in requests], [ROOT, ROOT + "/desk/alice/nested"])
        before = len(self.http.requests)
        for uri in (ROOT, ROOT + "-sibling/file", ROOT + "/../file"):
            with self.assertRaises(ValueError):
                store.client.batch_write(uri, b"invalid")
        self.assertEqual(len(self.http.requests), before)

    def test_busy_then_pass_preserves_pending_payload_and_lock(self):
        store = self.active().scope("desk")
        store.mkdir("parent")
        self.http.faults = [self.busy(ROOT + "/desk/parent") for _ in range(3)]
        original = store.client.batch_write
        records, deadlines, blocked = [], [], []
        def send(uri, data, **kwargs):
            records.append(self.pending())
            deadlines.append(kwargs["_deadline"])
            return original(uri, data, **kwargs)
        # An independent caller cannot enter even during retry waits.
        entered, started = threading.Event(), threading.Event()
        def other():
            started.set()
            with OpenVikingStore(self.config).locked():
                entered.set()
        original_wait = threading.Event.wait
        def pause(event, timeout=None):
            if timeout == 0.1:
                blocked.append(not entered.is_set())
            return original_wait(event, timeout)
        with ThreadPoolExecutor(max_workers=1) as pool:
            with store.locked():
                future = pool.submit(other)
                self.assertTrue(started.wait(2))
                with patch.object(store.client, "batch_write", side_effect=send), \
                        patch("storage.providers.openviking.store.Event.wait", new=pause):
                    store.write("parent/file", b"value", create_only=True)
                self.assertFalse(entered.is_set())
            future.result(timeout=2)
        self.assertEqual(len(records), 4)
        self.assertTrue(all(row == records[0] for row in records))
        self.assertEqual(len(set(deadlines)), 1)
        self.assertEqual(blocked, [True] * 3)
        payloads = [row[3] for row in self.http.requests if row[1].endswith("/batch-write")]
        self.assertTrue(all(row == payloads[0] for row in payloads))
        self.assertEqual(self.http.revisions[ROOT + "/desk/parent/file"], 1)
        self.assert_no_pending()

    def test_persistent_busy_attempt_bound_clears_pending_and_allows_next(self):
        store = self.active()
        self.http.faults = [self.busy() for _ in range(10)]
        before = self.mutation_count()
        with self.assertRaises(OpenVikingHTTPError) as caught:
            store.write("x", b"not-written")
        self.assertTrue(caught.exception.busy_before_write)
        self.assertTrue(caught.exception.definitely_not_written)
        self.assertEqual(self.mutation_count() - before, 10)
        self.assertNotIn(ROOT + "/x", self.http.nodes)
        self.assert_no_pending()
        store.write("x", b"next")

    def test_busy_retry_deadline_not_a_fresh_timeout_per_attempt(self):
        self.config = replace(self.config, timeout=0.25)
        self.store = OpenVikingStore(self.config)
        store = self.active()
        self.http.faults = [self.busy() for _ in range(10)]
        before = self.mutation_count()
        started = time.monotonic()
        with self.assertRaises(OpenVikingHTTPError) as caught:
            store.write("x", b"not-written")
        self.assertTrue(caught.exception.busy_before_write)
        self.assertLessEqual(self.mutation_count() - before, 3)
        self.assertLess(time.monotonic() - started, 0.6)
        self.assert_no_pending()

    def test_client_never_retries_and_error_contains_only_safe_fields(self):
        store = self.active()
        self.http.fault = self.busy()
        before = self.mutation_count()
        with self.assertRaises(OpenVikingHTTPError) as caught:
            store.client.batch_write(ROOT + "/x", b"body")
        exc = caught.exception
        self.assertTrue(exc.busy_before_write)
        self.assertEqual(self.mutation_count() - before, 1)
        for output in (str(exc), repr(exc), repr(vars(exc))):
            self.assertNotIn(FAKE_KEY, output)
            self.assertNotIn(ROOT, output)
        self.assertEqual(set(vars(exc)), {"status", "code", "conflict_type", "retryable",
                                         "resource_matches", "busy_before_write", "definitely_not_written"})

    def test_busy_evidence_requires_exact_route_method_and_single_operation(self):
        client = self.store.client
        payload = {"root_uri": ROOT, "operations": [{"uri": ROOT + "/x", "mode": "upsert",
                   "content_base64": "eA=="}], "wait": False}
        evidence = json.dumps(self.busy()["envelope"]).encode()
        for method, route, body in (
            ("GET", "/api/v1/content/batch-write", payload),
            ("POST", "/api/v1/fs/mkdir", payload),
            ("DELETE", "/api/v1/fs", payload),
            ("POST", "/api/v1/content/batch-write/", payload),
            ("POST", "/api/v1/content/batch-write", dict(payload, operations=[])),
            ("POST", "/api/v1/content/batch-write", dict(payload, operations=payload["operations"] * 2)),
            ("POST", "/api/v1/content/batch-write", dict(payload, root_uri="viking://resources")),
            ("POST", "/api/v1/content/batch-write", dict(payload, wait=True)),
        ):
            with self.subTest(method=method, route=route, body=body):
                exc = client._http_error(409, evidence, method, route, body)
                self.assertFalse(exc.busy_before_write)
                self.assertFalse(exc.definitely_not_written)

    def test_unproven_conflicts_and_partial_busy_remain_unknown(self):
        faults = [self.busy(retryable=False), self.busy(retryable=1), self.busy(retryable="true"),
                  self.busy(resource=ROOT + "/x", after=True), self.busy(resource=ROOT + "/"),
                  self.busy(status=400, after=True)]
        for change in ({"code": "UNKNOWN"}, {"details": {}}, {"details": {"conflict_type": "git_ref_cas",
                       "retryable": True, "resource": ROOT}}, {"code": FAKE_KEY}):
            fault = self.busy()
            fault["envelope"]["error"].update(change)
            faults.append(fault)
        for index, fault in enumerate(faults):
            with self.subTest(index=index):
                store = OpenVikingStore(replace(self.config, coordination_dir=Path(self.temp.name) / str(index)))
                store.initialize()
                self.http.fault = fault
                before = self.mutation_count()
                with self.assertRaises(OpenVikingUnknownOutcome):
                    store.write("x", b"possible-partial")
                self.assertEqual(self.mutation_count() - before, 1)
                self.assertEqual(store._record("pending.json")["state"], "unknown")

    def test_busy_then_transport_failure_is_unknown_not_safe_busy(self):
        store = self.active()
        self.http.faults = [self.busy(), "disconnect"]
        before = self.mutation_count()
        with self.assertRaises(OpenVikingUnknownOutcome):
            store.write("x", b"persisted")
        self.assertEqual(self.mutation_count() - before, 2)
        self.assertEqual(self.pending()["state"], "unknown")
        self.assertEqual(store.read("x")["data"], b"persisted")

    def test_busy_during_verification_is_unknown_and_never_replayed(self):
        store = self.active()
        original = store.client.stat
        def stat(uri):
            if uri in self.http.nodes and self.http.nodes[uri] == b"persisted":
                self.http.fault = None
                raise store.client._http_error(409, json.dumps(self.busy()["envelope"]).encode(),
                                              "GET", "/api/v1/fs/stat", None)
            return original(uri)
        before = self.mutation_count()
        with patch.object(store.client, "stat", side_effect=stat), self.assertRaises(OpenVikingUnknownOutcome):
            store.write("x", b"persisted")
        self.assertEqual(self.mutation_count() - before, 1)
        self.assertEqual(self.pending()["phase"], "verify")

    def test_partial_move_path_busy_cannot_be_replayed(self):
        store = self.active()
        store.write("source", b"persisted")
        self.http.fault = self.busy(after=True)
        before = self.mutation_count()
        with self.assertRaises(OpenVikingUnknownOutcome):
            store.move("source", "target")
        self.assertEqual(self.mutation_count() - before, 1)
        self.assertEqual(store.read("target")["data"], b"persisted")
        self.assertEqual(self.pending()["state"], "unknown")

    def test_error_envelopes_are_bounded_malformed_or_oversized_not_retryable(self):
        store = self.active()
        evidence = json.dumps(self.busy()["envelope"]).encode()
        for data in (evidence + b" " * (32 * 1024), evidence[:-1], b"[1]", b"null", b"\xff", b"[" * 2000):
            self.http.fault = {"raw": data}
            before = self.mutation_count()
            with self.assertRaises(OpenVikingHTTPError) as caught:
                store.client.batch_write(ROOT + "/x", b"body")
            self.assertFalse(caught.exception.busy_before_write)
            self.assertEqual(self.mutation_count() - before, 1)
            self.assertNotIn(FAKE_KEY, repr(vars(caught.exception)))

    def test_cold_no_io_and_no_environment_discovery(self):
        with patch.dict("os.environ", {"OC_CONTENT_PROVIDER": "openviking", "OC_OPENVIKING_API_KEY": "do-not-use", "HTTP_PROXY": "http://bad.invalid"}), \
                patch("http.client.HTTPConnection", side_effect=AssertionError("network")), \
                patch.object(Path, "open", side_effect=AssertionError("file")), \
                patch.object(FileStore, "initialize", side_effect=AssertionError("initialize")):
            store = OpenVikingStore(self.config).scope("desk").scope("project")
            self.assertEqual(store.prefix, "desk/project")
            self.assertEqual(store.client.config.api_key, FAKE_KEY)
        self.assertFalse(Path(self.config.coordination_dir).exists())
        self.assertNotIn(FAKE_KEY, repr(self.config))
        self.assertEqual(self.http.requests, [])

    def test_explicit_environment_selection(self):
        with self.assertRaisesRegex(ValueError, "incomplete"):
            OpenVikingConfig.from_env({})
        with self.assertRaisesRegex(ValueError, "retired"):
            OpenVikingConfig.from_env({"OC_CONTENT_PROVIDER": "local", "OC_OPENVIKING_API_KEY": "ignored"})
        for env in ({"OC_CONTENT_PROVIDER": "bad"}, {"OC_CONTENT_PROVIDER": "openviking"}):
            with self.assertRaises(ValueError):
                OpenVikingConfig.from_env(env)
        env = dict(zip(("OC_OPENVIKING_URL", "OC_OPENVIKING_API_KEY", "OC_OPENVIKING_ROOT_URI", "OC_OPENVIKING_COORDINATION_DIR"),
                       (self.config.endpoint, FAKE_KEY, ROOT, str(self.config.coordination_dir))))
        env["OC_CONTENT_PROVIDER"] = "openviking"
        self.assertEqual(OpenVikingConfig.from_env(env).api_key, FAKE_KEY)

    def test_config_boundaries(self):
        for endpoint in ("http://example.com", "http://8.8.8.8", "https://user:password@example.com",
                         "https://example.com?q=x", "https://example.com#x", "https://example.com/api",
                         "http://0.0.0.0", "http://169.254.169.254", "https://example.com\\evil"):
            with self.subTest(endpoint=endpoint), self.assertRaises(ValueError):
                replace(self.config, endpoint=endpoint).validate()
        for endpoint in ("https://example.com", "http://localhost:1234", "http://10.0.0.2", "http://[::1]:1234", "http://[fd00::1]"):
            replace(self.config, endpoint=endpoint).validate()
        for root in ("viking://resources", "viking://user/me/resources/x", "viking://temp/x",
                     ROOT + "/../x", ROOT + "/%252e%252e", ROOT + "/.abstract.md"):
            with self.subTest(root=root), self.assertRaises(ValueError):
                replace(self.config, root_uri=root).validate()
        for size in (0, -1, True, MAX_FILE_BYTES + 1):
            with self.assertRaises(ValueError):
                replace(self.config, max_file_bytes=size).validate()
        for timeout in (0, float("nan"), float("inf"), True):
            with self.assertRaises(ValueError):
                replace(self.config, timeout=timeout).validate()

    def test_no_implicit_activation(self):
        for action in (lambda: self.store.read("x"), lambda: self.store.write("x", b"x"),
                       lambda: self.store.list(), lambda: self.store.mkdir("x")):
            with self.assertRaises(OpenVikingNotReady):
                action()
        self.assertFalse(Path(self.config.coordination_dir).exists())
        self.assertEqual(self.http.requests, [])

    def test_activation_identity_and_no_fake_activation_on_network_error(self):
        self.http.fault = "500"
        with self.assertRaises(OpenVikingUnknownOutcome):
            self.store.initialize()
        self.assertFalse((Path(self.config.coordination_dir) / "binding.json").exists())
        self.assertEqual(self.pending()["state"], "unknown")
        with self.assertRaises(OpenVikingUnknownOutcome):
            self.store.initialize()

    def test_binding_pins_endpoint_root_and_initialization_is_idempotent(self):
        self.active()
        count = self.mutation_count()
        self.store.initialize()
        self.assertEqual(self.mutation_count(), count)
        self.assertNotIn(FAKE_KEY, (Path(self.config.coordination_dir) / "binding.json").read_text())
        requests = len(self.http.requests)
        _fake_api_key = "different-fake-account-key-not-a-secret"
        for config in (replace(self.config, root_uri=ROOT + "-other"), replace(self.config, endpoint="http://127.0.0.1:1"),
                       replace(self.config, api_key=_fake_api_key)):
            other = OpenVikingStore(config)
            with self.assertRaises(OpenVikingNotReady):
                other.require_ready()
            with self.assertRaises(OpenVikingNotReady):
                other.initialize()
            with self.assertRaises(OpenVikingNotReady):
                other.write("wrong-account", b"must-not-send")
        self.assertEqual(len(self.http.requests), requests)

    def test_endpoint_trailing_slash_normalized_and_require_ready_local_only(self):
        self.active()
        trailing = replace(self.config, endpoint=self.http.endpoint + "/")
        store = OpenVikingStore(trailing)
        self.assertEqual(trailing.validate().endpoint, self.http.endpoint)
        self.assertEqual(store.config.endpoint, self.http.endpoint)
        self.assertEqual(store.client.config.endpoint, self.http.endpoint)
        requests = len(self.http.requests)
        store.require_ready()
        self.assertEqual(len(self.http.requests), requests)
        store.write("normalized", b"works")
        self.assertFalse(any("//api" in row[1] for row in self.http.requests))

    def test_legacy_binding_without_credential_requires_controlled_reactivation(self):
        self.active()
        binding = self.store._record("binding.json")
        del binding["identity"]["credential_sha256"]
        self.store._save("binding.json", binding)
        requests = len(self.http.requests)
        with self.assertRaises(OpenVikingNotReady):
            self.store.require_ready()
        with self.assertRaises(OpenVikingNotReady):
            self.store.initialize()
        self.assertEqual(len(self.http.requests), requests)

    def test_raw_bytes_hash_budget_and_precise_metadata(self):
        store = self.active().scope("desk")
        data = b"\x00\xff\xfe\r\n\r\nlast\x80"
        row = store.write("folder/file.bin", data)
        read = store.read("folder/file.bin", byte_budget=3)
        self.assertEqual(read["data"], data[:3])
        self.assertEqual(read["size"], len(data))
        self.assertTrue(read["truncated"])
        self.assertEqual(row["etag"], "sha256:" + hashlib.sha256(data).hexdigest())
        self.assertEqual(read["etag"], row["etag"])
        self.assertEqual(read["mtime_ns"] % 1_000_000_000, 1)
        self.assertEqual(store.read("folder/file.bin")["data"], data)
        self.assertNotIn("meta", row)
        self.assertNotIn("opaque-never-return-this", repr(row))
        self.assertFalse((Path(self.config.coordination_dir) / "pending.json").exists())
        self.assertTrue(all(request[4] for request in self.http.requests))
        self.assertFalse(any(request[1] == "/api/v1/content/read" for request in self.http.requests))

    def test_empty_and_exact_eight_mib_and_preflight_limits(self):
        store = self.active()
        self.assertEqual(store.write("empty", b"")["size"], 0)
        data = b"\xff" * MAX_FILE_BYTES
        self.assertEqual(store.write("max", data)["size"], MAX_FILE_BYTES)
        self.assertEqual(store.read("max", byte_budget=0)["etag"], "sha256:" + hashlib.sha256(data).hexdigest())
        requests = len(self.http.requests)
        for call in (lambda: store.write("too-big", data + b"x"),
                     lambda: store.write("small-owner-limit", b"abc", max_bytes=2),
                     lambda: store.client.batch_write(ROOT + "/too-big", data + b"x")):
            with self.assertRaises(FileTooLarge):
                call()
        self.assertEqual(len(self.http.requests), requests)
        with self.assertRaises(TypeError):
            store.write("text", "owner-must-encode")

    def test_unsafe_paths_scopes_and_internal_filter(self):
        store = self.active()
        requests = len(self.http.requests)
        for path in ("..", "a/../b", "/absolute", "a//b", "a\\b", "a%2fb", "a%252fb",
                     "a?b", "a#b", "viking://resources/other", ".abstract.md", ".oc-storage/x", "a/\x00"):
            with self.subTest(path=path), self.assertRaises(UnsafePath):
                store.write(path, b"x")
        self.assertEqual(len(self.http.requests), requests)
        store.write(".oc-meta/owner-receipt", b"opaque-owner-format")
        store.write("visible", b"visible")
        self.http.put(ROOT + "/.abstract.md", b"provider summary")
        self.assertEqual([row["name"] for row in store.list()], ["visible"])
        self.assertEqual(store.read(".oc-meta/owner-receipt")["data"], b"opaque-owner-format")
        with self.assertRaises(ValueError):
            store.client.download("viking://resources/sibling/file")

    def test_shallow_listing_limit_hash_opt_in_and_missing_not_empty(self):
        store = self.active()
        store.write("a", b"a")
        store.write("b/deep", b"b")
        before = sum(row[1].endswith("/download") for row in self.http.requests)
        rows = store.list()
        self.assertEqual([row["path"] for row in rows], ["a", "b"])
        self.assertTrue(all(row["etag"] is None for row in rows))
        self.assertEqual(sum(row[1].endswith("/download") for row in self.http.requests), before)
        self.assertEqual(len(store.list(limit=1)), 1)
        self.assertIsNotNone(store.list(hash_content=True)[0]["etag"])
        with self.assertRaises(FileNotFoundError):
            store.list("missing")
        request = next(row for row in self.http.requests if row[1].endswith("/ls"))
        self.assertEqual(request[2]["recursive"], "false")
        self.assertEqual(request[2]["output"], "original")

    def test_remote_listing_escape_is_rejected(self):
        store = self.active()
        self.http.extra_rows = [{"name": "escape", "uri": "viking://resources/elsewhere",
                                 "isDir": False, "size": 0, "modTime": "2026-09-17T01:02:03Z"}]
        with self.assertRaises(OpenVikingProtocolError):
            store.list()

    def test_cas_create_only_and_none_unconditional(self):
        store = self.active()
        first = store.write("x", b"a", create_only=True)
        count = self.mutation_count()
        with self.assertRaises(FileExistsError):
            store.write("x", b"b", create_only=True)
        with self.assertRaises(FileConflict):
            store.write("x", b"b", expected_etag="sha256:stale")
        with self.assertRaises(FileConflict):
            store.write("missing", b"b", expected_etag=first["etag"])
        self.assertEqual(self.mutation_count(), count)
        store.write("x", b"b", expected_etag=first["etag"])
        store.write("x", b"c", expected_etag=None)
        self.assertEqual(store.read("x")["data"], b"c")

    def test_shared_scope_state_and_nested_locks(self):
        store = self.active()
        a, b = store.scope("a"), store.scope("b")
        self.assertIs(a.client, b.client)
        self.assertIs(a._coord, b._coord)
        with a.locked(create=True):
            a.write("file", b"a")
            b.write("file", b"b")
            self.assertEqual(b.read("file")["data"], b"b")
        with a.locked(shared=True), self.assertRaises(FileLockOrderError):
            a.write("file", b"cannot-upgrade")

    def test_thread_cas_serialization(self):
        store = self.active().scope("desk")
        revision = store.write("race", b"initial")["etag"]
        barrier = threading.Barrier(6)

        def writer(index):
            sibling = OpenVikingStore(self.config).scope("desk")
            barrier.wait()
            try:
                sibling.write("race", str(index).encode(), expected_etag=revision)
                return "ok"
            except FileConflict:
                return "conflict"

        with ThreadPoolExecutor(max_workers=6) as executor:
            outcomes = list(executor.map(writer, range(6)))
        self.assertEqual(outcomes.count("ok"), 1)
        self.assertEqual(outcomes.count("conflict"), 5)

    def test_process_cas_serialization(self):
        store = self.active().scope("desk")
        revision = store.write("race", b"initial")["etag"]
        context = multiprocessing.get_context("spawn")
        queue = context.Queue()
        processes = [context.Process(target=_cas_worker, args=(self.config, revision, queue)) for _ in range(3)]
        try:
            for process in processes:
                process.start()
            results = [queue.get(timeout=30) for _ in processes]
            self.assertEqual(sorted(results), ["conflict", "conflict", "ok"])
            for process in processes:
                process.join(10)
                self.assertEqual(process.exitcode, 0)
        finally:
            for process in processes:
                if process.is_alive():
                    process.terminate()
                    process.join()
            queue.close()

    def test_pending_precedes_request_without_body_or_key(self):
        store = self.active()
        original = store.client.batch_write

        def inspect(uri, data, **kwargs):
            pending = self.pending()
            self.assertEqual(pending["state"], "pending")
            self.assertEqual(pending["operation"], "write")
            self.assertNotIn(FAKE_KEY, repr(pending))
            self.assertNotIn("unique-body", repr(pending))
            self.assertEqual(pending["before"], [{"kind": "absent"}])
            self.assertEqual(pending["after"], [{"kind": "file", "size": len(data),
                             "sha256": hashlib.sha256(data).hexdigest()}])
            self.assertEqual(pending["identity"]["credential_sha256"], hashlib.sha256(FAKE_KEY.encode()).hexdigest())
            return original(uri, data, **kwargs)

        with patch.object(store.client, "batch_write", side_effect=inspect):
            store.write("x", b"unique-body")

    def assert_unknown(self, fault):
        store = self.active()
        self.http.fault = fault
        before = self.mutation_count()
        with self.assertRaises(OpenVikingUnknownOutcome) as caught:
            store.write("x", b"persisted")
        self.assertNotIn(FAKE_KEY, str(caught.exception))
        self.assertEqual(self.mutation_count(), before + 1)
        self.assertEqual(self.pending()["state"], "unknown")
        self.assertNotIn(FAKE_KEY, repr(self.pending()))
        self.assertEqual(store.read("x")["data"], b"wrong" if fault == "corrupt" else b"persisted")
        other = OpenVikingStore(self.config).scope("other")
        for action in (lambda: other.write("x", b"blocked"), lambda: other.mkdir("x"),
                       lambda: store.delete("x"), lambda: store.move("x", "y")):
            with self.assertRaises(OpenVikingUnknownOutcome):
                action()
        self.assertEqual(self.mutation_count(), before + 1)

    def test_server_500_unknown(self):
        self.assert_unknown("500")

    def test_transport_disconnect_unknown(self):
        self.assert_unknown("disconnect")

    def test_possible_partial_400_remains_unknown(self):
        self.assert_unknown("partial400")

    def test_readback_mismatch_unknown(self):
        self.assert_unknown("corrupt")

    def test_timeout_unknown_never_retries(self):
        self.config = replace(self.config, timeout=0.1)
        self.store = OpenVikingStore(self.config)
        self.assert_unknown("timeout")
        self.http.release.set()

    def test_authentication_rejection_can_clear_pending(self):
        store = self.active()
        self.http.fault = "401"
        with self.assertRaises(OpenVikingHTTPError) as caught:
            store.write("x", b"body")
        self.assertEqual(caught.exception.status, 401)
        self.assertNotIn(FAKE_KEY, str(caught.exception))
        self.assertFalse((Path(self.config.coordination_dir) / "pending.json").exists())
        store.write("x", b"valid-next-operation")

    def test_redirect_not_followed_or_retried(self):
        store = self.active()
        self.http.fault = "redirect"
        before = self.mutation_count()
        with self.assertRaises(OpenVikingUnknownOutcome):
            store.write("x", b"body")
        self.assertEqual(self.mutation_count(), before + 1)
        self.assertFalse(any(row[1] == "/credential-sink" for row in self.http.requests))

    def test_move_no_overwrite_verified_directory_and_delete(self):
        store = self.active()
        row = store.write("source/a", b"a")
        store.write("source/nested/b", b"b")
        store.write("occupied", b"never-overwrite")
        with self.assertRaises(FileExistsError):
            store.move("source/a", "occupied")
        with self.assertRaises(FileConflict):
            store.move("source/a", "new", expected_etag="sha256:stale")
        store.move("source/a", "new", expected_etag=row["etag"])
        self.assertEqual(store.read("new")["data"], b"a")
        store.move("source", "destination")
        self.assertEqual(store.read("destination/nested/b")["data"], b"b")
        store.delete("destination", recursive=True)
        with self.assertRaises(FileNotFoundError):
            store.stat("destination")
        with self.assertRaises(FileConflict):
            store.delete("new", expected_etag="sha256:stale")
        store.delete("new", expected_etag=row["etag"])
        self.assertEqual(store.read("occupied")["data"], b"never-overwrite")

    def test_pending_crash_record_is_fail_closed_but_readable(self):
        store = self.active()
        store.write("x", b"existing")
        FileStore(self.config.coordination_dir).write("pending.json", b'{"state":"pending"}')
        with self.assertRaises(OpenVikingUnknownOutcome):
            store.write("x", b"not-allowed")
        self.assertEqual(store.read("x")["data"], b"existing")

    def test_response_bounds_and_oversized_remote_file(self):
        store = self.active()
        self.http.put(ROOT + "/huge", b"x" * (MAX_FILE_BYTES + 1))
        count = len(self.http.requests)
        with self.assertRaises(FileTooLarge):
            store.read("huge")
        self.assertEqual(len(self.http.requests), count + 1)  # stat only
        with self.assertRaises(FileTooLarge):
            store.client.download(ROOT + "/huge")
        self.http.extra_rows = [{"name": "x" * (2 * 1024 * 1024)}]
        with self.assertRaises(OpenVikingProtocolError):
            store.list()

    def test_lost_remote_root_never_recreated_by_request_or_initialize(self):
        store = self.active()
        del self.http.nodes[ROOT]
        count = self.mutation_count()
        for action in (lambda: store.scope("desk").write("x", b"x"),
                       lambda: store.scope("desk").mkdir("folder")):
            with self.assertRaises(FileNotFoundError):
                action()
        with self.assertRaises(OpenVikingNotReady):
            store.initialize()
        self.assertEqual(self.mutation_count(), count)
        self.assertNotIn(ROOT, self.http.nodes)

    def test_pending_exists_before_every_mutation_request(self):
        original = self.store.client._request
        seen = []

        def inspect(method, route, **kwargs):
            if method in ("POST", "DELETE"):
                pending = self.pending()
                self.assertEqual(pending["state"], "pending")
                seen.append(pending["operation"])
            return original(method, route, **kwargs)

        with patch.object(self.store.client, "_request", side_effect=inspect):
            self.active()
            self.store.write("folder/x", b"x")
            self.store.move("folder/x", "folder/y")
            self.store.delete("folder/y")
        self.assertEqual(seen, ["initialize", "mkdir", "write", "move", "delete"])

    def test_move_partial_failure_blocks_replay(self):
        store = self.active()
        store.write("source", b"move-me")
        self.http.fault = "partial400"
        before = self.mutation_count()
        with self.assertRaises(OpenVikingUnknownOutcome):
            store.move("source", "target")
        self.assertEqual(store.read("target")["data"], b"move-me")
        self.assertEqual(self.pending()["operation"], "move")
        with self.assertRaises(OpenVikingUnknownOutcome):
            store.move("source", "target")
        self.assertEqual(self.mutation_count(), before + 1)

    def test_delete_partial_failure_blocks_replay(self):
        store = self.active()
        store.write("target", b"remove-me")
        self.http.fault = "500"
        before = self.mutation_count()
        with self.assertRaises(OpenVikingUnknownOutcome):
            store.delete("target")
        self.assertEqual(self.pending()["operation"], "delete")
        with self.assertRaises(FileNotFoundError):
            store.read("target")
        with self.assertRaises(OpenVikingUnknownOutcome):
            store.delete("target")
        self.assertEqual(self.mutation_count(), before + 1)

    def test_mkdir_unknown_blocks_scopes(self):
        store = self.active()
        self.http.fault = "500"
        with self.assertRaises(OpenVikingUnknownOutcome):
            store.mkdir("new-dir")
        self.assertEqual(self.pending()["operation"], "mkdir")
        self.assertEqual(store.stat("new-dir")["kind"], "directory")
        with self.assertRaises(OpenVikingUnknownOutcome):
            store.scope("different").mkdir("blocked")

    def test_owner_meta_survives_verified_directory_move(self):
        store = self.active()
        store.write("source/.oc-meta/receipt", b"owner metadata")
        store.write("source/content", b"content")
        store.move("source", "target")
        self.assertEqual(store.read("target/.oc-meta/receipt")["data"], b"owner metadata")
        self.assertEqual([row["name"] for row in store.list("target")], ["content"])

    def test_nfc_path_and_segment_bound(self):
        store = self.active()
        store.write("cafe\u0301", b"NFC")
        self.assertEqual(store.read("caf\u00e9")["data"], b"NFC")
        self.assertEqual(store.list()[0]["name"], "caf\u00e9")
        with self.assertRaises(UnsafePath):
            store.write("x" * 256, b"invalid")

    def test_destructive_flags_require_real_booleans(self):
        store = self.active()
        requests = len(self.http.requests)
        for call in (lambda: store.delete("dir", recursive="false"),
                     lambda: store.write("x", b"x", create_only="false"),
                     lambda: store.client.rm(ROOT + "/dir", recursive="false")):
            with self.assertRaises(ValueError):
                call()
        self.assertEqual(len(self.http.requests), requests)

    def test_live_http_ignores_proxy_environment(self):
        with patch.dict("os.environ", {"HTTP_PROXY": "http://127.0.0.1:1", "HTTPS_PROXY": "http://127.0.0.1:1",
                                       "NO_PROXY": "", "OC_OPENVIKING_API_KEY": "not-the-explicit-key"}):
            store = self.active()
            store.write("x", b"explicit-config-only")
            self.assertEqual(store.read("x")["data"], b"explicit-config-only")
        self.assertTrue(all(row[4] for row in self.http.requests))


if __name__ == "__main__":
    unittest.main()