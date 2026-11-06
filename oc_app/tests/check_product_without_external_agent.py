"""Full Application, Catalog and public HTTP work with Hermes unavailable."""
import importlib.abc
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

class AbsentHermes(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname == "hermes" or fullname.startswith("hermes."):
            raise ModuleNotFoundError("Hermes is absent from the product", name=fullname)

def main():
    root = Path(__file__).resolve().parents[2]
    if "--isolated-product" not in sys.argv:
        # A real source-absent checkout, not merely an import hook against the
        # original repository. Include all OC fixtures and full root contracts.
        with tempfile.TemporaryDirectory(prefix="oc-source-absent-", dir="/tmp") as directory:
            isolated = Path(directory)
            ignored = shutil.ignore_patterns("__pycache__", "*.pyc", ".git", "node_modules")
            for name in ("oc_app", "storage", "automation", "hands", "substrate",
                         "distribution"):
                shutil.copytree(root / name, isolated / name, ignore=ignored)
            sources = Path("docs/reference/team-sources")
            shutil.copytree(root / sources, isolated / sources, ignore=ignored)
            assert not (isolated / "hermes").exists()
            contexture = Path(__import__("contexture").__file__).resolve().parent
            shutil.copytree(contexture, isolated / "contexture", ignore=ignored)
            env = dict(os.environ, PYTHONPATH=str(isolated), PYTHONDONTWRITEBYTECODE="1")
            result = subprocess.run([sys.executable, "-B", "-m",
                "oc_app.tests.check_product_without_external_agent", "--isolated-product"],
                cwd=isolated, env=env)
            return result.returncode
    assert not (root / "hermes").exists(), "Hermes source directory must actually be absent"
    assert not any(n == "hermes" or n.startswith("hermes.") for n in sys.modules)
    sys.meta_path.insert(0, AbsentHermes())
    from storage.api import StorageCatalog
    from storage.model import StorageLocationError
    catalog = StorageCatalog()
    for name in ("hermes", "undeclared-fixture"):
        try:
            catalog.provider_home(name)
        except StorageLocationError:
            pass
        else:
            raise AssertionError("undeclared provider lookup accepted")
    import asyncio
    from oc_app.tests.check_application_root import check
    asyncio.run(check())
    print("Full Application compiled with Hermes imports denied", flush=True)
    import unittest
    suite = unittest.defaultTestLoader.loadTestsFromName("oc_app.tests.test_resident_public_mcp")
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    assert not any(n == "hermes" or n.startswith("hermes.") for n in sys.modules)
    return int(not result.wasSuccessful())

if __name__ == "__main__":
    raise SystemExit(main())