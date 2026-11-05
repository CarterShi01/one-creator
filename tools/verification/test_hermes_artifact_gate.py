"""Synthetic boundary fixtures only: never use provider homes or real data."""
from __future__ import annotations

import io
import json
from pathlib import Path
import sys
import tarfile
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).parent))
from deployment.product_sources import MANIFEST, ProductBoundaryError, digest, policy, select, stage, violations
from hermes_artifact_gate import check_contract, exported_image, inspect_files


class ProductBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "source"
        self.root.mkdir()

    def write(self, name, data):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def clean(self):
        self.write("oc_app/__init__.py", b'"""History mentions Hermes; not an adapter."""\n')
        self.write("oc_app/ports.py", b'class AgentPort: pass\n')

    def inventory(self, files):
        receipt = {"schema": policy()["schema"], "payload": "oc-app",
                   "manifest_sha256": digest(MANIFEST.read_bytes()),
                   "files": {n: digest(d) for n, d in files.items()}}
        return {**files, "product-files-oc-app.json": json.dumps(receipt).encode()}

    def test_staging_and_exact_inventory(self):
        self.clean()
        destination = self.root.parent / "product"
        stage(self.root, "oc-app", destination)
        files = {p.relative_to(destination).as_posix(): p.read_bytes()
                 for p in destination.rglob("*") if p.is_file()}
        self.assertEqual(inspect_files(files)["file_count"], 3)

    def test_source_adapter_excluded_without_deleting_it(self):
        self.clean()
        self.write("oc_app/modules/assistant/adapters/hermes.py", b'from hermes.api import client\n')
        _, files = select(self.root, "oc-app")
        self.assertNotIn("oc_app/modules/assistant/adapters/hermes.py", files)
        self.assertTrue((self.root / "oc_app/modules/assistant/adapters/hermes.py").exists())

    def test_mixed_import_rejected_before_destination_exists(self):
        self.clean()
        self.write("oc_app/bootstrap.py", b'from hermes.instances.team.client import TeamHermesClient\n')
        destination = self.root.parent / "product"
        with self.assertRaises(ProductBoundaryError):
            stage(self.root, "oc-app", destination)
        self.assertFalse(destination.exists())

    def test_relative_import_to_excluded_adapter(self):
        errors = violations("oc_app/modules/assistant/adapters/__init__.py",
                            b'from .hermes import HermesResidentAssistantProvider\n', policy())
        self.assertTrue(errors)

    def test_dynamic_imports_not_hidden(self):
        for source in [b'__import__("hermes.api")', b'importlib.import_module("hermes.api")',
                       b'importlib.import_module(variable)']:
            self.assertTrue(violations("oc_app/entry.py", source, policy()))

    def test_dedicated_constructor(self):
        self.assertTrue(violations("oc_app/entry.py", b'provider = HermesResidentProvider()\n', policy()))

    def test_default_registry_not_generic_history(self):
        self.assertTrue(violations("distribution/bundle/service.py", b'TARGETS: dict = {"hermes": ("hermes", "distribution")}\n', policy()))
        self.assertFalse(violations("oc_app/ports.py", b'ENGINES = {"hermes", "mcp"}\n', policy()))

    def test_excluded_adapter_cannot_be_relisted(self):
        with self.assertRaises(ProductBoundaryError):
            inspect_files(self.inventory({"oc_app/modules/assistant/adapters/hermes.py": b'pass\n'}))

    def test_reviewed_generic_authentication_plugin(self):
        self.assertFalse(violations("oc_app/bootstrap/authentication.py",
                                   b'importlib.import_module(module_name)\n', policy()))
        self.assertTrue(violations("oc_app/elsewhere.py",
                                  b'importlib.import_module(module_name)\n', policy()))

    def test_data_declarations(self):
        self.assertTrue(violations("storage/core/layout.yaml", b'id: provider.hermes.home\n', policy()))
        self.assertFalse(violations("oc_app/history.py", b'"""Former resident-hermes architecture."""\n', policy()))

    def test_unlisted_file(self):
        files = self.inventory({"oc_app/ports.py": b'pass\n'})
        files["oc_app/extra.py"] = b'pass\n'
        with self.assertRaises(ProductBoundaryError): inspect_files(files)

    def test_tampered_inventory(self):
        files = self.inventory({"oc_app/ports.py": b'pass\n'})
        files["oc_app/ports.py"] = b'changed = True\n'
        with self.assertRaises(ProductBoundaryError): inspect_files(files)

    def test_artifact_cannot_rewrite_its_own_receipt(self):
        original = self.inventory({"oc_app/ports.py": b'pass\n'})
        expected = {"product-files-oc-app.json": json.loads(original["product-files-oc-app.json"])}
        replaced = self.inventory({"oc_app/ports.py": b'changed = True\n'})
        with self.assertRaisesRegex(ProductBoundaryError, "trusted source receipt"):
            inspect_files(replaced, expected_receipts=expected)
        with self.assertRaises(ProductBoundaryError):
            inspect_files(original, expected_receipts={})

    def test_unknown_javascript_and_generic_history_are_not_providers(self):
        inspect_files({"assets/unknown.js": b'const history = "Hermes was external";'}, payload=False)
        self.assertFalse(violations("oc_app/optional.py", b'try:\n import optional_provider\nexcept ImportError:\n pass\n', policy()))
        inspect_files({"dependency/lazy.py": b'importlib.import_module(module)\n'}, payload=False)

    def test_final_image_filesystem_requires_external_receipt(self):
        files = self.inventory({"oc_app/ports.py": b'pass\n'})
        expected = {"product-files-oc-app.json": json.loads(files["product-files-oc-app.json"])}
        archive = self.root.parent / "image.tar"
        def image(values):
            with tarfile.open(archive, "w") as stream:
                for name, data in values.items():
                    item = tarfile.TarInfo("opt/contextoctopus/" + name)
                    item.size = len(data)
                    stream.addfile(item, io.BytesIO(data))
        image(files)
        exported_image(archive, "oc-app", expected)
        with self.assertRaises(ProductBoundaryError):
            exported_image(archive, "oc-app")
        for values in [self.inventory({"oc_app/ports.py": b'replaced=True\n'}),
                       {**files, "oc_app/extra.py": b'pass\n'},
                       {"product-files-oc-app.json": files["product-files-oc-app.json"]}]:
            image(values)
            with self.assertRaises(ProductBoundaryError):
                exported_image(archive, "oc-app", expected)

    def test_no_artifact_and_compose_mismatch(self):
        archive = self.root.parent / "empty.tar"
        with tarfile.open(archive, "w"):
            pass
        with self.assertRaises(ProductBoundaryError):
            exported_image(archive, "panel")
        from unittest.mock import patch
        with patch("yaml.safe_load", return_value={"services": {"hermes": {}}}):
            with self.assertRaises(ProductBoundaryError):
                check_contract(ROOT)

    def test_contexture_cache_and_type_markers(self):
        self.clean()
        source = self.root.parent / "contexture"
        (source / "__pycache__").mkdir(parents=True)
        (source / "__init__.py").write_bytes(b'pass\n')
        (source / "py.typed").write_bytes(b'')
        (source / "__init__.pyi").write_bytes(b'')
        (source / "__pycache__/cached.pyc").write_bytes(b'cache')
        result = stage(self.root, "oc-app", self.root.parent / "product", source)
        self.assertIn("contexture/py.typed", result["files"])
        self.assertNotIn("contexture/__pycache__/cached.pyc", result["files"])

    def test_compiled_files_never_exempt_even_if_listed(self):
        for name in ["oc_app/provider.so", "oc_app/provider.cpython-312.so", "oc_app/provider.pyd",
                     "oc_app/provider.pyc", "oc_app/provider.so.1", "oc_app/provider.zip"]:
            with self.subTest(name=name), self.assertRaises(ProductBoundaryError):
                inspect_files(self.inventory({name: b'opaque\x00artifact'}))

    def test_compiled_dependency_checked(self):
        with self.assertRaises(ProductBoundaryError):
            inspect_files({"site-packages/provider.so": b'\x00HermesResidentProvider\x00'}, payload=False)

    def test_dependency_registry_and_requires_dist(self):
        for data in [b'Name: hermes-agent\nVersion: 1\n', b'Name: innocent\nRequires-Dist: hermes-agent>=1\n']:
            with self.assertRaises(ProductBoundaryError):
                inspect_files({"site-packages/innocent.dist-info/METADATA": data}, payload=False)

    def test_javascript_dependency_registry(self):
        with self.assertRaises(ProductBoundaryError):
            inspect_files({"package-lock.json": b'{"packages":{"node_modules/@hermes/client":{}}}'}, payload=False)

    def test_cockpit_compiled_bundle(self):
        with self.assertRaises(ProductBoundaryError):
            inspect_files({"assets/app.js": b'fetch("/api/assistant/turns")'}, payload=False)

    def test_launcher_default(self):
        self.assertTrue(violations("distribution/cli/oc", b'OC_DEFAULT_AGENT=hermes\n', policy()))

    def test_source_file_and_parent_symlinks(self):
        self.clean()
        target = self.write("outside.py", b'pass\n')
        for name in ["oc_app/link.py", "oc_app/sub"]:
            path = self.root / name
            path.symlink_to(target if name.endswith(".py") else self.root.parent, target_is_directory=not name.endswith(".py"))
            with self.assertRaises(ProductBoundaryError): select(self.root, "oc-app")
            path.unlink()

    def test_destination_parent_link(self):
        self.clean()
        link = self.root.parent / "linked"
        link.symlink_to(self.root, target_is_directory=True)
        with self.assertRaises(ProductBoundaryError): stage(self.root, "oc-app", link / "product")

    def test_hardlink_rejected(self):
        self.clean()
        import os
        os.link(self.root / "oc_app/ports.py", self.root / "oc_app/copy.py")
        with self.assertRaises(ProductBoundaryError): select(self.root, "oc-app")

    def test_contexture_is_inventory_bound(self):
        self.clean()
        contexture = self.root.parent / "contexture"
        contexture.mkdir()
        (contexture / "__init__.py").write_bytes(b'pass\n')
        result = stage(self.root, "oc-app", self.root.parent / "product", contexture)
        self.assertIn("contexture/__init__.py", result["files"])

    def test_marketplace_manifest_and_payload_negative(self):
        from deployment.marketplace.digitalocean.host_bundle import HOST_FILES, HostBundleError, _check_product_host
        self.assertEqual(tuple(policy()["marketplace_host_files"]), HOST_FILES)
        _check_product_host({"deployment/host.py": b'pass\n'})
        with self.assertRaises(HostBundleError):
            _check_product_host({"deployment/host.py": b'from hermes.api import client\n'})

    def test_source_native_artifact_negative(self):
        self.clean()
        self.write("oc_app/provider.so", b'opaque\x00')
        with self.assertRaises(ProductBoundaryError): select(self.root, "oc-app")

    def test_real_docker_contract_not_full_source_pass(self):
        self.assertEqual(len(check_contract(ROOT)["services"]), 5)

    def test_export_tar_link_rejected_without_extract(self):
        archive = self.root.parent / "image.tar"
        with tarfile.open(archive, "w") as stream:
            item = tarfile.TarInfo("opt/contextoctopus/oc_app/provider.py")
            item.type = tarfile.SYMTYPE
            item.linkname = "/outside"
            stream.addfile(item)
        with self.assertRaises(ProductBoundaryError): exported_image(archive, "oc-app")


if __name__ == "__main__":
    unittest.main()