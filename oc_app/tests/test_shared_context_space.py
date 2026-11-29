"""Canonical owner projection and non-authoritative Space portability."""

from __future__ import annotations

import base64
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from oc_app.modules.space.application.archive import (
    ArchiveLimits, SPACE_FORMAT, read_space_archive, write_archive, write_space_archive,
)
from oc_app.tests.check_space import FakeTeam, Space


def manifest(**changes) -> bytes:
    return json.dumps({
        "format": SPACE_FORMAT, "layout": "oc.project-layout/2",
        "resources": {}, "directories": {}, **changes,
    }).encode()


def encoded(files: dict[str, bytes], *, legacy: bool = False) -> str:
    writer = write_archive if legacy else write_space_archive
    with writer(files.items()) as handle:
        return base64.b64encode(handle.read()).decode("ascii")


class SpaceArchiveTests(unittest.TestCase):
    def test_roundtrip_and_single_external_wrapper(self):
        files = {".oc/manifest.json": manifest(), "projects/demo/interviews/one.md": b"Evidence."}
        with write_space_archive(files.items()) as handle:
            data = handle.read()
        self.assertEqual(read_space_archive(data), files)
        import io
        import zipfile
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            wrapped = {f"ordinary-folder/{name}": archive.read(name) for name in archive.namelist()}
        with write_archive(wrapped.items()) as handle:
            self.assertEqual(read_space_archive(handle.read()), files)

    def test_exact_output_limits_include_marker_and_manifest(self):
        files = {".oc/manifest.json": manifest(), "projects/demo/a.bin": b"x" * 256}
        size = len(b"oc.space/v2\n") + sum(map(len, files.values()))
        limits = ArchiveLimits(max_files=3, max_file_bytes=256, max_total_bytes=size)
        with write_space_archive(files.items(), limits) as handle:
            self.assertEqual(read_space_archive(handle.read(), limits), files)
        for refused in (
            ArchiveLimits(max_files=2, max_file_bytes=256, max_total_bytes=size),
            ArchiveLimits(max_files=3, max_file_bytes=255, max_total_bytes=size),
            ArchiveLimits(max_files=3, max_file_bytes=256, max_total_bytes=size - 1),
        ):
            with self.subTest(limits=refused), self.assertRaises(ValueError):
                write_space_archive(files.items(), refused)

    def test_duplicate_and_unsafe_output_paths_are_not_exported(self):
        for files in (
            [("a", b"1"), ("a", b"2")],
            [("../outside", b"1")], [("a\\b", b"1")],
        ):
            with self.subTest(files=files), self.assertRaises(ValueError):
                write_space_archive(files)

    def test_marker_namespace_and_manifest_must_agree(self):
        invalid = (
            {"space-v2/.oc/manifest.json": manifest()},
            {"SPACE-FORMAT": b"oc.space/v3\n", "space-v2/.oc/manifest.json": manifest()},
            {"SPACE-FORMAT": b"oc.space/v2\n", "projects/demo/a.md": b"x"},
            {"SPACE-FORMAT": b"oc.space/v2\n", "space-v2/.oc/manifest.json": b'{"format":"oc.space/v1"}'},
            {"SPACE-FORMAT": b"oc.space/v2\n",
             "space-v2/.oc/manifest.json": b'{"format":"oc.space/v2","format":"oc.space/v1"}'},
        )
        for files in invalid:
            with self.subTest(files=files), write_archive(files.items()) as handle, self.assertRaises(ValueError):
                read_space_archive(handle.read())

    def test_real_baseline_receiver_performs_zero_business_writes(self):
        root = Path(__file__).resolve().parents[2]
        source = subprocess.run(
            ["git", "--no-pager", "show",
             "ef4ab80c858201f0f814ce6586aa14e48981d377:oc_app/modules/space/application/service.py"],
            cwd=root, check=True, capture_output=True,
        ).stdout.decode("utf-8")
        namespace = {"__name__": "_baseline_space_receiver",
                     "__package__": "oc_app.modules.space.application"}
        exec(compile(source, "<reviewed-baseline-Space>", "exec"), namespace)

        class NoWrites:
            def visible(self):
                return []

            def create(self, *args, **kwargs):
                raise AssertionError("an old receiver must not create a Project from v2")

            def write(self, *args, **kwargs):
                raise AssertionError("an old receiver must not write v2 bytes")

        team = FakeTeam()
        receiver = namespace["SpaceApplication"](
            folder=NoWrites(), projects=NoWrites(), history=None,
            team=team, authorize_admin=lambda: None, actor=lambda: "founder", clock=lambda: "now",
        )
        preview = receiver.import_preview(encoded({
            ".oc/manifest.json": manifest(),
            "projects/demo/project.md": b"---\ntitle: Demo\n---\nA topic.\n",
            "projects/demo/interviews/a.md": b"Not legacy data.",
            "team/new-role/SKILL.md": b"Not a legacy Team import.",
        }))
        self.assertEqual(preview["projects"]["create"], [])
        self.assertEqual(preview["projects"]["update"], 0)
        self.assertEqual(preview["team"]["changes"], 0)
        result = receiver.import_commit(preview["import_id"])
        self.assertEqual(result["projects"], {"created": 0, "files_written": 0})
        self.assertEqual(team.committed, [])


class SpaceOwnerIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="oc-shared-space-")))

    def space(self, name: str) -> Space:
        result = Space(self.root / name)
        self.addCleanup(result.close)
        return result

    def transfer(self, source: Space, target: Space) -> dict:
        with source.space.export() as archive:
            preview = target.space.import_preview(base64.b64encode(archive.read()).decode())
        return target.space.import_commit(preview["import_id"])

    def test_generic_material_binary_and_empty_directory_roundtrip(self):
        source, target = self.space("source"), self.space("target")
        source.project("demo")
        written = source.projects.write_resource("project://demo", ref="interviews/访谈.md", body="Observed.")
        source.projects.update_resource_metadata(
            "project://demo", ref="interviews/访谈.md", expected_revision=0,
            doc_type="interview", tags=["客户"],
        )
        source.projects.context_storage.record_curation(
            "demo", "interviews/访谈.md", receipt_ref="project-knowledge://reviewed",
            etag=written["etag"], expected_revision=1,
        )
        source.projects.upload_resource(
            "project://demo", ref="evidence.bin",
            content=base64.b64encode(b"\x00\x01").decode(), encoding="base64",
        )
        source.projects.mkdir_resource("project://demo", path="empty")
        source.projects.write_resource("project://demo", ref="work/material.md", body="An ordinary material folder.")
        self.assertEqual(source.space.file("projects/demo/interviews/访谈.md")["text"], "Observed.")
        self.assertIn("content_base64", source.space.file("projects/demo/evidence.bin"))
        result = self.transfer(source, target)
        self.assertTrue(result["complete"], result)
        self.assertEqual(target.space.tree("projects/demo/empty")["entries"], [])
        self.assertEqual(target.space.file("projects/demo/work/material.md")["text"], "An ordinary material folder.")
        self.assertEqual(target.space.file("projects/demo/interviews/访谈.md")["text"], "Observed.")
        metadata = target.projects.read_resource_metadata("project://demo", ref="interviews/访谈.md")
        self.assertEqual(metadata["doc_type"], "interview")
        self.assertEqual(metadata["tags"], ["客户"])
        self.assertIsNone(metadata["curation"])
        self.assertEqual(metadata["curation_state"], "not_curated")
        self.assertTrue(any(
            (origin.get("source_curation") or {}).get("receipt_ref") == "project-knowledge://reviewed"
            for origin in metadata["provenance"]["lineage"]
        ), metadata["provenance"])
        self.assertNotIn("documents", {row["name"] for row in target.space.tree("projects/demo")["entries"]})

    def test_file_changed_after_preview_is_not_overwritten_or_reclassified(self):
        source, target = self.space("source"), self.space("target")
        for space, body in ((source, "Imported"), (target, "Original")):
            space.project("demo")
            space.projects.write_resource("project://demo", ref="draft.md", body=body)
        source.projects.update_resource_metadata(
            "project://demo", ref="draft.md", expected_revision=0, doc_type="source-type",
        )
        with source.space.export() as archive:
            preview = target.space.import_preview(base64.b64encode(archive.read()).decode())
        etag = target.space.file("projects/demo/draft.md")["etag"]
        target.projects.write_resource("project://demo", ref="draft.md", body="Later local edit", expected_etag=etag)
        result = target.space.import_commit(preview["import_id"])
        self.assertFalse(result["complete"])
        self.assertTrue(any("revision" in row.get("code", "") for row in result["failed"]), result)
        self.assertEqual(target.space.file("projects/demo/draft.md")["text"], "Later local edit")
        self.assertIsNone(target.projects.read_resource_metadata("project://demo", ref="draft.md")["doc_type"])

    def test_metadata_changed_after_preview_is_not_overwritten(self):
        source, target = self.space("source"), self.space("target")
        for space in (source, target):
            space.project("demo")
            space.projects.write_resource("project://demo", ref="draft.md", body="Same bytes.")
        with source.space.export() as archive:
            preview = target.space.import_preview(base64.b64encode(archive.read()).decode())
        target.projects.update_resource_metadata(
            "project://demo", ref="draft.md", expected_revision=0, tags=["local-decision"],
        )
        result = target.space.import_commit(preview["import_id"])
        self.assertFalse(result["complete"])
        self.assertEqual(target.projects.read_resource_metadata(
            "project://demo", ref="draft.md",
        )["tags"], ["local-decision"])
        self.assertTrue(any("revision" in row.get("code", "") for row in result["failed"]), result)

    def test_legacy_document_paths_are_translated_once_and_remain_editable(self):
        target = self.space("target")
        preview = target.space.import_preview(encoded({
            "projects/demo/project.md": b"---\ntitle: Demo\nexposure: public\n---\nA topic.\n",
            "projects/demo/documents/design/old.md": b"Legacy body.",
        }, legacy=True))
        result = target.space.import_commit(preview["import_id"])
        self.assertTrue(result["complete"], result)
        self.assertEqual(target.space.file("projects/demo/design/old.md")["text"], "Legacy body.")
        self.assertEqual(target.space.file("projects/demo/documents/design/old.md")["text"], "Legacy body.")
        self.assertTrue(target.space.file("projects/demo/design/old.md")["editable"])
        self.assertEqual(target.repository.project("demo").exposure, "private")
        self.assertEqual(target.space.history_entries("projects/demo/design/old.md")["entries"][0]["op"], "write")

    def test_preview_cannot_be_consumed_by_another_actor(self):
        target = self.space("target")
        actor = ["person-one"]
        target.space.actor = lambda: actor[0]
        preview = target.space.import_preview(encoded({
            "projects/demo/project.md": b"---\ntitle: Demo\n---\nA topic.\n",
        }, legacy=True))
        actor[0] = "person-two"
        with self.assertRaises(PermissionError):
            target.space.import_commit(preview["import_id"])
        actor[0] = "person-one"
        self.assertTrue(target.space.import_commit(preview["import_id"])["complete"])

    def test_import_revives_tombstone_using_only_its_own_locked_revision_receipts(self):
        source, target = self.space("source"), self.space("target")
        for space, body in ((source, "Imported"), (target, "Original")):
            space.project("demo")
            space.projects.write_resource("project://demo", ref="bundle/draft.md", body=body)
        target.projects.update_resource_metadata(
            "project://demo", ref="bundle/draft.md", expected_revision=0, tags=["old"],
        )
        etag = next(row["etag"] for row in target.projects.list_resources(
            "project://demo",
        )["entries"] if row["name"] == "bundle")
        target.projects.trash_resource("project://demo", path="bundle", expected_etag=etag)
        tombstone = target.projects.read_resource_metadata("project://demo", ref="bundle/draft.md")
        self.assertTrue(tombstone["deleted"])
        result = self.transfer(source, target)
        self.assertTrue(result["complete"], result)
        self.assertEqual(target.space.file("projects/demo/bundle/draft.md")["text"], "Imported")
        revived = target.projects.read_resource_metadata("project://demo", ref="bundle/draft.md")
        self.assertFalse(revived["deleted"])
        self.assertGreater(revived["revision"], tombstone["revision"])

    def test_directory_history_restores_empty_folder_and_tombstone_metadata(self):
        target = self.space("target")
        target.project("demo")
        target.projects.mkdir_resource("project://demo", path="bundle/empty")
        target.projects.write_resource("project://demo", ref="bundle/note.md", body="Retained.")
        target.projects.update_resource_metadata(
            "project://demo", ref="bundle/empty", expected_revision=0, tags=["useful"],
        )
        etag = next(row["etag"] for row in target.projects.list_resources(
            "project://demo",
        )["entries"] if row["name"] == "bundle")
        receipt = target.projects.trash_resource("project://demo", path="bundle", expected_etag=etag)
        self.assertEqual(len(receipt["directory_history"]), 1)
        history_id = receipt["directory_history"][0]
        restored = target.space.restore(history_id)
        self.assertTrue(restored["changed"])
        self.assertEqual(target.space.tree("projects/demo/bundle/empty")["entries"], [])
        self.assertEqual(target.space.file("projects/demo/bundle/note.md")["text"], "Retained.")
        self.assertEqual(target.projects.read_resource_metadata(
            "project://demo", ref="bundle/empty",
        )["tags"], ["useful"])
        self.assertFalse(target.space.restore(history_id)["changed"])


if __name__ == "__main__":
    unittest.main()
