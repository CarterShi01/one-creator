import asyncio
import gc
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest

from contexture import Principal

from oc_app.http_api.routes import HUMAN_ROUTES
from oc_app.http_api.routing import ModuleRouteHttpApplication
from oc_app.tests.check_space import Space


class ProjectTypeHttpTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(
            prefix="oc-project-type-http-", dir=str(Path(tempfile.gettempdir()).resolve()),
        )
        self.space = Space(Path(self.temp.name).resolve())
        self.space.project("demo")
        self.resolutions = []
        self.known = {"goal", "area"}
        self.authorized = True
        self.space.projects.type_role_resolver = self.resolve

        async def authenticate(request):
            return Principal(subject="founder", claims={"credential_kind": "app_session"}) if self.authorized else None

        self.http = ModuleRouteHttpApplication(
            authenticate, SimpleNamespace(project_api=self.space.projects), HUMAN_ROUTES,
        )

    def resolve(self, types):
        self.resolutions.append(list(types))
        missing = [value for value in types if value not in self.known]
        return {
            "types": types, "complete": not missing, "unresolved_types": missing,
            "required_roles": [{"type": value, "role_ref": f"team/{value}"} for value in types if value in self.known],
        }

    def tearDown(self):
        self.space.repository.factory.close_pooled()
        gc.collect()
        self.temp.cleanup()

    def request(self, body):
        async def call():
            messages = []

            async def receive():
                return {"type": "http.request", "body": json.dumps(body).encode(), "more_body": False}

            async def send(value):
                messages.append(value)

            await self.http.try_handle({
                "type": "http", "method": "POST", "path": "/v1/projects/update", "headers": [],
            }, receive, send)
            return messages[0]["status"], json.loads(messages[-1]["body"])
        return asyncio.run(call())

    def test_registered_route_uses_real_revision_and_type_owner(self):
        status, _ = self.request({"slug": "demo", "expected_revision": 1, "types": ["goal"]})
        self.assertEqual(status, 200)
        project = self.space.projects.get_project("demo")
        self.assertEqual(project["types"], ["goal"])
        self.assertEqual(project["revision"], 2)
        self.assertEqual(self.request({"slug": "demo", "expected_revision": 1, "types": []})[0], 409)

    def test_removal_still_resolves_old_types_and_does_not_bypass_missing_roles(self):
        self.request({"slug": "demo", "expected_revision": 1, "types": ["goal"]})
        self.known.clear()
        status, _ = self.request({"slug": "demo", "expected_revision": 2, "types": []})
        self.assertEqual(status, 422)
        self.assertEqual(self.resolutions[-1], ["goal"])
        self.assertEqual(self.space.projects.get_project("demo")["types"], ["goal"])

    def test_route_cannot_create_or_set_internal_owner_fields(self):
        self.assertEqual(self.request({"slug": "missing", "expected_revision": 1, "types": []})[0], 404)
        self.assertEqual(self.request({
            "slug": "demo", "expected_revision": 1, "types": [], "owner_ref": "principal://other",
        })[0], 422)
        self.authorized = False
        self.assertEqual(self.request({"slug": "demo", "expected_revision": 1, "types": []})[0], 401)

    def test_committed_type_change_with_report_failure_is_not_a_retryable_business_failure(self):
        def unavailable_history(**kwargs):
            raise OSError("injected evidence disk failure")

        self.space.projects.record_change = unavailable_history
        with self.assertLogs(level="ERROR"):
            status, value = self.request({"slug": "demo", "expected_revision": 1, "types": ["goal"]})
        self.assertEqual(status, 503)
        self.assertEqual(value, {
            "error": "operation_evidence_incomplete", "committed": True, "retry_safe": False,
        })
        project = self.space.projects.get_project("demo")
        self.assertEqual(project["types"], ["goal"])
        self.assertEqual(project["revision"], 2)


if __name__ == "__main__":
    unittest.main()
