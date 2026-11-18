"""Tests for the protected product (deployment/native/protect.py).

The rule tests need nothing.  The build tests compile a small product for
this machine, so they run only where the pinned toolchain can be used: ``uv``
on PATH (or ``OC_UV``) and the pinned CPython archive of this platform already
in the build cache (``.gen/native-cache``; any bundle build downloads it).
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import uuid
from pathlib import Path

from deployment.native import build_bundle, protect

REPO = Path(__file__).resolve().parents[2]
CACHE = Path(os.environ.get("OC_NATIVE_CACHE", REPO / ".gen" / "native-cache"))
RULES = {
    "interpreted_import_roots": ["pydantic"],
    "interpreted": ["pkg/plain.py"],
    "require_native": ["pkg/core.py"],
    "max_interpreted_line_share": 0.5,
    "stamps": [{"path": "pkg/core.py", "line": "PROTECTED = False  # stamp",
                "replacement": "PROTECTED = True"}],
}
SOURCES = {
    "pkg/__init__.py": "from .core import VALUE\n",
    "pkg/core.py": (
        "import json\nfrom dataclasses import dataclass\nfrom pathlib import Path\n\n"
        "PROTECTED = False  # stamp\nVALUE = 41 + 1\n\n\n"
        "@dataclass(frozen=True, slots=True)\nclass Point:\n    x: int\n    y: int = 2\n\n\n"
        "def data():\n    \"\"\"Read the file beside this module.\"\"\"\n"
        "    return json.loads(Path(__file__).with_name('data.json').read_text())\n\n\n"
        "async def later(value):\n    return value\n"
    ),
    "pkg/data.json": '{"answer": 42}\n',
    "pkg/plain.py": "def interpreted():\n    return 'bytecode'\n",
    "pkg/cli.py": (
        "import sys\n\n\ndef main():\n    print('ran', __name__, sys.argv[1:])\n    return 0\n\n\n"
        "if __name__ == '__main__':\n    raise SystemExit(main())\n"
    ),
    "pkg/__main__.py": "from .cli import main\n\nraise SystemExit(main())\n",
    "pkg/space/leaf.py": "LEAF = 'namespace'\n",
}


def _write(root: Path, sources: dict[str, str]) -> None:
    for name, content in sources.items():
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")


class RulesTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name) / "product"
        _write(self.root, SOURCES)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def tiers(self, rules: dict = RULES) -> dict[str, str]:
        return {module.path: module.tier for module in protect.collect([self.root], rules)}

    def test_native_by_default_and_interpreted_only_by_rule(self) -> None:
        (self.root / "pkg/models.py").write_text("from pydantic import BaseModel\n")
        (self.root / "pkg/typed.py").write_text(
            "from typing import TYPE_CHECKING\nif TYPE_CHECKING:\n    import pydantic\n")
        tiers = self.tiers()
        self.assertEqual(tiers["pkg/plain.py"], "interpreted")
        self.assertEqual(tiers["pkg/models.py"], "interpreted")
        # An import that never runs does not make a module interpreted.
        self.assertEqual(tiers["pkg/typed.py"], "native")
        self.assertEqual({name for name, tier in tiers.items() if tier == "interpreted"},
                         {"pkg/plain.py", "pkg/models.py"})

    def test_stamp_changes_what_is_compiled_but_not_the_reviewed_digest(self) -> None:
        import hashlib

        core = next(module for module in protect.collect([self.root], RULES)
                    if module.path == "pkg/core.py")
        self.assertIn(b"PROTECTED = True", core.source)
        self.assertEqual(core.reviewed,
                         hashlib.sha256((self.root / "pkg/core.py").read_bytes()).hexdigest())
        self.assertNotEqual(core.reviewed, core.digest)

    def test_stamp_accepts_a_windows_checkout_without_changing_its_newlines(self) -> None:
        target = self.root / "pkg/core.py"
        target.write_bytes(SOURCES["pkg/core.py"].encode().replace(b"\n", b"\r\n"))
        core = next(module for module in protect.collect([self.root], RULES)
                    if module.path == "pkg/core.py")
        self.assertIn(b"PROTECTED = True\r\n", core.source)
        self.assertNotIn(b"PROTECTED = False", core.source)
        self.assertNotIn(b"\n", core.source.replace(b"\r\n", b""))

    def test_a_stamp_that_does_not_match_fails(self) -> None:
        (self.root / "pkg/core.py").write_text("PROTECTED = None\n")
        with self.assertRaisesRegex(protect.ProtectionError, "stamp"):
            protect.collect([self.root], RULES)
        (self.root / "pkg/core.py").unlink()
        with self.assertRaisesRegex(protect.ProtectionError, "missing"):
            protect.collect([self.root], RULES)

    def test_a_required_native_module_cannot_become_interpreted(self) -> None:
        (self.root / "pkg/core.py").write_text("import pydantic\nPROTECTED = False  # stamp\n")
        with self.assertRaisesRegex(protect.ProtectionError, "must be native"):
            protect.collect([self.root], RULES)

    def test_activation_pin_matches_the_official_key_id(self) -> None:
        import base64
        import hashlib

        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

        public = Ed25519PrivateKey.generate().public_key()
        pem = public.public_bytes(serialization.Encoding.PEM,
                                  serialization.PublicFormat.SubjectPublicKeyInfo)
        der = public.public_bytes(serialization.Encoding.DER,
                                  serialization.PublicFormat.SubjectPublicKeyInfo)
        key_id, encoded = protect.activation_pin(pem)
        self.assertEqual(key_id, hashlib.sha256(der).hexdigest()[:24])
        self.assertEqual(base64.b64decode(encoded), public.public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw))


class ActivationKeyTest(unittest.TestCase):
    def test_a_new_key_is_private_never_overwritten_and_never_in_the_repository(self) -> None:
        from cryptography.hazmat.primitives import serialization

        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory) / "activation"
            key_id, encoded = protect.new_activation_key(home, "activation-test")
            private = home / "activation-test.pem"
            self.assertEqual((key_id, encoded),
                             protect.activation_pin((home / "activation-test.public.pem").read_bytes()))
            if os.name != "nt":
                self.assertEqual(private.stat().st_mode & 0o777, 0o600)
                self.assertEqual((home / "activation-test.env").stat().st_mode & 0o777, 0o600)
            # The .env line is the PEM as the official Home reads it.
            import base64

            name, _, value = (home / "activation-test.env").read_text().strip().partition("=")
            self.assertEqual(name, "OC_HOME_ACTIVATION_SIGNING_PRIVATE_KEY_B64")
            loaded = serialization.load_pem_private_key(base64.b64decode(value), password=None)
            self.assertEqual(loaded.private_bytes_raw(),
                             serialization.load_pem_private_key(private.read_bytes(), None).private_bytes_raw())
            with self.assertRaisesRegex(protect.ProtectionError, "already exists"):
                protect.new_activation_key(home, "activation-test")
        with self.assertRaisesRegex(protect.ProtectionError, "outside the repository"):
            protect.new_activation_key(REPO / "deployment" / "keys", "activation-test")
        self.assertFalse((REPO / "deployment" / "keys").exists())


def _toolchain() -> tuple[str, Path, str, str] | None:
    uv = os.environ.get("OC_UV") or shutil.which("uv")
    platform = build_bundle.host_platform_name()
    if not uv or platform is None or sys.version_info[:2] != (3, 12):
        return None
    pins = json.loads((build_bundle.LOCKS / "python.json").read_text(encoding="utf-8"))
    entry = pins["archives"][platform]
    archive = CACHE / entry["file"]
    return (uv, archive, entry["sha256"], platform) if archive.is_file() else None


@unittest.skipUnless(_toolchain(), "needs uv and the cached CPython archive of this platform")
class BuildTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.uv, cls.archive, cls.sha256, cls.platform = _toolchain()
        cls._tmp = tempfile.TemporaryDirectory()
        cls.base = Path(cls._tmp.name)
        cls.product = cls.base / "bundle" / "product"
        _write(cls.product, SOURCES)
        cls.receipt = cls.build(cls.product)

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmp.cleanup()

    @classmethod
    def build(cls, product: Path) -> dict:
        return protect.protect(product, None, cls.platform, python_archive=cls.archive,
                               python_sha256=cls.sha256, cache=CACHE, uv=cls.uv, rules=RULES)

    def python(self, *arguments: str, product: Path | None = None) -> subprocess.CompletedProcess:
        environment = {"PYTHONPATH": str(product or self.product), "PYTHONDONTWRITEBYTECODE": "1",
                       "PATH": os.environ.get("PATH", "")}
        return subprocess.run([sys.executable, "-s", *arguments], env=environment, cwd=self.base,
                              capture_output=True, text=True, check=False)

    def run_code(self, code: str) -> str:
        completed = self.python("-c", code)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        return completed.stdout.strip()

    def test_no_source_remains_and_the_receipt_describes_the_product(self) -> None:
        names = sorted(path.relative_to(self.product).as_posix()
                       for path in self.product.rglob("*") if path.is_file())
        library = self.receipt["library"]["file"]
        self.assertEqual(names, sorted([
            library, "pkg/__init__.pyc", "pkg/data.json", "pkg/plain.pyc",
            "product-protection.json"]))
        self.assertEqual(self.receipt["coverage"]["native_modules"], 5)
        self.assertEqual(self.receipt["modules"]["pkg/plain.py"]["tier"], "interpreted")
        protect.verify_receipt(self.product)
        # Function bodies are machine code: no statement of the source survives.
        binary = (self.product / library).read_bytes()
        for statement in (b"def data", b"json.loads(Path(__file__)", b"PROTECTED = True"):
            self.assertNotIn(statement, binary)

    def test_modules_behave_like_their_sources(self) -> None:
        output = self.run_code(
            "import asyncio, importlib.resources, inspect, pkg, pkg.core as core, pkg.plain\n"
            "import pkg.space.leaf as leaf\n"
            "print(pkg.VALUE, core.__name__, core.Point(1), core.data()['answer'])\n"
            "print(core.Point.__module__, core.data.__doc__, asyncio.run(core.later(7)))\n"
            "print(inspect.iscoroutinefunction(core.later), pkg.plain.interpreted(), leaf.LEAF)\n"
            "print(importlib.resources.files('pkg').joinpath('data.json').read_text().strip())\n"
            "print(type(core.__loader__).__name__, core.__file__.endswith('core.py'), core.PROTECTED)\n"
            "try:\n    inspect.getsource(core)\nexcept OSError:\n    print('no source')\n")
        self.assertEqual(output.splitlines(), [
            "42 pkg.core Point(x=1, y=2) 42",
            "pkg.core Read the file beside this module. 7",
            "True bytecode namespace",
            '{"answer": 42}',
            "NativeLoader True True",
            "no source",
        ])

    def test_native_modules_run_with_dash_m(self) -> None:
        module = self.python("-m", "pkg.cli", "a")
        self.assertEqual((module.returncode, module.stdout.strip()), (0, "ran __main__ ['a']"), module.stderr)
        package = self.python("-m", "pkg", "b")
        self.assertEqual((package.returncode, package.stdout.strip()), (0, "ran pkg.cli ['b']"), package.stderr)

    def test_a_rebuild_compiles_only_what_changed(self) -> None:
        again = self.base / "again" / "product"
        _write(again, SOURCES)
        self.assertEqual(self.build(again)["build"]["compiled"], 0)
        # Content no earlier run can have left in the shared compile cache.
        token = uuid.uuid4().hex
        changed = self.base / "changed" / "product"
        _write(changed, {**SOURCES, "pkg/space/leaf.py": f"LEAF = '{token}'\n"})
        receipt = self.build(changed)
        self.assertEqual((receipt["build"]["translated"], receipt["build"]["compiled"]), (1, 1))
        completed = self.python("-c", "import pkg.space.leaf as leaf; print(leaf.LEAF)", product=changed)
        self.assertEqual(completed.stdout.strip(), token, completed.stderr)

    def test_a_replaced_library_or_added_source_is_detected(self) -> None:
        copy = self.base / "tampered" / "product"
        shutil.copytree(self.product, copy)
        (copy / "pkg" / "extra.py").write_text("x = 1\n")
        with self.assertRaisesRegex(protect.ProtectionError, "source in a protected product"):
            protect.verify_receipt(copy)
        (copy / "pkg" / "extra.py").unlink()
        with open(copy / self.receipt["library"]["file"], "ab") as stream:
            stream.write(b"\0")
        with self.assertRaisesRegex(protect.ProtectionError, "does not match"):
            protect.verify_receipt(copy)

    def test_too_much_bytecode_is_refused(self) -> None:
        product = self.base / "share" / "product"
        _write(product, SOURCES)
        with self.assertRaisesRegex(protect.ProtectionError, "bytecode"):
            protect.protect(product, None, self.platform, python_archive=self.archive,
                            python_sha256=self.sha256, cache=CACHE, uv=self.uv,
                            rules={**RULES, "max_interpreted_line_share": 0.01})


if __name__ == "__main__":
    unittest.main()
