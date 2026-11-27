from __future__ import annotations

import io
import json
import unittest
import zipfile

from oc_app.platform.archive import write_archive
from oc_app.platform.resource_package import (
    MANIFEST_PATH, MAX_PACKAGE_BYTES, ResourcePackageError,
    build_resource_package, read_resource_package,
)
from oc_app.modules.space.application.archive import read_archive as read_space_archive


class ResourcePackageTests(unittest.TestCase):
    def package(self, **changes):
        arguments = {
            "kind": "project",
            "source": {"ref": "project://demo", "title": "Demo", "revision": "3"},
            "metadata": {"project": {"title": "Demo", "types": []}},
            "created_at": "2026-11-26T12:00:00Z",
            "files": {"resources/hello.md": b"hello\n"},
        }
        return build_resource_package(**{**arguments, **changes})

    def rewrite(self, package, transform):
        with zipfile.ZipFile(io.BytesIO(package.data)) as archive:
            files = {name: archive.read(name) for name in archive.namelist()}
        transform(files)
        with write_archive(sorted(files.items())) as handle:
            return handle.read()

    def test_round_trip_is_deterministic_and_has_reviewable_attachment(self):
        first = self.package()
        second = self.package()
        self.assertEqual(first.data, second.data)
        self.assertEqual(len(first.digest), 64)
        self.assertEqual(read_resource_package(first.data).files["resources/hello.md"], b"hello\n")
        self.assertEqual(first.attachment()["file_count"], 1)
        self.assertEqual(first.attachment()["files"][0]["size"], 6)

    def test_team_profile_and_dependencies_share_the_same_codec(self):
        package = self.package(
            kind="team", metadata={"profile": {"name": "reviewer"}},
            source={"ref": "team/reviewer", "title": "Reviewer", "revision": "sha256:123"},
            dependencies=[{"ref": "project/read-resource", "version": None, "required": True}],
        )
        self.assertEqual(package.manifest["kind"], "team")
        self.assertEqual(package.manifest["dependencies"][0]["ref"], "project/read-resource")

    def test_portable_paths_and_collisions_are_enforced(self):
        for path in ("../escape", "/absolute", "C:/secret", "a\\b", "a//b",
                     "resources/NUL.txt", "resources/file.", ".oc/other", ".OC/other",
                     "resources/e\u0301.txt", "a:b"):
            with self.subTest(path=path), self.assertRaises(ResourcePackageError):
                self.package(files={path: b"x"})
        with self.assertRaisesRegex(ResourcePackageError, "collision"):
            self.package(files={"a.txt": b"a", "A.txt": b"b"})

    def test_digest_tampering_is_refused(self):
        package = self.package()
        raw = self.rewrite(package, lambda files: files.update({"resources/hello.md": b"other\n"}))
        with self.assertRaisesRegex(ResourcePackageError, "integrity"):
            read_resource_package(raw)

    def test_unmanifested_files_and_duplicate_json_keys_are_refused(self):
        package = self.package()
        raw = self.rewrite(package, lambda files: files.update({"resources/unlisted.md": b"secret"}))
        with self.assertRaises(ResourcePackageError):
            read_resource_package(raw)
        raw = self.rewrite(package, lambda files: files.update({
            MANIFEST_PATH: b'{"schema":"oc.resource-package/1","schema":"other"}',
        }))
        with self.assertRaisesRegex(ResourcePackageError, "duplicate_json"):
            read_resource_package(raw)

    def test_manifest_length_digest_and_types_are_validated(self):
        for field, value in (("size", True), ("size", -1), ("sha256", "bad"), ("media_type", None)):
            def change(files):
                manifest = json.loads(files[MANIFEST_PATH])
                manifest["files"][0][field] = value
                files[MANIFEST_PATH] = json.dumps(manifest).encode()
            with self.subTest(field=field, value=value), self.assertRaises(ResourcePackageError):
                read_resource_package(self.rewrite(self.package(), change))

    def test_compressed_budget_is_measured_before_parsing(self):
        with self.assertRaisesRegex(ResourcePackageError, "too_large"):
            read_resource_package(b"x" * (MAX_PACKAGE_BYTES + 1))

    def test_untrusted_manifest_nonfinite_numbers_have_named_errors(self):
        for value in (b"NaN", b"Infinity", b"-Infinity", b"1e309"):
            def change(files):
                manifest = json.loads(files[MANIFEST_PATH])
                manifest["metadata"] = {"number": "__NUMBER__"}
                files[MANIFEST_PATH] = json.dumps(manifest).encode().replace(b'"__NUMBER__"', value)
            with self.subTest(value=value), self.assertRaisesRegex(ResourcePackageError, "json_number_invalid"):
                read_resource_package(self.rewrite(self.package(), change))

    def test_deep_or_non_json_metadata_is_rejected_without_raw_parser_errors(self):
        def change(files):
            manifest = json.loads(files[MANIFEST_PATH])
            manifest["metadata"] = "__DEPTH__"
            files[MANIFEST_PATH] = json.dumps(manifest).encode().replace(
                b'"__DEPTH__"', b'{"a":' * 2000 + b"null" + b"}" * 2000,
            )
        with self.assertRaisesRegex(ResourcePackageError, "structure_too_deep"):
            read_resource_package(self.rewrite(self.package(), change))
        for metadata in ({"value": b"not-json"}, {"value": float("nan")}):
            with self.subTest(metadata=metadata), self.assertRaisesRegex(ResourcePackageError, "metadata_not_json"):
                self.package(metadata=metadata)

    def test_manifest_strings_must_be_valid_utf8_including_escaped_object_keys(self):
        for metadata in ({"value": "\ud800"}, {"\udfff": "value"}):
            def change(files):
                manifest = json.loads(files[MANIFEST_PATH])
                manifest["metadata"] = metadata
                files[MANIFEST_PATH] = json.dumps(manifest, ensure_ascii=True).encode("ascii")
            with self.subTest(metadata=repr(metadata)), self.assertRaisesRegex(ResourcePackageError, "text_invalid"):
                read_resource_package(self.rewrite(self.package(), change))
        package = self.package(metadata={"value": "\U0001f600"})
        self.assertEqual(read_resource_package(package.data).manifest["metadata"]["value"], "\U0001f600")

    def test_empty_project_is_a_valid_snapshot(self):
        package = self.package(files={})
        self.assertEqual(package.attachment()["files"], [])

    def test_manifested_files_are_not_silently_removed_by_a_space_import_policy(self):
        package = self.package(files={"resources/Thumbs.db": b"explicit manifested bytes"})
        self.assertIn("resources/Thumbs.db", read_resource_package(package.data).files)

    def test_malformed_kind_has_a_named_package_error(self):
        def change(files):
            manifest = json.loads(files[MANIFEST_PATH])
            manifest["kind"] = []
            files[MANIFEST_PATH] = json.dumps(manifest).encode()
        with self.assertRaises(ResourcePackageError):
            read_resource_package(self.rewrite(self.package(), change))

    def test_space_wrapper_compatibility_is_preserved(self):
        with write_archive([("my-backup/projects/demo/notes/a.md", b"a")]) as handle:
            raw = handle.read()
        self.assertEqual(read_space_archive(raw), {"projects/demo/notes/a.md": b"a"})
        with write_archive([("projects/demo/notes/a.md", b"a")]) as handle:
            raw = handle.read()
        self.assertEqual(read_space_archive(raw), {"projects/demo/notes/a.md": b"a"})


if __name__ == "__main__":
    unittest.main()
