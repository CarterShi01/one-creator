"""Synthetic boundary fixtures only: never use provider homes or real data."""
from __future__ import annotations

import json
import hashlib
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).parent))
from deployment.product_sources import MANIFEST, ProductBoundaryError, digest, policy, select, stage, violations
from deployment.native.build_bundle import make_runtime_readable, remove_source_maps
from product_artifact_gate import check_contract, inspect_distributable, inspect_files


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
        for folder in policy()["required_roots"]["oc-app"]:
            (self.root / folder).mkdir(parents=True, exist_ok=True)
        for name in policy()["required_files"]["oc-app"]:
            self.write(name, b'pass\n' if name.endswith('.py') else b'{}\n')
        self.write("oc_app/__init__.py", b'"""Product package fixture."""\n')
        self.write("oc_app/ports.py", b'class AgentPort: pass\n')

    def inventory(self, files):
        receipt = {"schema": policy()["schema"], "payload": "oc-app",
                   "manifest_sha256": digest(MANIFEST.read_bytes()),
                   "files": {n: digest(d) for n, d in files.items()}}
        return {**files, "product-files-oc-app.json": json.dumps(receipt).encode()}

    def protected(self, sources, *, interpreted=()):
        """The shipped form of reviewed sources: one library, a receipt, no Python source."""
        library = b"native product library"
        modules = {name: {"sha256": digest(data), "tier": "interpreted" if name in interpreted else "native"}
                   for name, data in sources.items() if name.endswith(".py")}
        files = {name: data for name, data in self.inventory(sources).items() if not name.endswith(".py")}
        files["_oc_native.so"] = library
        files["product-protection.json"] = json.dumps({
            "schema": "contextoctopus.product-protection/1", "modules": modules,
            "library": {"file": "_oc_native.so", "sha256": digest(library)}}).encode()
        for name in [*interpreted, "oc_app/__init__.py"]:
            files[name[:-3] + ".pyc"] = b"bytecode"
        return files

    def test_protected_product_is_exactly_its_receipt(self):
        sources = {"oc_app/__init__.py": b"", "oc_app/ports.py": b"class AgentPort: pass\n",
                   "oc_app/modules/project/domain/entities.py": b"import pydantic\n",
                   "oc_app/capabilities/work/domain.yaml": b"name: work\n"}
        interpreted = ("oc_app/modules/project/domain/entities.py",)
        files = self.protected(sources, interpreted=interpreted)
        self.assertEqual(inspect_files(files)["file_count"], len(files))

        def refused(change, message):
            changed = dict(files)
            change(changed)
            with self.assertRaisesRegex(ProductBoundaryError, message):
                inspect_files(changed)

        refused(lambda f: f.update({"oc_app/ports.py": sources["oc_app/ports.py"]}),
                "Python source in a protected product")
        refused(lambda f: f.update({"oc_app/extra.pyc": b"bytecode"}), "unlisted product file")
        refused(lambda f: f.update({"oc_app/helper.so": b"elf"}), "unlisted product file")
        refused(lambda f: f.update({"_oc_native.so": b"patched"}), "native library does not match")
        refused(lambda f: f.pop("oc_app/modules/project/domain/entities.pyc"), "has no bytecode")
        refused(lambda f: f.pop("oc_app/__init__.pyc"), "has no bytecode")

        def receipt(change):
            def apply(changed):
                document = json.loads(changed["product-protection.json"])
                change(document)
                changed["product-protection.json"] = json.dumps(document).encode()
            return apply

        refused(receipt(lambda d: d["modules"].pop("oc_app/ports.py")), "module sets differ")
        refused(receipt(lambda d: d["modules"].update({"oc_app/unreviewed.py": {"sha256": "0" * 64, "tier": "native"}})),
                "module sets differ")
        refused(receipt(lambda d: d["modules"]["oc_app/ports.py"].update(sha256="0" * 64)),
                "not built from the reviewed source")
        refused(receipt(lambda d: d["modules"].update({"facade/other.py": {"sha256": "0" * 64, "tier": "native"}})),
                "unknown facade module")
        refused(receipt(lambda d: d.update(schema="other")), "protection receipt is invalid")

    def test_staging_and_exact_inventory(self):
        self.clean()
        destination = self.root.parent / "product"
        stage(self.root, "oc-app", destination)
        files = {p.relative_to(destination).as_posix(): p.read_bytes()
                 for p in destination.rglob("*") if p.is_file()}
        self.assertEqual(inspect_files(files)["file_count"], len(select(self.root, "oc-app")[1]) + 1)

    def test_source_adapter_rejected_without_deleting_it(self):
        self.clean()
        self.write("oc_app/modules/assistant/adapters/hermes.py", b'from hermes.api import client\n')
        with self.assertRaises(ProductBoundaryError):
            select(self.root, "oc-app")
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

    def test_contexture_cache_and_type_declarations_are_excluded(self):
        self.clean()
        source = self.root.parent / "contexture"
        (source / "__pycache__").mkdir(parents=True)
        (source / "__init__.py").write_bytes(b'pass\n')
        (source / "py.typed").write_bytes(b'')
        (source / "__init__.pyi").write_bytes(b'')
        (source / "__pycache__/cached.pyc").write_bytes(b'cache')
        result = stage(self.root, "oc-app", self.root.parent / "product", source)
        self.assertNotIn("contexture/py.typed", result["files"])
        self.assertNotIn("contexture/__init__.pyi", result["files"])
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

    def test_distributable_rejects_external_and_inline_source_maps(self):
        clean = self.root / "clean-bundle"
        clean.mkdir()
        self.write("clean-bundle/assets/app.js", b"console.log('product')\n")
        self.assertEqual(inspect_distributable(clean)["source_maps"], 0)

        self.write("clean-bundle/assets/app.js.map", b'{"sourcesContent":["secret source"]}')
        with self.assertRaisesRegex(ProductBoundaryError, "distributable source map"):
            inspect_distributable(clean)
        (clean / "assets/app.js.map").unlink()

        self.write("clean-bundle/assets/app.js", b"//# sourceMappingURL=data:application/json;base64,e30=\n")
        with self.assertRaisesRegex(ProductBoundaryError, "inline distributable source map"):
            inspect_distributable(clean)

    def test_bundle_builder_removes_dependency_source_maps(self):
        bundle = self.root / "bundle"
        self.write("bundle/web/app.js.map", b"own source")
        self.write("bundle/envs/core/vendor.MAP", b"upstream source")
        self.write("bundle/web/app.js", b"console.log('runtime')\n")
        self.assertEqual(remove_source_maps(bundle), 2)
        self.assertFalse(any(path.suffix.lower() == ".map" for path in bundle.rglob("*")))
        inspect_distributable(bundle)

    def test_bundle_is_readable_by_a_dedicated_service_user(self):
        bundle = self.root / "permission-bundle"
        self.write("permission-bundle/product/oc_app/app.py", b"product = True\n")
        (bundle / "product").chmod(0o700)
        (bundle / "product/oc_app/app.py").chmod(0o600)
        with self.assertRaisesRegex(ProductBoundaryError, "service account"):
            inspect_distributable(bundle)
        make_runtime_readable(bundle)
        inspect_distributable(bundle)
        self.assertEqual((bundle / "product").stat().st_mode & 0o005, 0o005)
        self.assertEqual((bundle / "product/oc_app/app.py").stat().st_mode & 0o004, 0o004)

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

    def test_source_native_artifact_negative(self):
        self.clean()
        self.write("oc_app/provider.so", b'opaque\x00')
        with self.assertRaises(ProductBoundaryError): select(self.root, "oc-app")

    def test_missing_required_roots_and_files_fail_closed(self):
        self.clean()
        for folder in policy()["required_roots"]["oc-app"]:
            path = self.root / folder
            hidden = path.with_name(path.name + "-missing")
            path.rename(hidden)
            try:
                with self.assertRaises(ProductBoundaryError): select(self.root, "oc-app")
            finally:
                hidden.rename(path)
        (self.root / "hands/adapters/agents.json").unlink()
        with self.assertRaises(ProductBoundaryError): select(self.root, "oc-app")

    def test_deleted_external_root_leaves_identical_product(self):
        self.clean()
        self.write("hermes/runtime.py", b'raise AssertionError("must not import")\n')
        before = select(self.root, "oc-app")[0]
        import shutil
        shutil.rmtree(self.root / "hermes")
        self.assertEqual(before, select(self.root, "oc-app")[0])
        self.assertFalse(any(forbidden.startswith("hermes/") for forbidden in before["files"]))

    def test_bidirectional_ast_source_boundary(self):
        from product_source_boundary import import_edges
        from deployment.product_sources import forbidden_import
        for name, code in [
            ("oc_app/a.py", b'import hermes.api\n'),
            ("oc_app/modules/assistant/adapters/a.py", b'from . import hermes\n'),
            ("oc_app/a.py", b'from storage import provider_home\n'),
            ("oc_app/a.py", b'importlib.import_module("hermes.api")\n'),
        ]:
            self.assertTrue(any(forbidden_import(edge, policy()) for _, edge in import_edges(name, code)))
        for banned in policy()["source_boundary"]["runtime_forbidden_import_roots"]:
            self.assertEqual(import_edges("hermes/runtime.py", f'import {banned}.api\n'.encode())[0][1].split('.')[0], banned)

    def ui_clean(self):
        for name in policy()["source_boundary"]["ui_entries"]:
            self.write(name, b'export const product = true;\n')

    def test_production_ui_graph_rejects_transitive_mock_edge(self):
        from product_source_boundary import ui_graph
        self.ui_clean()
        self.write("frontend/web/src/app/bootstrap/main.tsx", b'import "../../../../frontend-core/src/bridge";\n')
        self.write("frontend/frontend-core/src/bridge.ts", b'export * from "../../../hermes/ui/client";\n')
        errors, count = ui_graph(self.root, policy())
        self.assertTrue(errors)
        self.assertGreaterEqual(count, 2)

    def test_ui_nodenext_alias_and_lazy_edges(self):
        from product_source_boundary import ui_graph
        self.ui_clean()
        self.write("frontend/frontend-core/src/ok.ts", b'export const ok = true;\n')
        self.write("frontend/frontend-core/src/nodenext.ts", b'export * from "./ok.js";\n')
        self.write("frontend/frontend-core/src/business.ts", b'acquisitionApi.import(task, url);\n')
        self.assertFalse(ui_graph(self.root, policy())[0])
        self.write("frontend/web/src/lazy.ts", b'import("@/../../mock-hermes/transport");\n')
        self.assertTrue(ui_graph(self.root, policy())[0])

    def test_source_guard_bidirectional_red_green_and_integration_exclusion(self):
        from product_source_boundary import check
        self.ui_clean()
        self.write("hermes/runtime.py", b'"""Historical OC discussion is allowed."""\n')
        self.write("hermes/tests/test_contract.py", b'import oc_app.api\n')
        self.write("hermes/integrations/probe.py", b'import oc_app.api\n')
        self.write("oc_app/tests/test_old_hermes.py", b'import hermes.api\n')
        self.assertEqual(check(self.root)["external_python"], 1)
        for root in policy()["source_boundary"]["runtime_forbidden_import_roots"]:
            self.write("hermes/runtime.py", f'import {root}.api\n'.encode())
            with self.assertRaisesRegex(ProductBoundaryError, "forbidden source import"):
                check(self.root)
        self.write("hermes/runtime.py", b'pass\n')
        self.write("oc_app/runtime.py", b'from hermes.api import client\n')
        with self.assertRaisesRegex(ProductBoundaryError, "forbidden source import"):
            check(self.root)
        (self.root / "oc_app/runtime.py").unlink()
        self.write("distribution/targets/hermes.yaml", b'{}\n')
        with self.assertRaisesRegex(ProductBoundaryError, "implementation name"):
            check(self.root)
        (self.root / "distribution/targets/hermes.yaml").unlink()
        check(self.root)

    def test_runtime_contract_binds_services_selection_and_pins(self):
        self.assertEqual(set(check_contract(ROOT)["services"]),
                         {"oc-app", "storage-health", "edge"})
        import shutil
        shutil.copytree(ROOT / "deployment/native", self.root / "deployment/native")
        builder = self.root / "deployment/native/build_bundle.py"
        original = builder.read_text()
        builder.write_text(original.replace('stage(REPO, "native"', 'copy(REPO, "native"'))
        with self.assertRaisesRegex(ProductBoundaryError, "bypasses source selection"):
            check_contract(self.root)
        builder.write_text(original.replace("--require-hashes", "--no-hashes"))
        with self.assertRaisesRegex(ProductBoundaryError, "hash-locked"):
            check_contract(self.root)
        builder.write_text(original)
        (self.root / "deployment/native/locks/edge.json").unlink()
        with self.assertRaisesRegex(ProductBoundaryError, "dependency pin"):
            check_contract(self.root)

    def test_native_payload_carries_the_server_command_and_updater(self):
        files = set(select(ROOT, "native")[1])
        for name in ("deployment/native/server.py", "deployment/native/release.py",
                     "deployment/release_host.py", "deployment/native/supervisor.py"):
            self.assertIn(name, files)
        self.assertNotIn("deployment/native/build_bundle.py", files)
        self.assertFalse(any("docker" in name or "compose" in name for name in files))

    def test_oc_app_payload_carries_the_role_map_served_to_human_clients(self):
        files = select(ROOT, "oc-app")[1]
        name = "oc_app/architecture/mcp-role-map.v2.json"
        self.assertIn(name, files)
        document = json.loads(files[name])
        self.assertEqual(document["schema"], "oc.mcp-role-map/2")
        self.assertTrue(document["content_digest"].startswith("sha256:"))
        self.assertEqual({surface["id"] for surface in document["surfaces"]},
                         {"runtime", "architecture"})

    def test_oc_app_payload_carries_the_agent_directory_used_by_setup(self):
        files = select(ROOT, "oc-app")[1]
        name = "hands/adapters/directory.json"
        self.assertIn(name, files)
        document = json.loads(files[name])
        self.assertEqual(document["schema"], "oc.agent-catalog/1")
        self.assertGreaterEqual({row["id"] for row in document["agents"]},
                                {"claude", "codex"})
        self.assertNotIn("hermes", {row["id"] for row in document["agents"]})

    def test_oc_app_payload_carries_every_distribution_release(self):
        files = select(ROOT, "oc-app")[1]
        releases = "distribution/.gen/releases"
        for target in ("claude-code", "claude-code-architecture", "codex",
                       "codex-architecture", "client"):
            manifest_name = f"{releases}/{target}.manifest.json"
            archive_name = f"{releases}/{target}.tar.gz"
            self.assertIn(manifest_name, files)
            self.assertIn(archive_name, files)
            manifest = json.loads(files[manifest_name])
            self.assertEqual(manifest["tar"], f"{target}.tar.gz")
            self.assertEqual(manifest["tar_digest"],
                             "sha256:" + hashlib.sha256(files[archive_name]).hexdigest())


if __name__ == "__main__":
    unittest.main()
