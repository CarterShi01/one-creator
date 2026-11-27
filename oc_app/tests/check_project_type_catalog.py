"""The Type UI is a visibility-preserving read projection, not a new registry."""

from __future__ import annotations

import json
import unittest

from contexture import Principal

from oc_app.http_api.project_types import ProjectTypesHttpQuery
from oc_app.modules.project.application.type_catalog import ProjectTypeCatalog


VERSION = {
    "graph_id": "team", "node_id": "goal", "revision": "12",
    "generation_uuid": "00000000-0000-4000-8000-000000000001",
    "skill_node_ids": ["review"], "reference": "team/goal@12",
    "definition_digest": "must-not-expand-the-human-metadata-contract",
}


class Projects:
    def list_projects(self):
        return {"projects": [
            {"slug": "visible", "title": "Visible", "revision": 4,
             "status": "active", "types": ["goal", "missing"]},
            {"slug": "other", "title": "Other", "revision": 2,
             "status": "paused", "types": ["custom"]},
        ]}


class Team:
    def list_roster(self):
        return {"roles": [
            {"name": "goal", "origin": "builtin", "title": "Goal",
             "description": "Review outcomes", "skills": ["review"],
             "compatible_harnesses": ["codex"], "graph_version": VERSION},
            {"name": "custom", "origin": "captured", "description": "Custom method"},
            {"name": "helper", "origin": "builtin", "description": "Not a built-in Type"},
            {"name": "not/a/type", "origin": "builtin"},
        ], "candidates": [{"name": "not-yet-accepted"}]}


class CatalogTests(unittest.TestCase):
    def test_existing_types_roles_versions_and_missing_dependencies(self):
        value = ProjectTypeCatalog(Projects(), Team()).list_catalog()
        self.assertEqual(value["schema"], "oc.project-types/1")
        entries = {row["key"]: row for row in value["entries"]}
        self.assertEqual(set(entries), {"goal", "missing", "custom", "helper"})
        self.assertEqual(entries["goal"]["usage"], "builtin-type")
        self.assertEqual(entries["custom"]["origin"], "captured")
        self.assertEqual(entries["custom"]["usage"], "in-use")
        self.assertEqual(entries["helper"]["usage"], "role-candidate")
        self.assertEqual(entries["missing"]["status"], "missing")
        self.assertIsNone(entries["missing"]["graph_version"])
        self.assertEqual(entries["missing"]["projects"][0]["slug"], "visible")
        self.assertEqual(entries["goal"]["graph_version"]["revision"], "12")
        self.assertNotIn("definition_digest", entries["goal"]["graph_version"])
        self.assertEqual(entries["goal"]["skills"], ["review"])
        self.assertEqual(entries["goal"]["compatible_harnesses"], ["codex"])

    def test_authorities_are_read_fresh_and_never_mutated(self):
        projects = Projects()
        before = projects.list_projects()
        first = ProjectTypeCatalog(projects, Team()).list_catalog()
        first["projects"][0]["types"].append("client-mutation")
        self.assertEqual(projects.list_projects(), before)

    def test_team_failure_is_not_an_empty_or_missing_type_catalog(self):
        class Offline(Team):
            def list_roster(self):
                raise RuntimeError("Team authority unavailable")
        with self.assertRaisesRegex(RuntimeError, "unavailable"):
            ProjectTypeCatalog(Projects(), Offline()).list_catalog()

    def test_incomplete_version_is_not_presented_as_pinned(self):
        class Broken(Team):
            def list_roster(self):
                return {"roles": [{"name": "goal", "graph_version": {"revision": "1"}}]}
        with self.assertRaisesRegex(RuntimeError, "incomplete graph version"):
            ProjectTypeCatalog(Projects(), Broken()).list_catalog()

    def test_reference_counts_only_use_the_owner_filtered_project_list(self):
        class VisibleOnly(Projects):
            def list_projects(self):
                return {"projects": [super().list_projects()["projects"][0]]}
        value = ProjectTypeCatalog(VisibleOnly(), Team()).list_catalog()
        self.assertEqual([row["slug"] for row in value["projects"]], ["visible"])
        custom = next(row for row in value["entries"] if row["key"] == "custom")
        self.assertEqual(custom["projects"], [])
        self.assertEqual(custom["usage"], "role-candidate")


class HttpTests(unittest.IsolatedAsyncioTestCase):
    async def request(self, authenticate, *, method="GET", path="/v1/projects/types", catalog=None):
        messages = []
        async def send(value):
            messages.append(value)
        controller = ProjectTypesHttpQuery(authenticate, catalog or ProjectTypeCatalog(Projects(), Team()))
        handled = await controller.try_handle({"type": "http", "method": method, "path": path, "headers": []}, send)
        status = next((message["status"] for message in messages if message["type"] == "http.response.start"), None)
        body = b"".join(message.get("body", b"") for message in messages if message["type"] == "http.response.body")
        return handled, status, json.loads(body) if body else None

    async def test_authentication_is_required(self):
        async def anonymous(_request):
            return None
        self.assertEqual(await self.request(anonymous), (True, 401, {"error": "unauthorized"}))

    async def test_read_only_closed_path_and_success(self):
        async def authenticated(_request):
            return Principal(subject="owner", claims={"credential_kind": "account_session"})
        handled, status, value = await self.request(authenticated)
        self.assertTrue(handled)
        self.assertEqual(status, 200)
        self.assertEqual(value["schema"], "oc.project-types/1")
        self.assertEqual(await self.request(authenticated, method="POST"), (False, None, None))
        self.assertEqual(await self.request(authenticated, path="/v1/projects/types/other"), (False, None, None))

    async def test_owner_permission_and_outage_remain_explicit(self):
        async def authenticated(_request):
            return Principal(subject="owner", claims={"credential_kind": "account_session"})
        class Forbidden(Team):
            def list_roster(self):
                raise PermissionError("team.read required")
        self.assertEqual((await self.request(authenticated, catalog=ProjectTypeCatalog(Projects(), Forbidden())))[1], 403)
        class Offline(Team):
            def list_roster(self):
                raise RuntimeError("offline")
        self.assertEqual((await self.request(authenticated, catalog=ProjectTypeCatalog(Projects(), Offline())))[1], 503)


if __name__ == "__main__":
    unittest.main()
