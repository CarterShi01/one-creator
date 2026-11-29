from __future__ import annotations

from pathlib import Path
import base64
import tempfile
import unittest

from oc_app.modules.project.application.portability import ProjectPortability
from oc_app.modules.account.adapters.sharing_store import SharingRepository
from oc_app.modules.account.application.sharing import AccountSharing
from oc_app.modules.account.domain.sharing import SharingActor
from oc_app.platform.change_operations import ChangeOperations
from oc_app.platform.resource_package import build_resource_package
from oc_app.tests.test_account_sharing import Catalog, Center
from oc_app.tests.check_space import NOW, Space
from contexture import Principal
from contexture.core.principal import bound


def types(names):
    return {
        "complete": not names, "required_roles": [],
        "unresolved_types": names,
    }


class ProjectPortabilityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(
            prefix="oc-project-package-", dir=str(Path(tempfile.gettempdir()).resolve()),
        )
        self.space = Space(Path(self.temp.name).resolve())
        self.space.project("demo")
        self.space.project("private-other")
        self.space.projects.write_resource("project://demo", ref="notes/a.md", body="note")
        self.space.projects.write_resource("project://demo", ref="resources/b.md", body="resource")
        self.space.projects.write_resource("project://private-other", ref="notes/secret.md", body="other project")
        self.port = ProjectPortability(
            projects=self.space.projects, folder=self.space.space.folder,
            resolve_types=types, clock=lambda: NOW,
        )

    def tearDown(self):
        self.space.repository.factory.close_pooled()
        self.temp.cleanup()

    def test_selected_project_not_the_whole_space_is_exported(self):
        package = self.port.snapshot("demo")
        self.assertEqual(set(package.files), {"notes/a.md", "resources/b.md"})
        self.assertNotIn("owner_ref", package.manifest["metadata"]["project"])
        self.assertNotIn("other project", repr(package.files))

    def test_selection_restricts_materials_and_rejects_runtime_or_missing_paths(self):
        package = self.port.snapshot("demo", paths=["notes/a.md"])
        self.assertEqual(set(package.files), {"notes/a.md"})
        for paths in (["work/lease.json"], ["../private-other"], ["notes/missing.md"]):
            with self.subTest(paths=paths), self.assertRaises(ValueError):
                self.port.snapshot("demo", paths=paths)

    def test_import_uses_a_new_project_and_owner_writes_then_resumes(self):
        package = self.port.snapshot("demo")
        preview = self.port.preview(package)
        self.assertTrue(preview["can_commit"])
        result = self.port.commit(package, preview)
        self.assertEqual(result["status"], "imported")
        project = self.space.projects.get_project("demo-shared")
        self.assertEqual(project["status"], "active")
        self.assertEqual(self.space.projects.read_resource(
            "project://demo-shared", ref="notes/a.md",
        )["content"], "note")
        self.assertEqual(self.space.projects.get_project("demo")["revision"], 1)

    def test_existing_targets_are_never_silently_overwritten(self):
        package = self.port.snapshot("demo")
        preview = self.port.preview(package, target_slug="demo")
        self.assertFalse(preview["can_commit"])
        with self.assertRaises(RuntimeError):
            self.port.commit(package, preview)
        self.assertEqual(self.space.projects.get_project("demo")["revision"], 1)

    def test_received_documents_are_material_not_automatically_trusted_documents(self):
        package = build_resource_package(
            kind="project", source={"ref": "project://from-friend", "title": "Friend", "revision": "1"},
            metadata={"project": {"title": "Friend", "description": "", "types": [], "tags": []}},
            files={"documents/adr/decision.md": b"not automatically trusted"}, created_at=NOW,
        )
        preview = self.port.preview(package)
        self.assertEqual(preview["files"][0]["path"], "resources/shared-documents/adr/decision.md")
        self.assertEqual(self.port.commit(package, preview)["status"], "imported")
        self.assertEqual(self.space.projects.read_resource(
            "project://from-friend-shared", ref="resources/shared-documents/adr/decision.md",
        )["content"], "not automatically trusted")

    def test_missing_types_and_destination_collisions_block_before_mutation(self):
        package = build_resource_package(
            kind="project", source={"ref": "project://typed", "title": "Typed", "revision": "1"},
            metadata={"project": {"title": "Typed", "description": "", "types": ["missing"], "tags": []}},
            files={}, created_at=NOW,
        )
        self.assertFalse(self.port.preview(package)["can_commit"])
        package = build_resource_package(
            kind="project", source={"ref": "project://collision", "title": "Collision", "revision": "1"},
            metadata={"project": {"title": "Collision", "description": "", "types": [], "tags": []}},
            files={"documents/a.md": b"a", "resources/shared-documents/a.md": b"b"},
            created_at=NOW,
        )
        self.assertIn("import_destination_collision", self.port.preview(package)["conflicts"])

    def test_one_account_import_groups_its_real_file_writes_in_one_operation(self):
        package = self.port.snapshot("demo")
        center = Center()
        center.sent["fixture"] = {
            "id": "share_fixture", "package_digest": package.digest,
            "package_base64": base64.b64encode(package.data).decode("ascii"),
        }
        operations = ChangeOperations(
            history=self.space.history, project_api=self.space.projects,
            tenant_id="test", authorize=lambda path, action: None,
            clock=lambda: NOW,
        )
        service = AccountSharing(
            repository=SharingRepository(factory=self.space.repository.factory),
            actor=lambda: SharingActor(
                "principal://founder", interactive=True,
                identity_links=(("https://identity.test", "person_owner"),),
            ),
            projects=self.port, team=self.port, catalog=Catalog(),
            client=lambda: center, clock=lambda: NOW,
            group_changes=operations.owner_scope,
        )
        principal = Principal(
            subject="founder", scopes=frozenset({"oc:founder"}),
            claims={"founder": True, "credential_kind": "app_session"},
        )
        with bound(principal):
            preview = service.import_preview("share_fixture")["preview"]
            result = service.import_commit(preview["id"], preview["digest"])["result"]
            rows = operations.operations("projects/demo-shared")["operations"]
        self.assertEqual(result["status"], "imported")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["status"], "completed")
        # Two files and their two folders, each with a separate metadata facet.
        self.assertEqual(rows[0]["resource_count"], 8)


if __name__ == "__main__":
    unittest.main()
