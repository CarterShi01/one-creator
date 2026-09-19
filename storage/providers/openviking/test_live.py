"""Opt-in real v0.4.20 integration, never production, never paid model tokens.

WSL/Linux: OC_OPENVIKING_LIVE=1 uv run --python 3.14 python -m unittest
storage.providers.openviking.test_live -v

Requires the pinned image already pulled and a local Docker Unix socket. No SDK
installation, .env discovery, real credentials, Docker login or image pulling.
One run owns a unique container and Linux /tmp tree; finally removes both.
The fake embedder proves wire compatibility only, NOT retrieval quality.
"""

import base64
from dataclasses import replace
import hashlib
import http.client
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from urllib.parse import urlencode
import uuid

from . import MAX_FILE_BYTES, FileTooLarge, OpenVikingConfig, OpenVikingStore
from .fixture_models import DIMENSION, MODEL, FixtureModels

IMAGE = ("ghcr.io/volcengine/openviking@sha256:"
         "b9827753d035f4157b5b318865907fd18f738924ad6398c86feb1182f209825b")
ROOT = "viking://resources/live-fixture"

# Defense in depth for host networking: SDK HTTP/DNS cannot leave loopback.
# This is a Python socket guard, not a claim of kernel egress isolation for native
# code. All configured backends are local; no real credentials enter Docker.
LOOPBACK_GUARD = '''import ipaddress
import socket
def local(host):
    if host == "localhost":
        return
    try:
        if ipaddress.ip_address(host).is_loopback:
            return
    except ValueError:
        pass
    raise OSError("LIVE_FIXTURE_BLOCKED_NON_LOOPBACK")
original_connect = socket.socket.connect
original_connect_ex = socket.socket.connect_ex
original_getaddrinfo = socket.getaddrinfo
def connect(self, address):
    if self.family in (socket.AF_INET, socket.AF_INET6):
        local(address[0])
    return original_connect(self, address)
def connect_ex(self, address):
    if self.family in (socket.AF_INET, socket.AF_INET6):
        local(address[0])
    return original_connect_ex(self, address)
def getaddrinfo(host, *args, **kwargs):
    local(host)
    return original_getaddrinfo(host, *args, **kwargs)
socket.socket.connect = connect
socket.socket.connect_ex = connect_ex
socket.getaddrinfo = getaddrinfo
'''


def shape(value, depth=0):
    """Capture real schema, without file contents, query text or credentials."""
    if depth >= 5:
        return type(value).__name__
    if isinstance(value, dict):
        return {key: ("<redacted>" if any(word in key.lower() for word in ("key", "token", "secret"))
                      else shape(item, depth + 1)) for key, item in value.items()}
    if isinstance(value, list):
        return {"count": len(value), "first": shape(value[0], depth + 1) if value else None}
    return type(value).__name__


class LiveRuntime:
    def __init__(self, models, directory):
        self.models, self.directory = models, directory
        self.name = "oc-ov-live-" + uuid.uuid4().hex
        self.root_key = secrets.token_urlsafe(32)
        self.secrets = [self.root_key, models.api_key]
        self.wire = []
        self.endpoint = None
        self.key = None
        self.created = False
        # Never use DOCKER_HOST, user contexts, registry credentials or proxy env.
        self.docker_env = {"PATH": "/usr/local/bin:/usr/bin:/bin", "HOME": str(directory),
                           "DOCKER_CONFIG": str(directory / "docker-config")}

    def docker(self, *args, check=True):
        result = subprocess.run(["docker", "--host", "unix:///var/run/docker.sock", *args],
                                env=self.docker_env, capture_output=True, text=True, timeout=45)
        if check and result.returncode:
            # Do not include CLI args, container environment or unredacted logs.
            raise RuntimeError("Docker operation failed: " + self.redact(result.stderr[-2000:]))
        return result

    def redact(self, value):
        for key in self.secrets:
            value = value.replace(key, "<redacted>")
        return value

    def http(self, method, route, *, payload=None, query=None, key=None, raw=False, timeout=20):
        target = route + ("?" + urlencode(query) if query else "")
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=timeout)
        headers = {"Accept-Encoding": "identity"}
        if key is not None:
            headers["X-API-Key"] = key
        data = None
        if payload is not None:
            data = json.dumps(payload).encode()
            headers["Content-Type"] = "application/json"
        try:
            connection.request(method, target, data, headers)
            response = connection.getresponse()
            body = response.read(24 * 1024 * 1024)
            status = response.status
        finally:
            connection.close()
        value = body if raw else json.loads(body)
        if route not in ("/health", "/ready"):
            self.wire.append({"method": method, "route": route, "status": status,
                              "shape": {"bytes": len(body)} if raw else shape(value)})
        return status, value

    def ok(self, method, route, **kwargs):
        kwargs.setdefault("key", self.key)
        status, value = self.http(method, route, **kwargs)
        if status != 200 or not isinstance(value, dict) or value.get("status") != "ok":
            raise AssertionError(f"{method} {route}: HTTP {status}, shape={shape(value)}")
        return value["result"]

    def start(self):
        self.docker("image", "inspect", IMAGE, "--format", "{{.Id}}")
        with socket.socket() as reservation:
            reservation.bind(("127.0.0.1", 0))
            self.port = reservation.getsockname()[1]
        self.endpoint = f"http://127.0.0.1:{self.port}"
        config = {
            "server": {"host": "127.0.0.1", "port": self.port, "auth_mode": "api_key",
                       "root_api_key": self.root_key},
            "storage": {"workspace": "/fixture/workspace", "agfs": {"backend": "local"},
                        "vectordb": {"backend": "local", "dimension": DIMENSION}},
            "embedding": {"dense": {"provider": "openai", "model": MODEL,
                                     "api_base": self.models.endpoint, "api_key": self.models.api_key,
                                     "dimension": DIMENSION, "encoding_format": "float"}},
        }
        config_path = self.directory / "ov.conf"
        config_path.write_text(json.dumps(config))
        config_path.chmod(0o600)
        guard = self.directory / "guard"
        guard.mkdir()
        (guard / "sitecustomize.py").write_text(LOOPBACK_GUARD)
        self.created = True  # Also remove a container left by a timed-out docker run.
        self.docker("run", "-d", "--pull=never", "--name", self.name,
                    "--label", "oc.openviking.live-fixture=" + self.name,
                    "--network=host", "--cap-drop=ALL", "--security-opt=no-new-privileges",
                    "--user", f"{os.getuid()}:{os.getgid()}",
                    "--mount", f"type=bind,source={self.directory},target=/fixture",
                    "--env", "HOME=/fixture", "--env", "PYTHONPATH=/fixture/guard",
                    "--env", "OPENVIKING_CONFIG_FILE=/fixture/ov.conf",
                    "--env", "OPENVIKING_SERVER_HOST=127.0.0.1",
                    "--env", "OPENVIKING_WITH_BOT=0", "--env", "HF_HUB_OFFLINE=1",
                    "--env", "TRANSFORMERS_OFFLINE=1", "--env", "NO_PROXY=*",
                    IMAGE, "--without-bot")
        deadline = time.monotonic() + 150
        event = threading.Event()
        last = "no response"
        while time.monotonic() < deadline:
            try:
                status, value = self.http("GET", "/ready", key=self.root_key, timeout=2)
                if status == 200:
                    return
                last = f"HTTP {status}, shape={shape(value)}"
            except (OSError, http.client.HTTPException, ValueError) as exc:
                last = type(exc).__name__
            running = self.docker("inspect", "--format", "{{.State.Running}}", self.name).stdout.strip()
            if running != "true":
                raise RuntimeError("OpenViking exited before readiness")
            event.wait(0.5)
        raise AssertionError("readiness deadline exceeded: " + last)

    def provision(self):
        account = "fixture-" + uuid.uuid4().hex[:12]
        result = self.ok("POST", "/api/v1/admin/accounts", key=self.root_key,
                         payload={"account_id": account, "admin_user_id": "fixture-admin",
                                  "seed": secrets.token_urlsafe(32)})
        admin_key = result["user_key"]
        self.secrets.append(admin_key)
        result = self.ok("POST", f"/api/v1/admin/accounts/{account}/users", key=admin_key,
                         payload={"user_id": "fixture-writer", "role": "admin",
                                  "seed": secrets.token_urlsafe(32)})
        self.key = result["user_key"]
        self.secrets.append(self.key)
        self.ok("PUT", "/api/v1/admin/agent-evolution", payload={"enabled": False})

    def close(self):
        if not self.created:
            return
        try:
            logs = self.docker("logs", "--tail", "100", self.name, check=False)
            text = self.redact(logs.stdout + logs.stderr)
            interesting = [line for line in text.splitlines()
                           if any(word in line.lower() for word in ("error", "warning", "failed", "healthy", "ready", "traceback"))]
            print("OV_LOG_SUMMARY " + "\n".join(interesting[-35:]), flush=True)
        finally:
            removed = self.docker("rm", "-f", self.name, check=False)
            if removed.returncode and "No such container" not in removed.stderr:
                raise RuntimeError("failed to remove owned container " + self.name)
            print("OV_CLEANUP container removed: " + self.name, flush=True)


@unittest.skipUnless(os.environ.get("OC_OPENVIKING_LIVE") == "1", "opt in with OC_OPENVIKING_LIVE=1")
class LiveOpenVikingTests(unittest.TestCase):
    def test_real_image_integration(self):
        if sys.platform != "linux":
            self.skipTest("run inside WSL/Linux; temporary workspace must be Linux /tmp")
        if not Path("/var/run/docker.sock").is_socket():
            self.fail("requires the local Docker Unix socket and pre-pulled pinned image")
        directory = Path(tempfile.mkdtemp(prefix="oc-ov-live-", dir="/tmp"))
        try:
            with FixtureModels() as models:
                runtime = LiveRuntime(models, directory)
                try:
                    runtime.start()
                    runtime.provision()
                    print("OV_RUNTIME image=" + IMAGE + " endpoint=" + runtime.endpoint
                          + " bot=false vlm=absent model=fixture dimension=8 paid_tokens=0", flush=True)
                    config = OpenVikingConfig(runtime.endpoint, runtime.key, ROOT,
                                              directory / "coord", timeout=30)
                    self.check_store(runtime, config)
                    # Independent public-API diagnostics still run if Store subtests fail.
                    # Never patch its metadata, bypass its locks, or clear pending records.
                    self.check_wire_and_boundary(runtime, config)
                    self.check_semantic_protocol(runtime, models)
                    with self.subTest(stage="fixture_protocol_errors"):
                        self.assertEqual(models.errors, [])
                finally:
                    try:
                        for row in runtime.wire:
                            print("OV_WIRE " + json.dumps(row, sort_keys=True), flush=True)
                        print("OV_MODEL " + json.dumps({"request_count": len(models.calls),
                              "batch_items": sum(row["batch"] for row in models.calls),
                              "encodings": sorted({row["encoding"] for row in models.calls}),
                              "dimension": DIMENSION, "errors": models.errors,
                              "paid_tokens": 0, "quality_tested": False}), flush=True)
                    finally:
                        runtime.close()
        finally:
            # Only this mkdtemp tree; no Docker prune, other containers or repo data.
            import shutil
            shutil.rmtree(directory)
            self.assertFalse(directory.exists())
            print("OV_CLEANUP temporary directory removed", flush=True)

    def check_store(self, runtime, config):
        store = OpenVikingStore(config)
        active = False
        with self.subTest(stage="store.initialize"):
            store.initialize()
            store.initialize()
            active = True
        # Capture actual metadata even if initialize failed its local verification.
        for route in ("/api/v1/fs/stat", "/api/v1/fs/ls"):
            with self.subTest(stage="wire" + route):
                query = {"uri": ROOT}
                if route.endswith("/ls"):
                    query.update(simple="false", output="original", show_all_hidden="true")
                result = runtime.ok("GET", route, query=query)
                print("OV_METADATA " + route + " " + runtime.redact(json.dumps(result))[:5000], flush=True)
        if not active:
            print("OV_STORE remaining operations blocked by initialize; raw API diagnostics continue", flush=True)
            return
        data = b"\x00\xff\xfe\r\n\r\nlast\x80"
        written = False
        with self.subTest(stage="store.stat"):
            self.assertEqual(store.stat("")["kind"], "directory")
        with self.subTest(stage="store.write_binary"):
            row = store.write("binary.bin", data, create_only=True)
            self.assertEqual(row["etag"], "sha256:" + hashlib.sha256(data).hexdigest())
            written = True
        if written:
            with self.subTest(stage="store.read_binary"):
                self.assertEqual(store.read("binary.bin")["data"], data)
                short = store.read("binary.bin", byte_budget=3)
                self.assertEqual(short["data"], data[:3])
                self.assertTrue(short["truncated"])
            with self.subTest(stage="store.list"):
                self.assertIn("binary.bin", [row["name"] for row in store.list()])
            with self.subTest(stage="store.move"):
                store.move("binary.bin", "moved.bin")
                self.assertEqual(store.read("moved.bin")["data"], data)
                with self.assertRaises(FileNotFoundError):
                    store.stat("binary.bin")
            with self.subTest(stage="store.delete"):
                store.delete("moved.bin")
                with self.assertRaises(FileNotFoundError):
                    store.read("moved.bin")
        with self.subTest(stage="store.reject_above_8MiB"):
            with self.assertRaises(FileTooLarge):
                store.write("too-large.bin", b"x" * (MAX_FILE_BYTES + 1))
        # Separate root/coordination avoids clearing unknown outcomes from another test.
        with self.subTest(stage="store.exact_8MiB"):
            boundary = OpenVikingStore(replace(config, root_uri=ROOT + "-boundary",
                                               coordination_dir=runtime.directory / "coord-boundary"))
            boundary.initialize()
            data = bytes(range(256)) * (MAX_FILE_BYTES // 256)
            self.assertEqual(boundary.write("max.bin", data)["size"], MAX_FILE_BYTES)
            self.assertEqual(boundary.read("max.bin")["data"], data)
            boundary.delete("max.bin")

    def check_wire_and_boundary(self, runtime, config):
        root = ROOT + "-wire"
        with self.subTest(stage="wire.boundary_and_metadata"):
            runtime.ok("POST", "/api/v1/fs/mkdir", payload={"uri": root})
            for name, data in (("empty.bin", b""), ("bytes.bin", b"\x00\xff\xfe\r\n\x80"),
                               ("max.bin", bytes(range(256)) * (MAX_FILE_BYTES // 256))):
                uri = root + "/" + name
                result = runtime.ok("POST", "/api/v1/content/batch-write", payload={
                    "root_uri": root, "operations": [{"uri": uri, "mode": "create",
                    "content_base64": base64.b64encode(data).decode()}], "wait": False})
                print("OV_BATCH " + name + " " + json.dumps(result), flush=True)
                status, downloaded = runtime.http("GET", "/api/v1/content/download",
                                                  key=runtime.key, query={"uri": uri}, raw=True)
                self.assertEqual(status, 200)
                self.assertEqual(len(downloaded), len(data))
                self.assertEqual(hashlib.sha256(downloaded).digest(), hashlib.sha256(data).digest())
                print("OV_BYTES " + name + f" exact_roundtrip={len(data)}", flush=True)
            for route in ("/api/v1/fs/stat", "/api/v1/fs/ls"):
                query = {"uri": root + "/bytes.bin" if route.endswith("stat") else root}
                if route.endswith("ls"):
                    query.update(simple="false", output="original", show_all_hidden="true")
                result = runtime.ok("GET", route, query=query)
                print("OV_METADATA " + route + " " + runtime.redact(json.dumps(result))[:6000], flush=True)
            uri = root + "/oversize.bin"
            status, value = runtime.http("POST", "/api/v1/content/batch-write", key=runtime.key, payload={
                "root_uri": root, "operations": [{"uri": uri, "mode": "create",
                "content_base64": base64.b64encode(b"x" * (MAX_FILE_BYTES + 1)).decode()}], "wait": False})
            print("OV_BOUNDARY over_8MiB_http=" + str(status) + " " + runtime.redact(json.dumps(value))[:1500], flush=True)
            # Pinned v0.4.20 uses RESOURCE_EXHAUSTED/429, not 413, for this
            # preflight limit. Paired N success / N+1 rejection proves the bound;
            # 429 alone (e.g. temporary throttling) would not be sufficient.
            self.assertEqual(status, 429)
            self.assertEqual(value.get("status"), "error")
            self.assertEqual(value["error"]["code"], "RESOURCE_EXHAUSTED")
            self.assertEqual(value["error"]["message"], "batch-write file exceeds size limit: " + uri)
            status, _ = runtime.http("GET", "/api/v1/fs/stat", key=runtime.key, query={"uri": uri})
            self.assertEqual(status, 404, "rejected oversize write must not create content")

    def check_semantic_protocol(self, runtime, models):
        with self.subTest(stage="semantic_async_protocol_not_quality"):
            root = ROOT + "-semantic"
            runtime.ok("POST", "/api/v1/fs/mkdir", payload={"uri": root})
            uri = root + "/note.txt"
            result = runtime.ok("POST", "/api/v1/content/batch-write", payload={
                "root_uri": root, "operations": [{"uri": uri, "mode": "create",
                "content": "Deterministic offline fixture for byte storage and embedding protocol."}], "wait": False})
            print("OV_SEMANTIC accepted_not_completed " + json.dumps(result), flush=True)
            # Queue completion is independent of successful content readback.
            waited = runtime.ok("POST", "/api/v1/system/wait", payload={"timeout": 30}, timeout=35)
            print("OV_SEMANTIC wait_result " + json.dumps(waited), flush=True)
            self.assertIsInstance(waited, dict)
            for queue in ("Embedding", "Semantic"):
                self.assertIn(queue, waited)
                self.assertEqual(waited[queue]["error_count"], 0, queue + " has async errors")
                self.assertEqual(waited[queue]["errors"], [], queue + " has async errors")
            before = len(models.calls)
            found = runtime.ok("POST", "/api/v1/search/find", payload={
                "query": "offline fixture", "target_uri": root, "limit": 5})
            self.assertGreater(len(models.calls), before, "real OpenViking must call fixture for query embedding")
            self.assertIsInstance(found, dict)
            # A successful query (even empty) proves protocol, NOT indexing or quality.
            resources = found.get("resources", [])
            indexed = any(row.get("uri") == uri for row in resources if isinstance(row, dict))
            print("OV_SEMANTIC " + json.dumps({"find_shape": shape(found), "document_observed": indexed,
                                              "quality_tested": False, "paid_tokens": 0}), flush=True)
            self.assertTrue(indexed, "queue drained but fixture text was not observed in scoped find")


if __name__ == "__main__":
    unittest.main()