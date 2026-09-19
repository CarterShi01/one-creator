"""Opt-in real provider search/application/full HTTP facade contracts.

OC_OPENVIKING_LIVE=1 uv run --python 3.14 python -m
oc_app.tests.check_openviking_live_http

Reuses the pinned LiveRuntime lifecycle; only identity and hash embeddings are
fixtures. No provider responses are mocked, rewritten or injected. Retrieval
quality/ranking is deliberately not asserted. Every case owns an independent
root; content cases are selected separately by the shared lifecycle.
"""

import asyncio
import base64
import json
from urllib.parse import unquote, urlencode, urlsplit

from contexture import Principal
from storage import UnsafePath
from oc_app.bootstrap.services import ApplicationServices
from oc_app.http_api.application import build_http_api
from oc_app.modules.desk.api import DeskActor
from oc_app.modules.desk.application import DeskApplication
from oc_app.modules.desk.adapters.openviking import OpenVikingDeskFactory
from oc_app.modules.memory.api import MemoryActor
from oc_app.modules.memory.application import MemoryApplication
from oc_app.modules.memory.adapters.openviking import (
    OpenVikingMemoryRepository, OpenVikingTaskContextStorage,
)
from oc_app.modules.project.context_storage import ProjectContextStorage
from oc_app.tests import check_openviking_live as content_live
from oc_app.tests.check_http_api import request


TEXT = "Deterministic offline fixture for byte storage and embedding protocol."
BINARY = bytes(range(256)) + b"\x00\xff\xfe\r\n\x80"


class FixtureAuth:
    """Only identity is synthetic; HTTP must bind it at each invocation."""

    async def __call__(self, request):
        token = request.headers.get("authorization")
        if token == "Bearer human":
            return Principal(subject="alice", scopes=frozenset({"oc:founder"}),
                             claims={"projects": ["demo"]})
        if token == "Bearer member":
            return Principal(subject="member", claims={"projects": ["demo"]})
        if token == "Bearer outsider":
            return Principal(subject="outsider", claims={"projects": []})
        return None


class LiveSearchHttpTests(content_live.LiveContentTests):
    def live_cases(self):
        return (self.check_find_wire_schema, self.check_application_desk_search,
                self.check_application_memory_search, self.check_full_http_facade,
                self.check_unconfigured_http_not_ready)

    def write_fixture(self, store, path, data=TEXT.encode()):
        if path.endswith("/.hidden.md"):
            # Store correctly rejects user-hidden paths. Seed this negative
            # fixture through the unmodified PUBLIC provider API, not a mock
            # or provider filesystem mutation; its parent is already present.
            status, value = self.runtime.http("POST", "/api/v1/content/batch-write",
                key=self.runtime.key, payload={"root_uri": store.config.root_uri,
                    "operations": [{"uri": store.config.root_uri + "/" + path,
                        "mode": "create", "content_base64": base64.b64encode(data).decode()}],
                    "wait": False})
            self.assertEqual(status, 200, self.runtime.redact(json.dumps(value))[:4000])
            self.assertEqual(value["status"], "ok")
        else:
            store.write(path, data, create_only=True)
        self.drain()  # bounded public system/wait; never clear pending records

    def assert_public_hits(self, result, allowed):
        self.assertEqual(result["mode"], "semantic")
        self.assertEqual(result["count"], len(result["hits"]))
        self.assertLessEqual(result["count"], 100)
        self.assertLessEqual({row["ref"] for row in result["hits"]}, set(allowed))
        encoded = json.dumps(result)
        for forbidden in ("viking://", ".oc-meta", ".hidden", "trash", '"uri"'):
            self.assertNotIn(forbidden, encoded)
        for row in result["hits"]:
            self.assertNotIn("abstract", row)
        print("P3_SEARCH observed_hits=" + str(result["count"]) + " quality_tested=false", flush=True)

    def check_find_wire_schema(self, store):
        path = "content/desk/note.txt"
        self.write_fixture(store, path)
        target = store.config.root_uri + "/content/desk"
        before = len(self.runtime.models.calls)
        baseline = self.runtime.ok("POST", "/api/v1/search/find", payload={
            "query": TEXT, "target_uri": target, "limit": 100})
        self.assertGreater(len(self.runtime.models.calls), before)
        # Baseline without level documents actual indexing separately from
        # production request-schema compatibility. No semantic rank assertion.
        print("P3_FIND baseline_resources=" + str(len(baseline.get("resources", []))), flush=True)
        responses = []
        for level in (2, "2"):
            status, value = self.runtime.http("POST", "/api/v1/search/find",
                key=self.runtime.key, payload={"query": TEXT, "target_uri": target,
                    "limit": 100, "level": level, "read_content": False,
                    "include_provenance": False})
            responses.append((status, value))
            evidence = (value if status != 200 else {
                "status": value.get("status"),
                "levels": sorted({str(row.get("level")) for row in
                                  value.get("result", {}).get("resources", [])})})
            print("P3_FIND level_type=" + type(level).__name__ + " HTTP=" + str(status)
                  + " " + self.runtime.redact(json.dumps(evidence))[:4000], flush=True)
        status, value = responses[0]
        self.assertEqual(status, 200, self.runtime.redact(json.dumps(value))[:4000])
        self.assertEqual(value["status"], "ok")
        self.assertIn(store.config.root_uri + "/" + path,
                  {row["uri"] for row in value["result"]["resources"]},
                  "exact fixture query must observe its document after public queue completion")
        for row in value["result"]["resources"]:
            self.assertIs(type(row["level"]), int)
            self.assertEqual(row["level"], 2)
            self.assertTrue(row["uri"].startswith(target + "/"))
        with self.assertRaises(ValueError):
            store.find(TEXT)  # never permit an unscoped mixed-content search

    def check_application_desk_search(self, store):
        desks = OpenVikingDeskFactory(store, "custodian")
        app = DeskApplication(desks, lambda: DeskActor("alice", founder=True))
        fixtures = {"root.txt": TEXT.encode(), "folder/note.txt": TEXT.encode(),
                    "other/secret.txt": TEXT.encode()}
        for path, data in fixtures.items():
            self.write_fixture(store, "content/desk/" + path, data)
        for path in ("content/memory/global/USER.md", "content/desk/.hidden.md",
                     "content/desk/.oc-meta/private.txt"):
            self.write_fixture(store, path)
        row = app.write_desk("removed.txt", TEXT.encode())
        self.drain()
        app.trash_desk("removed.txt", row["etag"])
        self.drain()
        # Authorization/scoping checks remain independent of query success.
        outsider = DeskApplication(desks, lambda: DeskActor("outsider"))
        with self.assertRaises(PermissionError):
            outsider.search_desk(TEXT)
        for path in ("../memory", ".oc-meta", "folder/.hidden", "viking://resources"):
            with self.subTest(path=path), self.assertRaises((UnsafePath, ValueError)):
                app.search_desk(TEXT, path)
        for path, allowed in (("", fixtures), ("folder", {"folder/note.txt": TEXT.encode()})):
            with self.subTest(search_path=path):
                before = len(self.runtime.models.calls)
                result = app.search_desk(TEXT, path, limit=100)
                self.assertGreater(len(self.runtime.models.calls), before)
                self.assert_public_hits(result, {"desk://alice/" + p for p in allowed})
                for hit in result["hits"]:
                    parsed = urlsplit(hit["ref"])
                    self.assertEqual(parsed.netloc, "alice")
                    current = app.read_desk(unquote(parsed.path).lstrip("/"))
                    self.assertEqual(current["data"], allowed[unquote(parsed.path).lstrip("/")])
                # A saved clickable ref must read the latest body, not an index
                # snapshot, even when the new body has not been reindexed yet.
                if result["hits"]:
                    hit = result["hits"][0]
                    selected = unquote(urlsplit(hit["ref"]).path).lstrip("/")
                    old = app.read_desk(selected)
                    app.write_desk(selected, b"current replacement", old["etag"])
                    self.assertEqual(app.read_desk(selected)["data"], b"current replacement")
                    app.write_desk(selected, old["data"], app.stat_desk(selected)["etag"])
                    self.drain()

    def memory_fixtures(self, store):
        visible = {"memory://global/USER.md": "content/memory/global/USER.md",
                   "memory://project/demo": "content/memory/projects/demo/memory.md",
                   "project://demo/context/memory/extra.md": "content/memory/projects/demo/extra.md",
                   "memory://project/demo/tasks/7/context/nested/notes.md":
                   "content/memory/projects/demo/tasks/7/context/nested/notes.md"}
        excluded = ("global/not-public.md", "global/.hidden.md",
                    "projects/private/memory.md", "projects/private/tasks/8/context/notes.md",
                "projects/demo/.oc-meta/trash/removed.md", "projects/demo/.hidden.md",
                    "projects/demo/tasks/7/secret.md", "projects/demo/blob.bin")
        for path in (*visible.values(), *("content/memory/" + p for p in excluded)):
            self.write_fixture(store, path)
        return visible

    def check_application_memory_search(self, store):
        visible = self.memory_fixtures(store)
        memory = OpenVikingMemoryRepository(store)
        tasks = OpenVikingTaskContextStorage(store)
        app = MemoryApplication(memory, lambda: MemoryActor("member", allowed_projects=("demo",)), tasks)
        outsider = MemoryApplication(memory, lambda: MemoryActor("outsider"), tasks)
        # Task refs must go through MemoryApplication's authorized reader,
        # never directly through unguarded task storage when following a hit.
        for uri in ("memory://project/private", "memory://project/private/tasks/8/context/notes.md"):
            with self.assertRaises(PermissionError):
                app.read(uri)
        task_ref = "memory://project/demo/tasks/7/context/nested/notes.md"
        with self.assertRaises(PermissionError):
            outsider.read(task_ref)
        self.assertEqual(app.read(task_ref)["body"], TEXT)

        def authorize(slug, write):
            if slug != "demo":
                raise PermissionError("fixture project not authorized")
            return "member"

        project = ProjectContextStorage(
            authorize=authorize, context_factory=memory.project_context,
            require_content_ready=store.require_ready)
        for reader, allowed in ((app, visible), (outsider, {"memory://global/USER.md": visible["memory://global/USER.md"]})):
            with self.subTest(actor=reader.actor().principal_id):
                before = len(self.runtime.models.calls)
                result = reader.search(TEXT, limit=100)
                self.assertGreater(len(self.runtime.models.calls), before)
                self.assert_public_hits(result, allowed)
                for hit in result["hits"]:
                    if hit["ref"].startswith("project://"):
                        value = project.read("demo", "memory/extra.md", byte_budget=4096)["content"]
                    else:
                        value = reader.read(hit["ref"])["body"]
                    self.assertEqual(value.encode(), store.read(visible[hit["ref"]])["data"])
        with self.assertRaises(PermissionError):
            project.read("demo", "memory/tasks/7/context/nested/notes.md", byte_budget=4096)

    def services(self, store, suffix):
        services = ApplicationServices(storage_root=self.runtime.directory / suffix,
            content_store=store, content_owner="custodian" if store else None,
            account_session_secret=b"isolated-live-http-fixture-not-production", account_session_ttl=600)
        services.storage_runtime.initialize()
        return services

    def http(self, app, route, *, token="human", **query):
        return asyncio.run(request(app, "GET", route + ("?" + urlencode(query) if query else ""), token=token))

    def check_full_http_facade(self, store):
        visible = self.memory_fixtures(store)
        self.write_fixture(store, "content/desk/note.txt")
        self.write_fixture(store, "content/desk/bytes.bin", BINARY)
        services = self.services(store, "http-sql")
        app = build_http_api(services, FixtureAuth())
        with self.assertRaises(PermissionError):
            services.caller()  # no ambient or constructor-fixed test identity
        status, value = self.http(app, "/v1/desk/read", path="bytes.bin")
        self.assertEqual(status, 200, value)
        self.assertEqual(value["encoding"], "base64")
        self.assertEqual(base64.b64decode(value["content"], validate=True), BINARY)
        self.assertEqual(value["ref"], "desk://alice/bytes.bin")
        task_ref = "memory://project/demo/tasks/7/context/nested/notes.md"
        for token, expected in (("member", 200), ("outsider", 403), ("bad", 401)):
            status, value = self.http(app, "/v1/memory/read", token=token, uri=task_ref)
            self.assertEqual(status, expected, value)
            if status == 200:
                self.assertEqual(value["body"], TEXT)
        for owner in ("desk", "memory"):
            with self.subTest(http_owner=owner):
                route = f"/v1/{owner}/search"
                status, value = self.http(app, route, token="bad", query=TEXT)
                self.assertEqual((status, value["error"]), (401, "unauthorized"))
                status, value = self.http(app, route, query=TEXT, target_uri=store.config.root_uri)
                self.assertEqual(status, 422, value)
                if owner == "desk":
                    status, value = self.http(app, route, token="member", query=TEXT)
                    self.assertEqual(status, 403, value)
                else:
                    status, value = self.http(app, "/v1/memory/read", token="member", uri="memory://project/private")
                    self.assertEqual(status, 403, value)
                    status, value = self.http(app, route, token="outsider", query=TEXT, limit=100)
                    self.assertEqual(status, 200, value)
                    self.assert_public_hits(value, {"memory://global/USER.md"})
                before = len(self.runtime.models.calls)
                status, value = self.http(app, route, query=TEXT, limit=100)
                self.assertEqual(status, 200, value)
                self.assertGreater(len(self.runtime.models.calls), before)
                allowed = ({"desk://alice/note.txt", "desk://alice/bytes.bin"} if owner == "desk" else visible)
                self.assert_public_hits(value, allowed)
                for hit in value["hits"]:
                    if hit["ref"].startswith("project://"):
                        continue  # covered by the authorized Project reader above
                    key = "path" if owner == "desk" else "uri"
                    selected = (unquote(urlsplit(hit["ref"]).path).lstrip("/")
                                if owner == "desk" else hit["ref"])
                    status, body = self.http(app, f"/v1/{owner}/read", **{key: selected})
                    self.assertEqual(status, 200, body)
                    if owner == "memory":
                        self.assertEqual(body["body"].encode(), store.read(visible[hit["ref"]])["data"])
                    else:
                        actual = (base64.b64decode(body["content"], validate=True)
                                  if body["encoding"] == "base64" else body["content"].encode())
                        self.assertEqual(actual, BINARY if hit["ref"].endswith("bytes.bin") else TEXT.encode())
        with self.assertRaises(PermissionError):
            services.caller()  # worker/request binding must not leak

    def check_unconfigured_http_not_ready(self, store):
        services = self.services(None, "unconfigured-http-sql")
        app = build_http_api(services, FixtureAuth())
        before = len(self.runtime.models.calls)
        for owner in ("desk", "memory"):
            status, value = self.http(app, f"/v1/{owner}/search", query=TEXT)
            self.assertEqual((status, value.get("error")), (503, "source_unavailable"), value)
        self.assertEqual(len(self.runtime.models.calls), before)


if __name__ == "__main__":
    import unittest
    unittest.main(verbosity=1)