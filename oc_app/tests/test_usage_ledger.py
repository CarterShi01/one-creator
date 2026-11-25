"""This OC's usage ledger: who counts as whom, what a client may report, what the routes and Tools declare."""
import asyncio
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from contexture import Principal
from contexture.usage import InMemoryUsageLedger, LedgerTelemetry

from oc_app.http_api.routes import HUMAN_ROUTES, ROUTE_SUBJECTS, ApiRoute
from oc_app.http_api.routing import _record_use
from oc_app.http_api.usage import UsageHttpApplication
from oc_app.platform.usage import configure_usage_ledger, oc_actor, reset_usage_telemetry, usage_telemetry

HUMAN = Principal(subject="owner", claims={"credential_kind": "account_session"})
DESKTOP = Principal(subject="owner", client_id="oc-app_session-laptop", claims={"credential_kind": "app_session"})
AGENT = Principal(subject="owner", client_id="claude-code", claims={"credential_kind": "oauth_mcp"})
HOSTING = Principal(subject="owner", client_id="oc-hand-build-01", claims={"credential_kind": "hand"})
MACHINE = Principal(subject="owner", client_id="oc-client-ci", claims={"credential_kind": "client"})


def request(app, method: str, path: str, *, query: bytes = b"", body: dict | None = None,
            headers: list[tuple[bytes, bytes]] | None = None) -> tuple[int, dict]:
    messages: list[dict] = []
    payload = json.dumps(body or {}).encode()

    async def receive():
        return {"type": "http.request", "body": payload, "more_body": False}

    async def send(message):
        messages.append(message)

    scope = {"type": "http", "method": method, "path": path, "query_string": query, "headers": headers or []}
    assert asyncio.run(app.try_handle(scope, receive, send))
    return messages[0]["status"], json.loads(messages[1]["body"] or b"{}")


class UsageLedgerTests(unittest.TestCase):
    def setUp(self):
        self.ledger = InMemoryUsageLedger()
        reset_usage_telemetry(LedgerTelemetry(self.ledger, actor_of=oc_actor))
        self.addCleanup(reset_usage_telemetry, None)

        async def authenticate(_request):
            return HUMAN
        self.app = UsageHttpApplication(authenticate)

    def test_who_counts_as_whom(self):
        self.assertEqual(oc_actor(HUMAN), "human")
        # The desktop app's own session carries a client id but is a person.
        self.assertEqual(oc_actor(DESKTOP), "human")
        self.assertEqual(oc_actor(AGENT), "agent")
        self.assertEqual(oc_actor(HOSTING), "agent")
        self.assertEqual(oc_actor(MACHINE), "system")
        self.assertEqual(oc_actor(None), "system")

    def test_a_client_reports_what_a_person_opened_and_reads_it_back(self):
        status, _ = request(self.app, "POST", "/v1/usage/views", body={"subjects": ["project://site", "work://task/7"]})
        self.assertEqual(status, 202)
        # A background request (refresh, prefetch) is never a use.
        request(self.app, "POST", "/v1/usage/views", body={"subjects": ["project://docs"]},
                headers=[(b"x-contexture-intent", b"background")])
        status, body = request(self.app, "GET", "/v1/usage", query=b"prefix=project://")
        self.assertEqual(status, 200)
        self.assertEqual(body["schema"], "oc.usage/1")
        self.assertTrue(body["enabled"])
        rows = {row["subject"]: row for row in body["subjects"]}
        self.assertEqual(set(rows), {"project://site"})
        self.assertEqual(rows["project://site"]["counts"]["1d"], {"read": 1, "write": 0})
        self.assertEqual(rows["project://site"]["last_actor"], "human")
        status, body = request(self.app, "GET", "/v1/usage", query=b"prefix=work://task/&windows=7")
        self.assertEqual(list(body["subjects"][0]["counts"]), ["7d"])

    def test_reports_and_queries_are_bounded(self):
        for bad in ({"subjects": []}, {"subjects": ["secret://x"]}, {"subjects": ["project://a"] * 9}, {"subjects": "project://a"}):
            self.assertEqual(request(self.app, "POST", "/v1/usage/views", body=bad)[0], 422, bad)
        self.assertEqual(request(self.app, "GET", "/v1/usage", query=b"prefix=")[0], 422)
        self.assertEqual(request(self.app, "GET", "/v1/usage", query=b"prefix=account://")[0], 422)
        self.assertEqual(request(self.app, "DELETE", "/v1/usage")[0], 405)

        async def nobody(_request):
            return None
        self.assertEqual(request(UsageHttpApplication(nobody), "GET", "/v1/usage", query=b"prefix=project://")[0], 401)

    def test_switched_off_answers_empty(self):
        reset_usage_telemetry(None)
        with patch.dict(os.environ, {"OC_USAGE_LEDGER": "off"}):
            self.assertIsNone(usage_telemetry())
            status, body = request(self.app, "GET", "/v1/usage", query=b"prefix=project://")
        self.assertEqual((status, body["enabled"], body["subjects"]), (200, False, []))

    def test_the_ledger_lives_where_the_storage_layout_says(self):
        reset_usage_telemetry(None)
        with tempfile.TemporaryDirectory() as root, patch.dict(os.environ, {"OC_USAGE_LEDGER": ""}):
            from storage.api import StorageCatalog
            configure_usage_ledger(StorageCatalog(storage_root=root).location("oc.usage-ledger").path)
            self.addCleanup(configure_usage_ledger, None)
            telemetry = usage_telemetry()
            self.assertIs(telemetry, usage_telemetry())
            telemetry.record_use(subjects=["project://site"], action="write", node="x", principal=AGENT)
            telemetry.ledger.flush()
            self.assertTrue((Path(root) / "state" / "usage.sqlite").is_file())
            reset_usage_telemetry(None)

    def test_human_writes_are_recorded_from_their_route_declaration(self):
        routes = {(route.method, route.path) for route in HUMAN_ROUTES}
        # Every declared route exists, and only writes are declared.
        self.assertLessEqual(set(ROUTE_SUBJECTS), routes)
        self.assertTrue(all(method == "POST" for method, _ in ROUTE_SUBJECTS))
        write = ApiRoute("POST", "/v1/project-resources/write", "project_api", "write_resource")
        _record_use({}, write, {"subject_ref": "project://site", "ref": "project://site/context/notes/a.md"}, {}, HUMAN)
        _record_use({}, ApiRoute("POST", "/v1/work/tasks/move", "work_api", "move_task"), {"task_id": "12"}, {}, HUMAN)
        _record_use({}, ApiRoute("POST", "/v1/project-resources/write", "project_api", "write_resource"),
                    {"subject_ref": "team://role/x"}, {}, HUMAN)  # not a project: ignored
        _record_use({}, ApiRoute("GET", "/v1/actions", "actions_api", "list_actions"), {}, {}, HUMAN)  # undeclared
        rows = {row.subject: row for row in self.ledger.query()}
        self.assertEqual(set(rows), {"project://site", "work://task/12"})
        self.assertEqual(rows["project://site"].counts["1d"]["write"], 1)

    def test_the_four_resources_tools_declare_their_subjects(self):
        from oc_app.capabilities.project.knowledge_tools import ReadProjectResource, WriteProjectResource
        from oc_app.capabilities.project.role import GetProject
        from oc_app.capabilities.team.management import CreateDraft, GetRole
        from oc_app.capabilities.work.claim import ClaimTask
        from oc_app.capabilities.work.role import GetTask, MoveTask
        self.assertEqual(ReadProjectResource.subjects({"project": "site"}, None), ("project://site",))
        self.assertEqual(WriteProjectResource.subjects({"project": "site"}, None), ("project://site",))
        self.assertEqual(GetProject.subjects({"slug": "site"}, None), ("project://site",))
        self.assertEqual(GetTask.subjects({"task_id": 12}, None), ("work://task/12",))
        self.assertEqual(MoveTask.subjects({"task_id": "12"}, None), ("work://task/12",))
        self.assertEqual(ClaimTask.subjects({"task_id": "12"}, None), ("work://task/12",))
        self.assertEqual(GetRole.subjects({"name": "reviewer"}, None), ("team://role/reviewer",))
        self.assertEqual(CreateDraft.subjects({"name": ""}, None), ())


if __name__ == "__main__":
    unittest.main()
