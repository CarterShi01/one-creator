from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest
import zipfile

from deployment.product_sources import policy, select, violations
from distribution.package import build_client
from distribution.package.build_product_bridge import build as build_bridge


ROOT = Path(__file__).resolve().parents[2]


class ProductPackageBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix=".oc-package-boundary-tests-", dir=ROOT)
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)

    def isolated(self, path, program):
        result = subprocess.run(
            [sys.executable, "-I", "-B", "-c", program, str(path)],
            cwd=self.root, capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_standard_managed_client_excludes_native_adapter_and_imports_without_desktop(self):
        output = self.root / "release"
        build_client.build(output)
        staged = self.root / "standalone"
        staged.mkdir()
        with tarfile.open(output / "client.tar.gz") as archive:
            package = json.load(archive.extractfile("package.json"))
            names = {row["path"] for row in package["files"]}
            self.assertNotIn("distribution/client/product_rpc.py", names)
            self.assertFalse(any(name.startswith("desktop/") for name in names))
            for name in names:
                target = staged / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(archive.extractfile("payload/" + name).read())
        self.isolated(staged, """
import importlib, importlib.abc, importlib.util, pathlib, sys
sys.path.insert(0,sys.argv[1])
class NoDesktop(importlib.abc.MetaPathFinder):
    def find_spec(self,fullname,path=None,target=None):
        if fullname=="desktop" or fullname.startswith("desktop."):
            raise AssertionError("ordinary Client imported desktop")
sys.meta_path.insert(0,NoDesktop())
for name in ("connection","credential_lifecycle","mcp_registration","mcp_bridge",
             "omnigent_host","host_registration","managed_units","state.layout"):
    importlib.import_module("distribution.client."+name)
assert importlib.util.find_spec("distribution.client.product_rpc") is None
assert not any(n=="desktop" or n.startswith("desktop.") for n in sys.modules)
""")

    def test_owned_native_bridge_intentionally_includes_runtime_but_no_ui(self):
        archive = self.root / "oc-product.pyz"
        build_bridge(archive)
        with zipfile.ZipFile(archive) as package:
            names = set(package.namelist())
        self.assertIn("distribution/client/product_rpc.py", names)
        self.assertEqual({name for name in names if name.startswith("desktop/")},
                         {"desktop/__init__.py", "desktop/runtime.py", "desktop/bundle_check.py"})
        self.assertFalse(any(name.endswith((".js", ".cjs", ".html", ".tsx")) for name in names))
        self.isolated(archive, """
import sys
sys.path.insert(0,sys.argv[1])
from desktop import runtime
from distribution.client import product_rpc
assert product_rpc.ProductEffects.__mro__[1] is runtime.Effects
assert "create" in runtime.ACTIONS
""")

    def test_core_selection_rejects_desktop_imports_and_tracks_edge_resources(self):
        rules = policy()
        self.assertTrue(violations("distribution/bundle/fixture.py", b"from desktop import runtime", rules))
        self.assertTrue(violations("deployment/fixture.py", b"__import__('desktop.runtime')", rules))
        for kind in ("oc-app", "installer"):
            _, selected = select(ROOT, kind)
            self.assertNotIn("distribution/client/product_rpc.py", selected)
            self.assertFalse(any(name.startswith("desktop/") for name in selected))
            if kind == "oc-app":
                self.assertIn("distribution/bundle/setup.py", selected)
                self.assertNotIn("distribution/client/enrollment.py", selected)
        expected = {"deployment/personal/generate-machine-routes.mjs",
                    "deployment/personal/oc-app-proxy.conf",
                    "cockpit/gateway/src/public-surface.generated.ts"}
        self.assertTrue(expected.issubset(set(rules["build_resources"]["edge"])))


if __name__ == "__main__":
    unittest.main()
