"""Focused tests for cross-platform native bundle assembly."""

from __future__ import annotations

import json
import io
import re
import tarfile
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest import mock

from deployment.native import build_bundle


def _file(path: Path, value: bytes = b"x") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(value)


def _common(python: Path, library: Path) -> None:
    for name in ("ensurepip/a.py", "idlelib/a.py", "tkinter/a.py", "turtledemo/a.py", "turtle.py",
                 "lib2to3/a.py", "pydoc_data/a.py", "config-3.12-test/a", "venv/a.py",
                 "__phello__/a.py", "site-packages/pip/__init__.py", "site-packages/pip-1.dist-info/METADATA",
                 "lib-dynload/_tkinter.test.so"):
        _file(library / name)
    _file(library / "asyncio/__init__.py")
    _file(python / "include/Python.h")
    _file(python / "share/man/python.1")


class RuntimeDependencyLockTest(unittest.TestCase):
    def test_product_runtime_dependencies_are_present_in_core_lock(self) -> None:
        project = tomllib.loads((build_bundle.REPO / "pyproject.toml").read_text(encoding="utf-8"))
        policy = json.loads(
            (build_bundle.REPO / "deployment/product-source-manifest.json").read_text(encoding="utf-8")
        )
        excluded = {
            "contexture-mcp",
            *(name.lower().replace("_", "-") for name in policy["forbidden_dependencies"]),
        }
        required = {
            re.match(r"[A-Za-z0-9_.-]+", requirement).group(0).lower().replace("_", "-")
            for requirement in project["project"]["dependencies"]
        } - excluded
        locked = {
            match.group(1).lower().replace("_", "-")
            for match in re.finditer(
                r"(?m)^([A-Za-z0-9_.-]+)==", (build_bundle.LOCKS / "core.lock").read_text(encoding="utf-8")
            )
        }
        self.assertEqual(required - locked, set())


class ProtectedObservationTest(unittest.TestCase):
    def test_invalid_observation_duration_never_starts_an_instance(self):
        from deployment.tests.validate_protected_bundle import _live
        for value in (None, True, 0, 89, 43201, 90.0, "90"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                _live(Path("unused-bundle"), Path("unused-work"), observation_seconds=value)


class InstallPythonTest(unittest.TestCase):
    def test_pruned_posix_share_aliases_are_never_materialized_during_cross_build(self):
        with tempfile.TemporaryDirectory(prefix="oc-python-cross-") as directory:
            root = Path(directory)
            archive = root / "python.tar.gz"
            with tarfile.open(archive, "w:gz") as bundle:
                alias = tarfile.TarInfo("python/share/terminfo/N/NCR260VT300WPP")
                alias.type = tarfile.SYMTYPE
                alias.linkname = "../n/ncr260vt300wpp"
                bundle.addfile(alias)
                for name, value in (
                    ("python/share/terminfo/n/ncr260vt300wpp", b"unused terminfo"),
                    ("python/bin/python3.12", b"retained interpreter"),
                    ("python/lib/python3.12/asyncio/__init__.py", b"VALUE = 1\n"),
                ):
                    member = tarfile.TarInfo(name)
                    member.size = len(value)
                    bundle.addfile(member, io.BytesIO(value))
            output = root / "runtime"
            output.mkdir()
            build_bundle.install_python(output, archive, build_bundle._sha256(archive), "linux-x86_64")
            self.assertFalse((output / "python" / "share").exists())
            self.assertEqual((output / "python" / "bin" / "python3.12").read_bytes(), b"retained interpreter")
            self.assertEqual((output / "python" / "lib" / "python3.12" / "asyncio" / "__init__.py").read_bytes(),
                             b"VALUE = 1\n")

    def test_excluded_share_members_still_undergo_traversal_validation(self):
        with tempfile.TemporaryDirectory(prefix="oc-python-safe-") as directory:
            root = Path(directory)
            archive = root / "unsafe.tar"
            with tarfile.open(archive, "w") as bundle:
                bundle.addfile(tarfile.TarInfo("python/share/../../../escape"))
            destination = root / "output"
            destination.mkdir()
            with tarfile.open(archive) as bundle, self.assertRaisesRegex(build_bundle.BuildError, "escapes"):
                build_bundle._safe_extract(bundle, destination, excluded=("python/share",))
            self.assertEqual(list(destination.iterdir()), [])


class TrimPythonTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.python = Path(self.temporary.name) / "python"

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def test_linux_removes_build_gui_and_packaging_tools(self) -> None:
        library = self.python / "lib/python3.12"
        _common(self.python, library)
        for name in ("libpython3.12.so", "libpython3.12.so.1.0", "libpython3.so", "libtcl9.so"):
            _file(self.python / "lib" / name)
        for name in ("tcl9.0/a", "tk9.0/a", "itcl4/a", "thread3/a", "pkgconfig/python.pc"):
            _file(self.python / "lib" / name)
        _file(self.python / "bin/python3.12")
        _file(self.python / "bin/python3")
        _file(self.python / "bin/pip3")

        build_bundle.trim_python(self.python, "linux-x86_64")

        self.assertTrue((library / "asyncio/__init__.py").is_file())
        self.assertTrue((self.python / "bin/python3.12").is_file())
        self.assertFalse((self.python / "bin/pip3").exists())
        self.assertFalse((self.python / "lib/libpython3.12.so.1.0").exists())
        self.assertFalse((self.python / "include").exists())
        self.assertFalse((library / "ensurepip").exists())
        self.assertFalse((library / "site-packages/pip").exists())

    def test_windows_keeps_interpreter_but_removes_link_and_tk_assets(self) -> None:
        library = self.python / "Lib"
        _common(self.python, library)
        _file(self.python / "python.exe")
        _file(self.python / "python312.dll")
        _file(self.python / "libs/python312.lib")
        _file(self.python / "tcl/tcl9/a")
        _file(self.python / "Scripts/pip.exe")
        for name in ("tcl90.dll", "tk90.dll", "_tkinter.pyd", "ssl.pyd"):
            _file(self.python / "DLLs" / name)

        build_bundle.trim_python(self.python, "windows-x86_64")

        self.assertTrue((self.python / "python.exe").is_file())
        self.assertTrue((self.python / "python312.dll").is_file())
        self.assertTrue((self.python / "DLLs/ssl.pyd").is_file())
        for name in ("libs", "tcl", "Scripts"):
            self.assertFalse((self.python / name).exists())
        self.assertFalse((self.python / "DLLs/_tkinter.pyd").exists())

    def test_macos_dylib_is_removed_only_after_linkage_is_proved(self) -> None:
        library = self.python / "lib/python3.12"
        _common(self.python, library)
        dylib = self.python / "lib/libpython3.12.dylib"
        _file(dylib)
        for name in ("python3", "python3.12", "pip3", "idle3", "2to3"):
            _file(self.python / "bin" / name)
        with mock.patch.object(build_bundle, "_macos_uses_shared_python", return_value=True):
            build_bundle.trim_python(self.python, "macos-arm64")
        self.assertTrue(dylib.is_file())
        self.assertEqual(sorted(path.name for path in (self.python / "bin").iterdir()), ["python3", "python3.12"])
        _common(self.python, library)
        with mock.patch.object(build_bundle, "_macos_uses_shared_python", return_value=False):
            build_bundle.trim_python(self.python, "macos-arm64")
        self.assertFalse(dylib.exists())

    def test_unknown_macho_layout_is_not_treated_as_proof(self) -> None:
        executable = self.python / "bin/python3.12"
        _file(executable, b"not macho")
        self.assertIsNone(build_bundle._macho_dylib_names(executable))


@unittest.skipUnless(build_bundle.sys.version_info[:2] == (3, 12), "bytecode must be made by Python 3.12")
class PrecompileTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.bundle = Path(self.temporary.name) / "bundle"
        for name in ("python/lib/python3.12/stdlib.py", "envs/core/dependency.py",
                     "product/application.py", "facade/desktop/runtime.py"):
            _file(self.bundle / name, b"VALUE = 1\n")

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def test_standard_library_dependencies_and_source_product_are_compiled(self) -> None:
        build_bundle.precompile(self.bundle, product=True)
        for name in ("python/lib/python3.12/__pycache__/stdlib.cpython-312.pyc",
                     "envs/core/__pycache__/dependency.cpython-312.pyc",
                     "product/__pycache__/application.cpython-312.pyc",
                     "facade/desktop/__pycache__/runtime.cpython-312.pyc"):
            self.assertTrue((self.bundle / name).is_file(), name)

    def test_protected_product_is_not_compiled_but_runtime_is(self) -> None:
        build_bundle.precompile(self.bundle, product=False)
        self.assertFalse((self.bundle / "product/__pycache__").exists())
        self.assertTrue((self.bundle / "python/lib/python3.12/__pycache__/stdlib.cpython-312.pyc").is_file())

    def test_wrong_host_python_is_a_release_build_error(self) -> None:
        with mock.patch.object(build_bundle.sys, "version_info", (3, 11)):
            with self.assertRaisesRegex(build_bundle.BuildError, "Python 3.12"):
                build_bundle.precompile(self.bundle, product=False)

    def test_a_compile_error_fails_the_build(self) -> None:
        _file(self.bundle / "envs/core/broken.py", b"not valid python !!!\n")
        with self.assertRaisesRegex(build_bundle.BuildError, "could not precompile"):
            build_bundle.precompile(self.bundle, product=False)


if __name__ == "__main__":
    unittest.main()
