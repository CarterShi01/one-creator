"""Scoped retrieval contract over isolated fake HTTP, not model-quality evidence."""

import asyncio
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from urllib.parse import urlsplit
from unittest.mock import patch

from storage import OpenVikingConfig, OpenVikingStore, OpenVikingNotReady, UnsafePath
from storage.providers.openviking.errors import OpenVikingProtocolError
from storage.providers.openviking.test_openviking import FakeOV, ROOT, FAKE_KEY
from oc_app.modules.desk.api import DeskActor
from oc_app.modules.desk.application import DeskApplication
from oc_app.modules.desk.adapters.openviking import OpenVikingDeskFactory
from oc_app.modules.memory.api import MemoryActor
from oc_app.modules.memory.application import MemoryApplication
from oc_app.modules.memory.adapters.openviking import OpenVikingMemoryRepository
from oc_app.http_api.application import build_module_route_api
from oc_app.tests.check_http_api import Auth, request


class SearchOV(FakeOV):
    def __init__(self):
        self.hits = []
        self.queries = []
        super().__init__()

    def handle(self, handler):
        if urlsplit(handler.path).path != "/api/v1/search/find":
            return super().handle(handler)
        self.assert_post(handler)
        payload = json.loads(handler.rfile.read(int(handler.headers["Content-Length"])))
        self.queries.append(payload)
        self.response(handler, {"resources": self.hits[:payload["limit"]],
                                "memories": [{"abstract": "NEVER RETURN"}]})

    @staticmethod
    def assert_post(handler):
        assert handler.command == "POST"
        assert handler.headers["X-API-Key"] == FAKE_KEY


def hit(path, **extra):
    return dict(uri=ROOT + "/" + path, level=2, abstract="snippet", score=0.8, **extra)


class SearchTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.http = SearchOV()
        self.addCleanup(self.http.close)
        self.store = OpenVikingStore(OpenVikingConfig(self.http.endpoint, FAKE_KEY, ROOT,
                                                     Path(temp.name) / "coord", timeout=2))
        self.store.initialize()
        self.desks = OpenVikingDeskFactory(self.store, "custodian")
        self.memory = OpenVikingMemoryRepository(self.store)

    def present(self, path, data=b"body"):
        self.http.put(ROOT + "/" + path, data)

    def test_scoped_native_find_current_files_only(self):
        base = "content/desk/folder/"
        good = hit(base + "a.md", content="never expose", parent={"abstract": "secret"})
        paths = ["../escape", "a%2Fb", ".oc-meta/receipt", ".hidden/a", "a/.hidden",
                 "a//b", "a\\b", "a?query", "a#fragment", "e\u0301.md", "a/./b"]
        self.http.hits = [good, good] + [hit(base + p) for p in paths] + [
            hit("content/desk/folder2/secret"), hit("content/memory/global/USER.md"),
            {**hit(base + "dir"), "level": 1}, hit(base + "dir"), hit(base + "deleted"),
            {**hit(base + "badscore"), "score": float("nan")}, {**hit(base + "badlevel"), "level": "2"}]
        self.present(base + "a.md")
        self.present(base + "dir", None)
        start = len(self.http.requests)
        result = self.store.scope("content/desk/folder").find("  topic  ", limit=100)
        self.assertEqual(result, [{"uri": good["uri"], "abstract": "snippet", "score": 0.8}])
        self.assertEqual(self.http.queries, [{"target_uri": ROOT + "/content/desk/folder",
            "query": "topic", "limit": 100, "level": 2, "read_content": False, "include_provenance": False}])
        requests = self.http.requests[start:]
        self.assertTrue(all(row[1] == "/api/v1/fs/stat" for row in requests))
        self.assertTrue(all(row[2]["uri"].startswith(ROOT + "/" + base) for row in requests))

    def test_invalid_queries_scopes_never_send(self):
        for query in ("", "  ", "x\n", "x" * 2001, None):
            with self.subTest(query=query), self.assertRaises(ValueError):
                self.store.scope("content/desk").find(query)
        for limit in (0, -1, 101, True, "20"):
            with self.subTest(limit=limit), self.assertRaises(ValueError):
                self.store.scope("content/desk").find("topic", limit)
        for store in (self.store, self.store.scope("content/desk/.oc-meta")):
            with self.assertRaises(ValueError):
                store.find("topic")
        for uri in (ROOT, "viking://", ROOT + "2/desk", ROOT + "/content/../escape", ROOT + "/.oc-meta"):
            with self.subTest(uri=uri), self.assertRaises(ValueError):
                self.store.client.find(uri, "topic")
        self.assertEqual(self.http.queries, [])

    def test_search_is_cold_and_rejects_invalid_envelopes(self):
        scoped = self.store.scope("content/desk")
        with patch.object(scoped, "_require_binding", side_effect=OpenVikingNotReady("inactive")):
            with self.assertRaises(OpenVikingNotReady):
                scoped.find("topic")
        self.assertEqual(self.http.queries, [])
        for raw in (None, [], {}, {"resources": {}}, {"resources": [hit("content/desk/a")] * 21}):
            with patch.object(scoped.client, "find", return_value=raw), self.assertRaises(OpenVikingProtocolError):
                scoped.find("topic")

    def test_desk_actor_gate_and_paths(self):
        path = "content/desk/folder/a.md"
        self.present(path)
        self.http.hits = [hit(path), hit("content/desk/other/secret.md")]
        app = DeskApplication(self.desks, lambda: DeskActor("alice", founder=True))
        result = app.search_desk("topic", "folder")
        self.assertEqual(result["hits"][0]["ref"], "desk://alice/folder/a.md")
        self.assertEqual(result["count"], 1)
        for path in ("../escape", ".oc-meta", "folder/.secret", "/absolute"):
            with self.assertRaises((UnsafePath, ValueError)):
                app.search_desk("topic", path)
        factory = SimpleNamespace(for_principal=lambda _: self.fail("unauthorized adapter lookup"))
        with self.assertRaises(PermissionError):
            DeskApplication(factory, lambda: DeskActor("outsider")).search_desk("topic")

    def test_memory_scopes_and_owner_ref_postfilter(self):
        paths = ["global/USER.md", "global/not-public.md", "projects/demo/memory.md",
                 "projects/demo/extra.md", "projects/demo/tasks/7/context/notes.md",
                 "projects/demo/tasks/not-id/context/notes.md", "projects/demo/tasks/7/secret.md",
                 "projects/demo/blob.bin", "projects/private/memory.md"]
        for path in paths:
            self.present("content/memory/" + path)
        self.http.hits = [hit("content/memory/" + path) for path in paths]
        app = MemoryApplication(self.memory, lambda: MemoryActor("alice", allowed_projects=("demo",), founder=True))
        result = app.search("topic", 100)
        self.assertEqual({row["ref"] for row in result["hits"]}, {
            "memory://global/USER.md", "memory://project/demo",
            "project://demo/context/memory/extra.md", "memory://project/demo/tasks/7/context/notes.md"})
        self.assertEqual([q["target_uri"] for q in self.http.queries], [
            ROOT + "/content/memory/global", ROOT + "/content/memory/projects/demo"])
        self.assertTrue(all("uri" not in row and "abstract" not in row for row in result["hits"]))
        self.assertEqual(app.search("topic", 1)["count"], 1)

    def test_unconfigured_provider_fails_closed_and_mcp(self):
        from oc_app.capabilities.desk.role import SearchDesk
        from oc_app.capabilities.memory.role import SearchMemory
        unconfigured = OpenVikingStore()
        desk = DeskApplication(OpenVikingDeskFactory(unconfigured, "custodian"), lambda: DeskActor("alice", founder=True))
        memory = MemoryApplication(OpenVikingMemoryRepository(unconfigured), lambda: MemoryActor("alice"))
        for operation in (lambda: desk.search_desk("topic"), lambda: memory.search("topic")):
            with self.assertRaises(OpenVikingNotReady):
                operation()
        # Invoke the same capability method with a bound-channel test receiver.
        receiver = SimpleNamespace(channels=SimpleNamespace(desk_api=desk, memory_api=memory))
        for invoke in (SearchDesk.invoke, SearchMemory.invoke):
            with self.assertRaises(OpenVikingNotReady):
                asyncio.run(invoke(receiver, "topic"))

    def test_http_auth_validation_not_ready_and_hits(self):
        desk = DeskApplication(self.desks, lambda: DeskActor("alice", founder=True))
        memory = MemoryApplication(self.memory, lambda: MemoryActor("alice", allowed_projects=("demo",)))
        channels = SimpleNamespace(desk_api=desk, memory_api=memory)
        http = build_module_route_api(channels, Auth())
        self.present("content/desk/a.md")
        self.http.hits = [hit("content/desk/a.md")]
        status, result = asyncio.run(request(http, "GET", "/v1/desk/search?query=topic"))
        self.assertEqual((status, result["count"]), (200, 1))
        for owner in ("desk", "memory"):
            path = f"/v1/{owner}/search"
            status, _ = asyncio.run(request(http, "GET", path + "?query=topic", token="bad"))
            self.assertEqual(status, 401)
            for query in ("", "?query=", "?query=x&limit=0", "?query=x&limit=oops", "?query=x&projects=private", "?query=x&target_uri=viking://", "?query=x&query=y", "?query=x&limit=1&path=&extra=x"):
                status, _ = asyncio.run(request(http, "GET", path + query))
                self.assertEqual(status, 422)
        channels.desk_api = DeskApplication(self.desks, lambda: DeskActor("outsider"))
        status, _ = asyncio.run(request(http, "GET", "/v1/desk/search?query=x"))
        self.assertEqual(status, 403)
        unconfigured = OpenVikingStore()
        channels.desk_api = DeskApplication(OpenVikingDeskFactory(unconfigured, "custodian"), lambda: DeskActor("alice", founder=True))
        channels.memory_api = MemoryApplication(OpenVikingMemoryRepository(unconfigured), lambda: MemoryActor("alice"))
        for owner in ("desk", "memory"):
            status, result = asyncio.run(request(http, "GET", f"/v1/{owner}/search?query=x"))
            self.assertEqual((status, result["error"]), (503, "source_unavailable"))


if __name__ == "__main__":
    unittest.main()