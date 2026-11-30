from __future__ import annotations

import base64
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import types
import unittest
from unittest.mock import patch

from contexture import Principal
from contexture.core.principal import bound
from storage import FileConflict, UnsafePath
from storage.providers.local import LocalContentConfig, LocalContentStore

from oc_app.modules.project.adapters.content_storage import ContentProjectContextStorage
from oc_app.modules.project.adapters.project_files import (
    ProjectFiles, ProjectResourceAuditError, ProjectResourceConflict, ProjectResourceError, ProjectResourceLimit,
    ProjectResourceVersionUnavailable,
)
from oc_app.modules.project.adapters.resource_layout import CanonicalProjectFolder
from oc_app.modules.project.adapters.resource_metadata import ProjectResourceMetadata
from oc_app.modules.project.application import ProjectApplication
from oc_app.modules.project.application.portability import ProjectPortability
from oc_app.modules.project.context_storage import ProjectContextStorage
from oc_app.modules.project.domain import Project
from oc_app.modules.space.adapters import ContentSpaceFolder
from oc_app.platform.change_operations import ChangeOperations
from oc_app.platform.file_history import FileHistory
from oc_app.platform.resource_package import build_resource_package
from oc_app.platform.context_storage import ContextConflict
from oc_app.kernel.failures import CodedBusinessFailure, RevisionConflict


NOW = "2026-11-27T09:00:00Z"


class Projects:
    def __init__(self) -> None:
        self.rows: dict[str, Project] = {}

    def projects(self) -> list[Project]:
        return list(self.rows.values())

    def project(self, slug: str) -> Project:
        if slug not in self.rows:
            raise KeyError(slug)
        return self.rows[slug]

    def put(self, candidate: Project, *, expected_revision: int | None) -> bool:
        current = self.rows.get(candidate.slug)
        if (current.revision if current is not None else None) != expected_revision:
            return False
        self.rows[candidate.slug] = candidate
        return True


class ProjectUniversalResourcesTests(unittest.TestCase):
    def setUp(self) -> None:
        scratch = Path.cwd() / ".gen" / "project-checks"
        scratch.mkdir(parents=True, exist_ok=True)
        self.directory = tempfile.TemporaryDirectory(prefix="resources-", dir=scratch)
        self.store = LocalContentStore(LocalContentConfig(root=Path(self.directory.name)).validate())
        self.store.initialize()
        self.store.mkdir("content/projects")
        self.history = FileHistory(self.store, clock=lambda: NOW)
        self.content = ContentProjectContextStorage(self.store, history=self.history)
        self.authorized: list[tuple[str, bool]] = []

        def authorize(slug: str, write: bool) -> str:
            self.authorized.append((slug, write))
            return "founder"

        self.context = ProjectContextStorage(
            authorize=authorize, context_factory=self.content.project_context,
            require_content_ready=self.store.require_ready)
        self.repository = Projects()
        self.repository.put(Project(
            slug="demo", title="Research", owner_ref="principal://founder",
            revision=1, created_at=NOW, updated_at=NOW), expected_revision=None)
        self.app = ProjectApplication(
            self.repository, clock=lambda: NOW, context_storage=self.context,
            context_authorize=lambda slug, write: None)
        self.raw = self.store.scope("content/projects/demo")
        self.port = ProjectPortability(
            projects=self.app, folder=ContentSpaceFolder(self.store, self.history, local=True),
            resolve_types=lambda names: {
                "complete": not names, "required_roles": [], "unresolved_types": names,
            }, clock=lambda: NOW)

    def tearDown(self) -> None:
        self.directory.cleanup()

    def write(self, path: str, content: str = "first") -> dict:
        return self.app.write_resource("project://demo", ref=path, body=content)

    def test_empty_project_is_empty_and_arbitrary_paths_support_cross_folder_moves(self) -> None:
        self.assertEqual(self.app.list_resources("project://demo")["entries"], [])
        self.app.mkdir_resource("project://demo", path="访谈")
        first = self.write("访谈/summary.csv", "name,value\nA,1")
        moved = self.app.move_resource(
            "project://demo", source="访谈/summary.csv", target="conclusions.csv",
            expected_etag=first["etag"])
        self.assertEqual(moved["ref"], "project://demo/context/conclusions.csv")
        self.assertEqual(self.app.read_resource(
            "project://demo", ref=moved["ref"])["content"], "name,value\nA,1")
        self.assertTrue(all(row["editable"] for row in self.app.list_resources("project://demo")["entries"]))
        with self.assertRaises((ProjectResourceConflict, ContextConflict, ValueError)):
            self.write("conclusions.csv", "overwrite")

    def test_legacy_genres_have_one_canonical_uri_and_one_physical_write_authority(self) -> None:
        self.raw.write("documents/design/a.md", b"legacy", create_only=True)
        value = self.app.read_resource("project://demo", ref="design/a.md")
        self.assertEqual(value["ref"], "project://demo/context/design/a.md")
        self.app.write_resource(
            "project://demo", ref=value["ref"], body="updated", expected_etag=value["etag"])
        self.assertEqual(self.raw.read("documents/design/a.md", byte_budget=100)["data"], b"updated")
        with self.assertRaises(FileNotFoundError):
            self.raw.stat("design/a.md")
        self.assertEqual(self.app.read_resource(
            "project://demo", ref="projects/demo/documents/design/a.md")["content"], "updated")
        with self.assertRaises(UnsafePath):
            self.app.read_resource("project://demo", ref="documents/design/a.md")
        with self.assertRaises(ValueError):
            self.app.write_resource(
                "project://demo", ref="projects/demo/documents/design/a.md",
                body="alias write", expected_etag=value["etag"])

    def test_colliding_physical_layout_does_not_select_or_overwrite_either_body(self) -> None:
        self.raw.write("documents/design/a.md", b"legacy", create_only=True)
        self.raw.write("design/a.md", b"new", create_only=True)
        with self.assertRaises(ProjectResourceConflict):
            self.app.read_resource("project://demo", ref="design/a.md")
        preview = self.app.preview_resource_layout_migration("project://demo")
        self.assertFalse(preview["can_apply"])
        with self.assertRaises(ProjectResourceConflict):
            self.app.apply_resource_layout_migration("project://demo", plan=preview)
        self.assertEqual(self.raw.read("documents/design/a.md", byte_budget=100)["data"], b"legacy")
        self.assertEqual(self.raw.read("design/a.md", byte_budget=100)["data"], b"new")

    def test_stray_entries_under_legacy_documents_never_block_everyday_access(self) -> None:
        self.raw.write("documents/design/a.md", b"legacy", create_only=True)
        self.raw.write("documents/.DS_Store", b"\x00os", create_only=True)
        self.raw.write("documents/readme.md", b"loose note", create_only=True)
        self.raw.write("documents/drafts/x.md", b"draft", create_only=True)
        self.raw.write("documents/runbook", b"a file named like a genre", create_only=True)
        names = [row["name"] for row in self.app.list_resources("project://demo")["entries"]]
        self.assertIn("design", names)
        self.assertNotIn("documents", names)
        self.assertEqual(self.app.read_resource("project://demo", ref="design/a.md")["content"], "legacy")
        self.write("notes/new.md", "fresh")
        self.assertEqual(self.app.read_resource("project://demo", ref="notes/new.md")["content"], "fresh")
        for path, body in (("documents/.DS_Store", b"\x00os"), ("documents/readme.md", b"loose note"),
                           ("documents/drafts/x.md", b"draft")):
            self.assertEqual(self.raw.read(path, byte_budget=100)["data"], body)

    def test_reserved_paths_and_case_aliases_are_rejected(self) -> None:
        for path in ("project.md", "Project.JSON", "project-resources.json",
                     ".oc-meta/x.json", "ordinary/.private/x", "../outside"):
            with self.subTest(path=path), self.assertRaises((UnsafePath, ValueError)):
                self.write(path)
        self.write("Letters/a.md")
        with self.assertRaises((ProjectResourceConflict, ContextConflict)):
            self.write("letters/b.md")

    def test_binary_is_detected_by_bytes_in_every_folder_and_text_truncation_is_utf8_safe(self) -> None:
        self.app.upload_resource(
            "project://demo", ref="design/image.txt",
            content=base64.b64encode(b"\x00\xffbody").decode("ascii"))
        binary = self.app.read_resource("project://demo", ref="design/image.txt")
        self.assertEqual(binary["encoding"], "base64")
        with self.assertRaises(ValueError):
            self.app.write_resource(
                "project://demo", ref="design/image.txt", body="damaged", expected_etag=binary["etag"])
        text = self.write("image.bin", "你好")
        value = self.app.read_resource("project://demo", ref=text["ref"], byte_budget=4)
        self.assertEqual((value["content"], value["encoding"], value["truncated"]), ("你", "utf-8", True))

    def test_metadata_cas_classification_and_curation_have_separate_authority(self) -> None:
        first = self.write("ideas/a.md")
        metadata = self.app.update_resource_metadata(
            "project://demo", ref=first["ref"], expected_revision=0,
            doc_type="interview-summary", tags=["访谈", "evidence"])
        self.assertEqual(metadata["revision"], 1)
        self.assertEqual(metadata["curation_state"], "not_curated")
        with self.assertRaises(ProjectResourceConflict):
            self.app.update_resource_metadata(
                "project://demo", ref=first["ref"], expected_revision=0, tags=["stale"])
        with self.assertRaises(ValueError):
            self.app.update_resource_metadata(
                "project://demo", ref=first["ref"], expected_revision=1,
                curation={"receipt_ref": "promotion://fake", "etag": first["etag"]})
        self.context.record_curation(
            "demo", "ideas/a.md", receipt_ref="promotion://approved", etag=first["etag"],
            expected_revision=1)
        self.assertEqual(self.app.read_resource_metadata(
            "project://demo", ref=first["ref"])["curation_state"], "curated")
        self.app.write_resource(
            "project://demo", ref=first["ref"], body="changed", expected_etag=first["etag"])
        self.assertEqual(self.app.read_resource_metadata(
            "project://demo", ref=first["ref"])["curation_state"], "modified_after_curation")

    def test_move_trash_and_history_style_restore_preserve_metadata_and_provenance(self) -> None:
        first = self.write("design/a.md")
        self.app.update_resource_metadata(
            "project://demo", ref=first["ref"], expected_revision=0, doc_type="finding",
            tags=["kept"], provenance={"kind": "work_result", "source_refs": ["work://task/42"]})
        moved = self.app.move_resource(
            "project://demo", source="design", target="findings",
            expected_etag=self.app.list_resources("project://demo")["entries"][0]["etag"])
        self.assertEqual(moved["kind"], "directory")
        removed = self.app.trash_resource(
            "project://demo", path="findings/a.md", expected_etag=first["etag"])
        entry = self.history.entry(removed["history"][0])
        content = self.history.content(entry["before"])
        self.app.upload_resource(
            "project://demo", ref="findings/a.md", content=base64.b64encode(content).decode("ascii"))
        metadata = self.app.read_resource_metadata("project://demo", ref="findings/a.md")
        self.assertEqual((metadata["doc_type"], metadata["tags"]), ("finding", ["kept"]))
        self.assertEqual(metadata["provenance"]["source_refs"], ["work://task/42"])
        self.assertFalse(metadata["deleted"])
        with self.assertRaises(ValueError):
            self.app.update_resource_metadata(
                "project://demo", ref="findings/a.md", expected_revision=metadata["revision"],
                provenance={"kind": "local"})

    def test_committed_move_metadata_failure_has_explicit_same_key_repair(self) -> None:
        first = self.write("notes/a.md")
        self.app.update_resource_metadata(
            "project://demo", ref=first["ref"], expected_revision=0, tags=["preserved"])
        with patch.object(ProjectResourceMetadata, "save", side_effect=OSError("disk unavailable")):
            with self.assertRaises(ProjectResourceAuditError) as raised:
                self.app.move_resource(
                    "project://demo", source="notes/a.md", target="results/a.md",
                    expected_etag=first["etag"])
        self.assertTrue(raised.exception.committed)
        status = self.app.resource_recovery_status("project://demo")
        self.assertTrue(status["pending"])
        self.assertEqual(raised.exception.recovery_id, status["id"])
        with self.assertRaises(PermissionError):
            self.content._files.for_project("another", "demo").repair_metadata(status["id"])
        with self.assertRaises(ProjectResourceError):
            self.app.read_resource("project://demo", ref="results/a.md")
        repaired = self.app.repair_resource_mutation("project://demo", recovery_id=status["id"])
        self.assertEqual(repaired["status"], "repaired")
        self.assertEqual(self.app.read_resource_metadata(
            "project://demo", ref="results/a.md")["tags"], ["preserved"])

    def test_unapplied_move_repair_does_not_replay_the_body_command(self) -> None:
        first = self.write("notes/a.md")
        with patch.object(CanonicalProjectFolder, "move", side_effect=OSError("move refused")):
            with self.assertRaises(OSError):
                self.app.move_resource(
                    "project://demo", source="notes/a.md", target="results/a.md",
                    expected_etag=first["etag"])
        status = self.app.resource_recovery_status("project://demo")
        repaired = self.app.repair_resource_mutation("project://demo", recovery_id=status["id"])
        self.assertEqual(repaired["status"], "not_applied")
        self.assertEqual(self.app.read_resource("project://demo", ref="notes/a.md")["content"], "first")
        with self.assertRaises(FileNotFoundError):
            self.app.read_resource("project://demo", ref="results/a.md")

    def test_empty_directory_receipt_recreates_structure_and_metadata(self) -> None:
        self.app.mkdir_resource("project://demo", path="interviews/empty")
        self.app.update_resource_metadata(
            "project://demo", ref="interviews/empty", expected_revision=0, tags=["keep"])
        etag = self.app.list_resources("project://demo")["entries"][0]["etag"]
        receipt = self.app.trash_resource("project://demo", path="interviews", expected_etag=etag)
        self.assertEqual(receipt["history"], [])
        self.assertEqual(receipt["directories"], ["interviews", "interviews/empty"])
        for path in receipt["directories"]:
            self.app.mkdir_resource("project://demo", path=path)
        metadata = self.app.read_resource_metadata("project://demo", ref="interviews/empty")
        self.assertEqual(metadata["tags"], ["keep"])
        self.assertFalse(metadata["deleted"])

    def test_exact_historical_body_is_authorized_and_missing_version_never_returns_latest(self) -> None:
        old = self.write("notes/a.md", "old")
        self.app.write_resource(
            "project://demo", ref=old["ref"], body="new", expected_etag=old["etag"])
        historical = self.app.read_resource_version(
            "project://demo", ref=old["ref"], expected_etag=old["etag"])
        self.assertEqual((historical["content"], historical["historical"]), ("old", True))
        with self.assertRaises(ProjectResourceVersionUnavailable):
            self.app.read_resource_version(
                "project://demo", ref=old["ref"], expected_etag="0" * 64)
        self.context._authorize = lambda slug, write: (_ for _ in ()).throw(PermissionError("revoked"))
        with self.assertRaises(PermissionError):
            self.app.read_resource_version(
                "project://demo", ref=old["ref"], expected_etag=old["etag"])

    def test_candidates_are_bounded_metadata_only_and_reauthorize_every_call(self) -> None:
        for i in range(5):
            self.write(f"interviews/person-{i}.md")
        with patch.object(CanonicalProjectFolder, "read", side_effect=AssertionError("body traversal")):
            result = self.app.context_candidates("project://demo", query="person", limit=2)
        self.assertEqual(len(result["candidates"]), 2)
        self.assertTrue(result["truncated"])
        self.assertTrue(self.authorized)
        self.context._authorize = lambda slug, write: (_ for _ in ()).throw(PermissionError("revoked"))
        with self.assertRaises(PermissionError):
            self.app.context_candidates("project://demo")

    def test_native_navigation_reopens_encoded_unicode_directories_through_owner_paths(self) -> None:
        written = self.write("访谈/summary.md")
        snapshot = self.app.navigation_snapshot()
        refs = {entry["ref"] for entry in snapshot["projects"][0]["resources"]}
        self.assertIn(written["ref"], refs)
        self.assertIn("project://demo/context/%E8%AE%BF%E8%B0%88", refs)

    def test_type_validation_and_archive_read_only_cover_new_metadata_and_file_operations(self) -> None:
        first = self.write("inbox/a.md")
        self.repository.rows["demo"] = self.repository.rows["demo"].model_copy(update={"types": ["required"]})
        with self.assertRaises(RuntimeError):
            self.app.update_resource_metadata("project://demo", ref=first["ref"], expected_revision=0, tags=["x"])
        with self.assertRaises(RuntimeError):
            self.app.mkdir_resource("project://demo", path="arbitrary")
        self.repository.rows["demo"] = self.repository.rows["demo"].model_copy(
            update={"types": [], "status": "archived"})
        with self.assertRaises(PermissionError):
            self.app.update_resource_metadata("project://demo", ref=first["ref"], expected_revision=0, tags=["x"])
        self.assertFalse(self.app.list_resources("project://demo")["writable"])

    def test_physical_conversion_previews_every_digest_preserves_refs_and_is_idempotent(self) -> None:
        self.raw.write("documents/design/a.md", b"legacy", create_only=True)
        self.raw.mkdir("documents/research/empty")
        self.write("notes/b.md", "unchanged")
        old = self.app.read_resource("project://demo", ref="design/a.md")
        self.app.update_resource_metadata(
            "project://demo", ref="design/a.md", expected_revision=0, tags=["kept"])
        plan = self.app.preview_resource_layout_migration("project://demo")
        self.assertTrue(plan["can_apply"])
        self.assertEqual(plan["files"], 2)
        self.assertTrue(all(row["etag"] for row in plan["inventory"] if row["kind"] == "file"))
        result = self.app.apply_resource_layout_migration("project://demo", plan=plan)
        self.assertEqual(result["status"], "applied")
        new = self.app.read_resource("project://demo", ref="design/a.md")
        self.assertEqual((old["ref"], old["etag"], old["content"]), (new["ref"], new["etag"], new["content"]))
        self.assertEqual(new["metadata"]["tags"], ["kept"])
        self.assertEqual(self.raw.stat("research/empty")["kind"], "directory")
        self.assertEqual(self.app.apply_resource_layout_migration(
            "project://demo", plan=plan)["status"], "already_applied")

    def test_interrupted_physical_conversion_resumes_the_exact_preview(self) -> None:
        self.raw.write("documents/design/a.md", b"legacy", create_only=True)
        plan = self.app.preview_resource_layout_migration("project://demo")
        from oc_app.modules.project.adapters.resource_migration import ProjectLayoutMigration
        with patch.object(ProjectLayoutMigration, "_evidence", side_effect=OSError("history offline")):
            with self.assertRaises(ProjectResourceAuditError):
                self.app.apply_resource_layout_migration("project://demo", plan=plan)
        with self.assertRaises(ProjectResourceError):
            self.app.list_resources("project://demo")
        self.assertEqual(self.app.apply_resource_layout_migration(
            "project://demo", plan=plan)["status"], "applied")
        self.assertEqual(self.app.read_resource("project://demo", ref="design/a.md")["content"], "legacy")

    def test_unknown_legacy_attachments_and_stale_migration_preview_block_without_writes(self) -> None:
        self.raw.write("documents/unknown/a.bin", b"unknown", create_only=True)
        plan = self.app.preview_resource_layout_migration("project://demo")
        self.assertFalse(plan["can_apply"])
        self.assertTrue(any(row["reason"] == "unknown_legacy_layout" for row in plan["blockers"]))
        self.raw.delete("documents", recursive=True)
        self.raw.write("documents/design/a.md", b"first", create_only=True)
        plan = self.app.preview_resource_layout_migration("project://demo")
        self.raw.write("documents/design/a.md", b"later")
        with self.assertRaises(ProjectResourceConflict):
            self.app.apply_resource_layout_migration("project://demo", plan=plan)
        with self.assertRaises(FileNotFoundError):
            self.raw.stat("design/a.md")

    def test_legacy_history_is_still_exact_after_physical_conversion(self) -> None:
        self.raw.write("documents/design/a.md", b"legacy", create_only=True)
        old = self.app.read_resource("project://demo", ref="design/a.md")
        self.app.write_resource(
            "project://demo", ref=old["ref"], body="new", expected_etag=old["etag"])
        plan = self.app.preview_resource_layout_migration("project://demo")
        self.app.apply_resource_layout_migration("project://demo", plan=plan)
        version = self.app.read_resource_version(
            "project://demo", ref=old["ref"], expected_etag=old["etag"])
        self.assertEqual((version["content"], version["historical"]), ("legacy", True))

    def test_directory_moves_keep_each_file_history_without_an_operation_journal(self) -> None:
        self.raw.write("documents/design/a.md", b"legacy", create_only=True)
        old = self.app.read_resource("project://demo", ref="design/a.md")
        current = self.app.write_resource(
            "project://demo", ref=old["ref"], body="new", expected_etag=old["etag"])
        etag = self.app.list_resources("project://demo")["entries"][0]["etag"]
        self.app.move_resource("project://demo", source="design", target="findings", expected_etag=etag)
        entries, _ = self.history.entries(prefix="projects/demo/documents/design/a.md")
        moved = next(entry for entry in entries if entry["op"] == "move")
        self.assertEqual(moved["target"], "projects/demo/findings/a.md")
        self.assertEqual(self.history.content(moved["after"]), b"new")
        version = self.app.read_resource_version(
            "project://demo", ref="findings/a.md", expected_etag=old["etag"])
        self.assertEqual(version["content"], "legacy")
        self.assertNotEqual(version["etag"], current["etag"])

    def test_hidden_legacy_attachments_are_reported_not_moved_or_deleted(self) -> None:
        self.raw.write("documents/design/.unknown.md", b"retained", create_only=True)
        preview = self.app.preview_resource_layout_migration("project://demo")
        self.assertFalse(preview["can_apply"])
        self.assertTrue(any(row["reason"] == "hidden_or_unknown_layout" for row in preview["blockers"]))
        self.assertEqual(self.raw.read("documents/design/.unknown.md", byte_budget=100)["data"], b"retained")

    def test_versioned_package_preserves_arbitrary_paths_metadata_binary_and_empty_directories(self) -> None:
        self.app.mkdir_resource("project://demo", path="empty")
        self.app.upload_resource(
            "project://demo", ref="interviews/raw.dat", content=base64.b64encode(b"\x00binary").decode("ascii"))
        self.app.update_resource_metadata(
            "project://demo", ref="interviews/raw.dat", expected_revision=0,
            doc_type="raw-interview", tags=["source"])
        package = self.port.snapshot("demo")
        self.assertEqual(package.manifest["metadata"]["project"]["schema"], "oc.project-declaration/2")
        preview = self.port.preview(package)
        self.assertTrue(preview["can_commit"])
        result = self.port.commit(package, preview)
        self.assertEqual(result["status"], "imported", result)
        self.assertEqual(self.app.read_resource(
            "project://demo-shared", ref="interviews/raw.dat")["encoding"], "base64")
        metadata = self.app.read_resource_metadata("project://demo-shared", ref="interviews/raw.dat")
        self.assertEqual((metadata["doc_type"], metadata["tags"]), ("raw-interview", ["source"]))
        self.assertEqual(metadata["provenance"]["kind"], "imported")
        self.assertEqual(metadata["curation_state"], "not_curated")
        self.assertTrue(any(row["name"] == "empty" for row in self.app.list_resources("project://demo-shared")["entries"]))

    def test_real_baseline_owner_decoder_rejects_the_new_package_declaration(self) -> None:
        package = self.port.snapshot("demo")
        source = subprocess.run(
            ["git", "--no-pager", "show", "ef4ab80c8:oc_app/modules/project/application/portability.py"],
            cwd=Path.cwd(), capture_output=True, text=True, check=True, encoding="utf-8").stdout
        legacy = types.ModuleType("oc_app.modules.project.application._baseline_portability")
        legacy.__package__ = "oc_app.modules.project.application"
        exec(compile(source, "<baseline-project-portability>", "exec"), legacy.__dict__)
        receiver = legacy.ProjectPortability(
            projects=self.app, folder=self.port.folder, resolve_types=self.port.resolve_types,
            clock=lambda: NOW)
        with self.assertRaisesRegex(ValueError, "share_project_declaration_invalid"):
            receiver.preview(package)

    def test_account_draft_edits_remain_importable_without_importing_curation_authority(self) -> None:
        first = self.write("design/a.md")
        self.context.record_curation(
            "demo", "design/a.md", receipt_ref="promotion://approved", etag=first["etag"],
            expected_revision=0, provenance={"kind": "work_result", "source_refs": ["work://task/42"]},
            doc_type="finding")
        original = self.port.snapshot("demo")
        edited = build_resource_package(
            kind="project", source=original.manifest["source"],
            metadata={**original.manifest["metadata"], "draft_edits": ["design/a.md"]},
            files={"design/a.md": b"edited in the fixed Account draft"}, created_at=NOW)
        plan = self.port.preview(edited)
        self.assertEqual(self.port.commit(edited, plan)["status"], "imported")
        metadata = self.app.read_resource_metadata("project://demo-shared", ref="design/a.md")
        self.assertIsNone(metadata["curation"])
        self.assertTrue(metadata["provenance"]["draft_edited"])
        self.assertEqual(
            metadata["provenance"]["lineage"][0]["source_curation"]["receipt_ref"], "promotion://approved")
        self.assertEqual(self.app.read_resource("project://demo", ref="design/a.md")["content"], "first")

    def test_legacy_packages_remain_conservative_and_frozen_package_bytes_do_not_change(self) -> None:
        package = build_resource_package(
            kind="project", source={"ref": "project://old", "title": "Old", "revision": "1"},
            files={"documents/adr/decision.md": b"old evidence"},
            metadata={"project": {"title": "Old", "description": "", "types": [], "tags": []}},
            created_at=NOW)
        preview = self.port.preview(package)
        self.assertEqual(preview["files"][0]["path"], "resources/shared-documents/adr/decision.md")
        frozen = (package.data, package.digest)
        self.assertEqual(self.port.commit(package, preview)["status"], "imported")
        self.write("later/new.md", "not in the frozen package")
        self.assertEqual((package.data, package.digest), frozen)

    def test_body_and_metadata_changes_share_existing_operation_and_history(self) -> None:
        operations = ChangeOperations(
            history=self.history, tenant_id="test", authorize=lambda path, action: None,
            project_api=self.app, clock=lambda: NOW)
        first = self.write("notes/a.md")
        self.app.update_resource_metadata(
            "project://demo", ref=first["ref"], expected_revision=0, tags=["audited"])
        with bound(Principal(subject="founder", scopes=frozenset({"oc:founder"}))):
            rows = operations.operations("projects/demo")["operations"]
            details = [operations.operation(row["id"]) for row in rows]
            detail = next(item for item in details if any(
                resource["projection"] == "structured" for resource in item["deltas"]))
            metadata_resource = next(resource for resource in detail["deltas"]
                                     if resource["projection"] == "structured")
            diff = operations.diff(detail["id"], metadata_resource["id"])
        self.assertEqual(len(rows), 2)
        self.assertTrue(all(row["status"] == "completed" for row in rows))
        self.assertEqual(diff["segments"][0]["kind"], "structured")
        entries, _ = self.history.entries(prefix="projects/demo/notes/a.md/project-resources.json")
        data = json.loads(self.history.content(entries[0]["after"]))
        self.assertEqual(data["records"]["notes/a.md"]["tags"], ["audited"])

    def test_metadata_facet_preserves_explicit_file_scoped_operation(self) -> None:
        operations = ChangeOperations(
            history=self.history, tenant_id="test", authorize=lambda path, action: None,
            project_api=self.app, clock=lambda: NOW)
        with operations.batch(intent="Scoped file edit", scope=["projects/demo/notes/a.md"], actor="founder"):
            first = self.write("notes/a.md")
            self.app.update_resource_metadata(
                "project://demo", ref=first["ref"], expected_revision=0, tags=["scoped"])
        with bound(Principal(subject="founder", scopes=frozenset({"oc:founder"}))):
            rows = operations.operations("projects/demo")["operations"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["status"], "completed")
        self.assertEqual(rows[0]["scope"], ["projects/demo/notes/a.md"])

    def test_peer_byte_read_preserves_binary_and_exceeds_tool_body_limit(self) -> None:
        data = b"\x00\xff" + b"x" * (1_048_576 + 19)
        written = self.app.upload_resource(
            "project://demo", ref="interviews/raw.bin",
            content=base64.b64encode(data).decode("ascii"))
        raw = self.app.read_resource_bytes("project://demo", ref=written["ref"])
        self.assertEqual(raw, {
            "data": data, "size": len(data), "etag": written["etag"], "truncated": False})
        partial = self.app.read_resource_bytes("project://demo", ref=written["ref"], byte_budget=3)
        self.assertEqual(partial["data"], b"\x00\xffx")
        self.assertTrue(partial["truncated"])
        self.assertEqual(partial["etag"], raw["etag"])
        for budget in (-1, True, 8_388_609):
            with self.subTest(budget=budget), self.assertRaises(ValueError):
                self.app.read_resource_bytes("project://demo", ref=written["ref"], byte_budget=budget)

    def test_peer_export_is_canonical_complete_and_keeps_metadata_without_writes(self) -> None:
        large = b"\x00" + b"x" * 1_048_600
        self.raw.write("documents/design/a.bin", large, create_only=True)
        self.app.mkdir_resource("project://demo", path="notes/documents/empty")
        self.app.update_resource_metadata(
            "project://demo", ref="design/a.bin", expected_revision=0, doc_type="evidence", tags=["kept"])
        before, _ = self.history.entries(prefix="projects/demo")
        exported = self.app.export_resource_tree("project://demo")
        after, _ = self.history.entries(prefix="projects/demo")
        self.assertEqual(exported["layout"], "oc.project-layout/2")
        self.assertEqual(exported["files"], {"design/a.bin": large})
        self.assertIn("notes/documents/empty", exported["directories"])
        self.assertEqual(exported["resources"]["design/a.bin"]["tags"], ["kept"])
        self.assertNotIn("curation_state", exported["resources"]["design/a.bin"])
        self.assertEqual(set(exported["resources"]), set(exported["files"]) | set(exported["directories"]))
        self.assertEqual(before, after)
        self.assertEqual(self.app.read_resource_bytes(
            "project://demo", ref="projects/demo/documents/design/a.bin", byte_budget=0)["etag"],
            hashlib.sha256(large).hexdigest())

    def test_peer_export_bounds_fail_before_body_traversal_and_never_return_truncation(self) -> None:
        self.write("interviews/a.md", "data")
        with patch.object(ProjectFiles, "read_bytes", side_effect=AssertionError("unexpected body read")):
            with self.assertRaises(ProjectResourceLimit):
                self.app.export_resource_tree("project://demo", max_entries=1)
            with self.assertRaises(ProjectResourceLimit):
                self.app.export_resource_tree("project://demo", max_file_bytes=1)
        with patch.object(ProjectFiles, "read_bytes", return_value={
            "data": b"da", "size": 4, "etag": "0" * 64, "truncated": True,
        }):
            with self.assertRaises(ProjectResourceLimit):
                self.app.export_resource_tree("project://demo")
        with patch.object(CanonicalProjectFolder, "list", side_effect=UnsafePath("symlink")):
            with self.assertRaises(UnsafePath):
                self.app.export_resource_tree("project://demo")

    def test_peer_export_has_no_sharing_package_entry_budget(self) -> None:
        count = 2001

        def listing(folder, path="", **kwargs):
            if not path:
                return [{"path": "materials", "name": "materials", "kind": "directory", "size": 0}]
            return [{"path": f"materials/{index}.txt", "name": f"{index}.txt", "kind": "file", "size": 0}
                    for index in range(count)]

        with (patch.object(CanonicalProjectFolder, "list", listing),
              patch.object(ProjectFiles, "read_bytes", return_value={
                  "data": b"", "size": 0, "etag": hashlib.sha256(b"").hexdigest(), "truncated": False,
              })):
            result = self.app.export_resource_tree("project://demo", max_entries=count + 1)
        self.assertEqual(len(result["files"]), count)

    def test_peer_export_total_byte_limit_is_checked_before_reading_any_body(self) -> None:
        self.write("a.md", "aa")
        self.write("b.md", "bb")
        with patch.object(ProjectFiles, "read_bytes", side_effect=AssertionError("body read before budget check")):
            with self.assertRaises(ProjectResourceLimit):
                self.app.export_resource_tree("project://demo", max_total_bytes=3)
        self.assertEqual(
            self.app.export_resource_tree("project://demo", max_total_bytes=4)["files"],
            {"a.md": b"aa", "b.md": b"bb"})
        for limit in (-1, True, 1_073_741_825):
            with self.subTest(limit=limit), self.assertRaises(ValueError):
                self.app.export_resource_tree("project://demo", max_total_bytes=limit)

    def test_peer_export_rejects_conflicting_legacy_authority(self) -> None:
        self.raw.write("documents/design/a.md", b"legacy", create_only=True)
        self.raw.write("design/a.md", b"collision", create_only=True)
        with self.assertRaises(ProjectResourceConflict):
            self.app.export_resource_tree("project://demo")

    def test_peer_metadata_import_preserves_external_lineage_strips_curation_and_is_idempotent(self) -> None:
        first = self.write("findings/a.md", "source")
        self.context.record_curation(
            "demo", "findings/a.md", receipt_ref="promotion://source-approved",
            etag=first["etag"], expected_revision=0, doc_type="finding",
            provenance={"kind": "work_result", "source_refs": ["work://task/42"]})
        self.app.mkdir_resource("project://demo", path="empty")
        exported = self.app.export_resource_tree("project://demo")
        self.app.upsert_project(slug="copy", title="Copy")
        for path in exported["directories"]:
            self.app.mkdir_resource("project://copy", path=path)
        for path, data in exported["files"].items():
            self.app.upload_resource(
                "project://copy", ref=path, content=base64.b64encode(data).decode("ascii"))
        source = {
            "ref": "space://export/fixture", "version": "oc.space/2", "digest": "a" * 64,
            "etags": {path: hashlib.sha256(data).hexdigest() for path, data in exported["files"].items()},
        }
        imported = self.app.import_resource_metadata(
            "project://copy", resources=exported["resources"], source=source)
        self.assertEqual(imported["imported"], len(exported["resources"]))
        metadata = self.app.read_resource_metadata("project://copy", ref="findings/a.md")
        self.assertEqual(metadata["revision"], 1)
        self.assertIsNone(metadata["curation"])
        self.assertEqual(metadata["provenance"]["kind"], "imported")
        self.assertEqual(metadata["provenance"]["source_etag"], first["etag"])
        self.assertEqual(metadata["provenance"]["lineage"][0]["source_curation"]["receipt_ref"],
                         "promotion://source-approved")
        replay = self.app.import_resource_metadata(
            "project://copy", resources=exported["resources"], source=source)
        self.assertEqual(replay["imported"], 0)
        self.assertEqual(replay["revisions"], imported["revisions"])

    def test_peer_metadata_import_rejects_changed_bodies_or_destination_metadata_without_partial_writes(self) -> None:
        self.write("a.md", "a")
        self.write("b.md", "b")
        resources = self.app.export_resource_tree("project://demo")["resources"]
        wrong = {"ref": "space://export/fixture", "etags": {
            "a.md": hashlib.sha256(b"a").hexdigest(), "b.md": "0" * 64}}
        with self.assertRaises(ProjectResourceConflict):
            self.app.import_resource_metadata("project://demo", resources=resources, source=wrong)
        self.assertEqual(self.app.read_resource_metadata("project://demo", ref="a.md")["revision"], 0)
        self.app.update_resource_metadata("project://demo", ref="a.md", expected_revision=0, tags=["local"])
        correct = {"ref": "space://export/fixture", "etags": {
            "a.md": hashlib.sha256(b"a").hexdigest(), "b.md": hashlib.sha256(b"b").hexdigest()}}
        with self.assertRaises(ProjectResourceConflict):
            self.app.import_resource_metadata("project://demo", resources=resources, source=correct)
        self.assertEqual(self.app.read_resource_metadata("project://demo", ref="a.md")["tags"], ["local"])
        self.assertEqual(self.app.read_resource_metadata("project://demo", ref="b.md")["revision"], 0)

    def test_peer_metadata_import_strictly_checks_approved_revisions_before_noop_or_changes(self) -> None:
        self.write("a.md", "a")
        self.write("b.md", "b")
        resources = self.app.export_resource_tree("project://demo")["resources"]
        self.app.update_resource_metadata("project://demo", ref="a.md", expected_revision=0, tags=["reviewed"])
        approved = {"a.md": 1, "b.md": 0}
        self.app.update_resource_metadata("project://demo", ref="a.md", expected_revision=1, tags=["concurrent"])
        source = {"ref": "space://export/approved", "etags": {
            "a.md": hashlib.sha256(b"a").hexdigest(), "b.md": hashlib.sha256(b"b").hexdigest()}}
        with self.assertRaises(ProjectResourceConflict) as conflict:
            self.app.import_resource_metadata(
                "project://demo", resources=resources, source=source, expected_revisions=approved)
        self.assertIsInstance(conflict.exception, RevisionConflict)
        self.assertEqual(conflict.exception.error_code, "revision_conflict")
        self.assertEqual(self.app.read_resource_metadata("project://demo", ref="a.md")["tags"], ["concurrent"])
        self.assertEqual(self.app.read_resource_metadata("project://demo", ref="b.md")["revision"], 0)
        current_approved = {"a.md": 2, "b.md": 0}
        imported = self.app.import_resource_metadata(
            "project://demo", resources=resources, source=source, expected_revisions=current_approved)
        self.assertEqual(imported["revisions"], {"a.md": 3, "b.md": 1})
        with self.assertRaises(ProjectResourceConflict):
            self.app.import_resource_metadata(
                "project://demo", resources=resources, source=source, expected_revisions=current_approved)
        replay = self.app.import_resource_metadata(
            "project://demo", resources=resources, source=source, expected_revisions=imported["revisions"])
        self.assertEqual(replay["imported"], 0)

    def test_resource_conflict_preserves_storage_and_runtime_compatibility_with_stable_business_code(self) -> None:
        conflict = ProjectResourceConflict("stale metadata revision")
        for expected in (RevisionConflict, CodedBusinessFailure, FileConflict, RuntimeError):
            with self.subTest(expected=expected.__name__):
                self.assertIsInstance(conflict, expected)
        self.assertEqual(conflict.error_code, "revision_conflict")
        self.write("a.md")
        self.app.update_resource_metadata("project://demo", ref="a.md", expected_revision=0, tags=["current"])
        with self.assertRaises(RevisionConflict) as stale:
            self.app.update_resource_metadata("project://demo", ref="a.md", expected_revision=0, tags=["stale"])
        self.assertIsInstance(stale.exception, ProjectResourceConflict)
        self.assertEqual(stale.exception.error_code, "revision_conflict")
        self.assertEqual(self.app.read_resource_metadata("project://demo", ref="a.md")["tags"], ["current"])

    def test_body_mutations_report_attributable_metadata_revisions_and_retained_tombstones(self) -> None:
        first = self.write("notes/a.md")
        self.assertEqual((first["metadata_before_revision"], first["metadata_revision"],
                          first["metadata_changed"]), (0, 0, False))
        self.app.update_resource_metadata("project://demo", ref=first["ref"], expected_revision=0, tags=["kept"])
        updated = self.app.write_resource(
            "project://demo", ref=first["ref"], body="second", expected_etag=first["etag"])
        self.assertEqual((updated["metadata_before_revision"], updated["metadata_revision"],
                          updated["metadata_changed"]), (1, 1, False))
        self.app.trash_resource("project://demo", path="notes/a.md", expected_etag=updated["etag"])
        retained = self.app.read_resource_metadata("project://demo", ref="notes/a.md")
        self.assertEqual(retained["revision"], 2)
        self.assertTrue(retained["deleted"])
        revived = self.app.upload_resource(
            "project://demo", ref="notes/a.md", content=base64.b64encode(b"revived").decode("ascii"))
        self.assertEqual((revived["metadata_before_revision"], revived["metadata_revision"],
                          revived["metadata_changed"]), (2, 3, True))
        self.app.update_resource_metadata(
            "project://demo", ref="notes/a.md", expected_revision=3, tags=["concurrent"])
        written = self.app.write_resource(
            "project://demo", ref="notes/a.md", body="changed", expected_etag=revived["etag"])
        self.assertEqual((written["metadata_before_revision"], written["metadata_revision"],
                          written["metadata_changed"]), (4, 4, False))
        directory = self.app.mkdir_resource("project://demo", path="empty")
        self.app.update_resource_metadata("project://demo", ref="empty", expected_revision=0, tags=["directory"])
        self.app.trash_resource("project://demo", path="empty", expected_etag=directory["etag"])
        restored = self.app.mkdir_resource("project://demo", path="empty")
        self.assertEqual((restored["metadata_before_revision"], restored["metadata_revision"],
                          restored["metadata_changed"]), (2, 3, True))

    def test_peer_ports_reauthorize_and_import_obeys_archive_and_type_gates(self) -> None:
        self.write("a.md")
        self.context._authorize = lambda slug, write: (_ for _ in ()).throw(PermissionError("revoked"))
        for call in (
            lambda: self.app.read_resource_bytes("project://demo", ref="a.md"),
            lambda: self.app.export_resource_tree("project://demo"),
            lambda: self.app.import_resource_metadata(
                "project://demo", resources={}, source={"ref": "space://export/x"}),
        ):
            with self.assertRaises(PermissionError):
                call()
        self.repository.rows["demo"] = self.repository.rows["demo"].model_copy(update={"status": "archived"})
        with self.assertRaises(PermissionError):
            self.app.import_resource_metadata(
                "project://demo", resources={}, source={"ref": "space://export/x"})
        self.repository.rows["demo"] = self.repository.rows["demo"].model_copy(
            update={"status": "active", "types": ["required"]})
        with self.assertRaises(RuntimeError):
            self.app.import_resource_metadata(
                "project://demo", resources={}, source={"ref": "space://export/x"})

    def test_type_role_impacts_are_revisioned_bounded_and_do_not_leak_hidden_projects(self) -> None:
        self.repository.rows["demo"] = self.repository.rows["demo"].model_copy(
            update={"types": ["goal", "reviewer"]})
        self.repository.put(Project(
            slug="hidden-secret", title="Hidden private title", types=["goal"],
            owner_ref="principal://founder", revision=7, created_at=NOW, updated_at=NOW),
            expected_revision=None)
        self.app.visible_projects = lambda: {"demo"}
        impacts = self.app.type_role_impacts(("goal",))
        self.assertEqual(impacts["project_types"], [{
            "ref": "project://demo", "role": "goal", "version": {"revision": 1}}])
        self.assertFalse(impacts["complete"])
        self.assertFalse(impacts["truncated"])
        self.assertEqual(impacts["omissions"], [{"owner": "project", "reason": "permission_limited"}])
        self.assertNotIn("hidden-secret", json.dumps(impacts))
        self.assertNotIn("Hidden private title", json.dumps(impacts))
        self.app.visible_projects = lambda: {"demo", "hidden-secret"}
        limited = self.app.type_role_impacts(("goal", "reviewer"), limit=1)
        self.assertTrue(limited["truncated"])
        self.assertFalse(limited["complete"])
        self.assertEqual(len(limited["project_types"]), 1)
        self.app.access_authorize = lambda slug, action: (
            (_ for _ in ()).throw(PermissionError("hidden-secret")) if slug == "hidden-secret" else None)
        denied = self.app.type_role_impacts(("goal",))
        self.assertFalse(denied["complete"])
        self.assertNotIn("hidden-secret", json.dumps(denied))

    def test_type_role_impacts_complete_without_content_or_space_history_access(self) -> None:
        self.repository.rows["demo"] = self.repository.rows["demo"].model_copy(update={"types": ["goal"]})
        self.context._authorize = lambda slug, write: (_ for _ in ()).throw(AssertionError("content read"))
        result = self.app.type_role_impacts(("goal",))
        self.assertTrue(result["complete"])
        self.assertEqual(result["project_types"][0]["version"], {"revision": 1})
        self.assertEqual(self.app.type_role_impacts(())["project_types"], [])

    def test_public_history_restore_recreates_directory_tree_binary_and_owned_metadata(self) -> None:
        body = self.app.upload_resource(
            "project://demo", ref="design/review/a.bin",
            content=base64.b64encode(b"\x00\xffsample").decode("ascii"))
        self.app.mkdir_resource("project://demo", path="design/review/empty")
        self.app.update_resource_metadata(
            "project://demo", ref="design/review", expected_revision=0, tags=["directory"])
        self.context.record_curation(
            "demo", "design/review/a.bin", receipt_ref="promotion://retained",
            etag=body["etag"], expected_revision=0, doc_type="artifact",
            provenance={"kind": "work_result", "source_refs": ["work://task/42"]})
        etag = self.app.list_resources("project://demo")["entries"][0]["etag"]
        receipt = self.app.trash_resource("project://demo", path="design", expected_etag=etag)
        self.assertEqual(len(receipt["directory_history"]), 1)
        entry_id = receipt["directory_history"][0]
        snapshot_etag = self.history.entry(entry_id)["before"]
        with self.assertRaises(ProjectResourceVersionUnavailable):
            self.app.read_resource_version(
                "project://demo", ref="design", expected_etag=snapshot_etag)
        result = self.app.restore_resource_history("project://demo", entry_id=entry_id)
        self.assertTrue(result["changed"])
        self.assertEqual(result["files"], 1)
        self.assertEqual(self.app.read_resource_bytes(
            "project://demo", ref="design/review/a.bin")["data"], b"\x00\xffsample")
        self.assertEqual(self.app.list_resources("project://demo", path="design/review/empty")["entries"], [])
        self.assertEqual(self.app.read_resource_metadata(
            "project://demo", ref="design/review")["tags"], ["directory"])
        self.assertEqual(self.app.read_resource_metadata(
            "project://demo", ref="design/review/a.bin")["curation_state"], "curated")
        before, _ = self.history.entries(prefix="projects/demo")
        replay = self.app.restore_resource_history("project://demo", entry_id=entry_id)
        after, _ = self.history.entries(prefix="projects/demo")
        self.assertFalse(replay["changed"])
        self.assertEqual(before, after)

    def test_public_history_restore_reads_current_canonical_target_after_physical_migration(self) -> None:
        self.raw.mkdir("documents/design")
        old = self.write("design/a.md", "old")
        entry_id = self.history.latest("projects/demo/documents/design/a.md")["id"]
        self.app.write_resource("project://demo", ref=old["ref"], body="new", expected_etag=old["etag"])
        self.app.apply_resource_layout_migration(
            "project://demo", plan=self.app.preview_resource_layout_migration("project://demo"))
        restored = self.app.restore_resource_history("project://demo", entry_id=entry_id)
        self.assertTrue(restored["changed"])
        self.assertEqual(restored["path"], "projects/demo/design/a.md")
        self.assertEqual(self.app.read_resource_bytes("project://demo", ref=old["ref"])["data"], b"old")

    def test_public_history_restore_rejects_foreign_or_metadata_entries_and_requires_live_access(self) -> None:
        self.write("a.md")
        entry_id = self.history.latest("projects/demo/a.md")["id"]
        self.app.upsert_project(slug="another", title="Another")
        with self.assertRaises(PermissionError):
            self.app.restore_resource_history("project://another", entry_id=entry_id)
        self.app.update_resource_metadata("project://demo", ref="a.md", expected_revision=0, tags=["kept"])
        metadata_entry = self.history.latest("projects/demo/a.md/project-resources.json")
        with self.assertRaises(UnsafePath):
            self.app.restore_resource_history("project://demo", entry_id=metadata_entry["id"])
        self.context._authorize = lambda slug, write: (
            "founder" if write else (_ for _ in ()).throw(PermissionError("read revoked")))
        with self.assertRaises(PermissionError):
            self.app.restore_resource_history("project://demo", entry_id=entry_id)
        self.repository.rows["demo"] = self.repository.rows["demo"].model_copy(update={"status": "archived"})
        with self.assertRaises(PermissionError):
            self.app.restore_resource_history("project://demo", entry_id=entry_id)

    def test_directory_move_history_restores_target_and_legacy_untyped_gaps_remain_explicit(self) -> None:
        self.app.mkdir_resource("project://demo", path="interviews/empty")
        etag = self.app.list_resources("project://demo")["entries"][0]["etag"]
        moved = self.app.move_resource(
            "project://demo", source="interviews", target="archive", expected_etag=etag)
        entry = self.history.latest("projects/demo/archive")
        self.assertEqual(entry["op"], "move-directory")
        self.app.trash_resource("project://demo", path="archive", expected_etag=moved["etag"])
        result = self.app.restore_resource_history("project://demo", entry_id=entry["id"])
        self.assertEqual(result["ref"], "project://demo/context/archive")
        self.assertEqual(self.app.list_resources("project://demo", path="archive/empty")["entries"], [])
        old = self.history.record(actor="founder", op="trash", path="projects/demo/legacy-empty")
        with self.assertRaises(ProjectResourceVersionUnavailable):
            self.app.restore_resource_history("project://demo", entry_id=old["id"])

    def test_partial_directory_restore_is_committed_and_retry_skips_completed_versions(self) -> None:
        ChangeOperations(
            history=self.history, tenant_id="test", authorize=lambda path, action: None,
            project_api=self.app, clock=lambda: NOW)
        self.write("folder/a.md", "a")
        self.write("folder/b.md", "b")
        etag = self.app.list_resources("project://demo")["entries"][0]["etag"]
        receipt = self.app.trash_resource("project://demo", path="folder", expected_etag=etag)
        original = ProjectFiles.write
        calls = 0

        def fail_second(files, path, data, **kwargs):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise OSError("second file unavailable")
            return original(files, path, data, **kwargs)

        with patch.object(ProjectFiles, "write", fail_second):
            with self.assertRaises(ProjectResourceAuditError) as error:
                self.app.restore_resource_history("project://demo", entry_id=receipt["directory_history"][0])
        self.assertTrue(error.exception.committed)
        self.assertIsNotNone(error.exception.operation_id)
        revision = self.app.read_resource_metadata("project://demo", ref="folder/a.md")["revision"]
        result = self.app.restore_resource_history("project://demo", entry_id=receipt["directory_history"][0])
        self.assertEqual(result["files"], 1)
        self.assertEqual(self.app.read_resource_metadata("project://demo", ref="folder/a.md")["revision"], revision)
        self.assertEqual(self.app.read_resource_bytes("project://demo", ref="folder/b.md")["data"], b"b")

    def test_public_directory_restore_uses_existing_operation_journal(self) -> None:
        operations = ChangeOperations(
            history=self.history, tenant_id="test", authorize=lambda path, action: None,
            project_api=self.app, clock=lambda: NOW)
        self.write("folder/a.md", "a")
        etag = self.app.list_resources("project://demo")["entries"][0]["etag"]
        receipt = self.app.trash_resource("project://demo", path="folder", expected_etag=etag)
        self.app.restore_resource_history("project://demo", entry_id=receipt["directory_history"][0])
        with bound(Principal(subject="founder", scopes=frozenset({"oc:founder"}))):
            rows = operations.operations("projects/demo")["operations"]
        restore = next(row for row in rows if "restore-history" in row["intent"])
        self.assertEqual(restore["status"], "completed")
        self.assertEqual(restore["scope"], ["projects/demo"])


if __name__ == "__main__":
    unittest.main()
