"""Product defaults and explicit legacy mock compatibility, without user state."""
import subprocess
import json
import sys
import unittest
import os
import tarfile
from pathlib import Path
from tempfile import TemporaryDirectory

from distribution.bundle.service import ReleaseCatalog, ReleaseNotFound, TARGETS, render_launcher, render_windows_launcher
from distribution.targets.loader import all_targets, load
from distribution.package.build_client import sources


class ProductSeparationTests(unittest.TestCase):
    def test_generic_bootstrap_does_not_detect_installed_claude(self):
        script = Path(__file__).resolve().parents[1] / "cli/oc"
        source = script.read_text().rsplit('\ncase "${1:-}" in\n', 1)[0]
        with TemporaryDirectory() as folder:
            library = Path(folder) / "library.sh"
            library.write_text(source)
            probe = '''source "$1"
_check_pydeps() { return 0; }
_oc_app_base() { echo https://example.invalid; }
_ensure_machine_ref() { echo machine://fixture; }
_project_hint() { echo fixture; }
_detect_hand() { echo claude; }
_device_enroll() { echo "SELECTED=$2"; return 75; }
cmd_bootstrap
'''
            result = subprocess.run(["bash", "-c", probe, str(script), str(library)],
                env={"HOME": folder, "PATH": "/usr/bin:/bin"}, text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("SELECTED=mcp", result.stdout)

    def test_default_release_generator_and_freshness_exclude_mock(self):
        root = Path(__file__).resolve().parents[2]
        script = root / "distribution/package/build_release.py"
        with TemporaryDirectory() as folder:
            for profile in ("runtime", "architecture"):
                output = Path(folder) / profile
                command = [sys.executable, str(script), "--out", str(output), "--profile", profile]
                subprocess.run(command, cwd=root, check=True, capture_output=True, text=True)
                names = {path.name for path in output.iterdir()}
                self.assertEqual(len(names), 4, names)
                self.assertFalse(any("hermes" in name for name in names))
                subprocess.run([*command, "--check"], cwd=root, check=True, capture_output=True, text=True)
                manifest = next(output.glob("*.manifest.json"))
                manifest.write_text("{}\n")
                self.assertNotEqual(subprocess.run([*command, "--check"], cwd=root,
                    capture_output=True, text=True).returncode, 0)

    def test_product_contains_no_dedicated_cli_or_archive(self):
        dist = Path(__file__).resolve().parents[1]
        self.assertFalse((dist / "cli/oc-hermes-mock").exists())
        self.assertFalse((dist / "apply/hermes_package_applier.py").exists())
        self.assertFalse(list((dist / ".gen/releases").glob("hermes*")))

    def test_all_shipped_releases_exclude_dedicated_sources(self):
        releases = Path(__file__).resolve().parents[1] / ".gen/releases"
        archives = sorted(releases.glob("*.tar.gz"))
        self.assertTrue(archives)
        for archive in archives:
            with self.subTest(archive=archive.name), tarfile.open(archive) as bundle:
                for member in bundle.getmembers():
                    parts = Path(member.name).parts
                    self.assertFalse(any(part.lower() == "hermes" for part in parts), member.name)
                    self.assertNotIn("hermes_package_applier.py", parts)
                    if not member.isfile() or not member.name.endswith((".py", ".js", ".mjs")):
                        continue
                    stream = bundle.extractfile(member)
                    self.assertIsNotNone(stream)
                    text = stream.read().decode("utf-8")
                    import re
                    self.assertIsNone(re.search(r"(?m)^\s*(?:from\s+hermes(?:\.|\s)|import\s+hermes(?:\.|\s|$))", text), member.name)

    def test_catalog_defaults_and_explicit_mock(self):
        def rows(*args):
            result = subprocess.run([sys.executable, "-m", "distribution.client.agent_catalog",
                "list", *args], capture_output=True, text=True, check=True)
            return {row["agent"] for row in json.loads(result.stdout)["adapters"]}
        self.assertNotIn("hermes", rows())
        self.assertTrue({"codex", "claude"} <= rows())
        command = [sys.executable, "-m", "distribution.client.agent_catalog", "resolve", "hermes"]
        self.assertNotEqual(subprocess.run(command, capture_output=True).returncode, 0)
        self.assertNotEqual(subprocess.run([*command, "--include-mock"], capture_output=True).returncode, 0)

    def test_defaults_exclude_mock(self):
        self.assertNotIn("hermes", all_targets())
        self.assertNotIn("hermes", TARGETS)
        self.assertNotIn("hermes-architecture", TARGETS)
        with self.assertRaises(ValueError):
            load("hermes")
        self.assertEqual(set(all_targets()), {"claude-code", "codex"})
        with TemporaryDirectory() as root:
            catalog = ReleaseCatalog(Path(root))
            with self.assertRaises(ReleaseNotFound):
                catalog.resolve("hermes")
            with self.assertRaises(TypeError):
                ReleaseCatalog(Path(root), include_mock=True)

    def test_client_payload_has_no_native_mock(self):
        payload = sources()
        self.assertTrue(payload)
        self.assertFalse(any("hermes" in path.lower() for path in payload))
        self.assertFalse(any("hermes_package_applier" in path for path in payload))

    def test_launcher_never_execs_product_chat(self):
        launcher = render_launcher(base_url="https://example.invalid").decode()
        self.assertNotIn("docker compose exec", launcher)
        self.assertNotIn('OC_SERVICE:-hermes-agent', launcher)
        self.assertIn("selected_agent=mcp", launcher)
        windows = render_windows_launcher(base_url="https://example.invalid").decode()
        self.assertIn('$script:DefaultAgent = "mcp"', windows)
        script = Path(__file__).resolve().parents[1] / "cli" / "oc"
        with TemporaryDirectory() as home:
            result = subprocess.run(["bash", str(script), "chat"],
                env={"HOME": home, "PATH": "/usr/bin:/bin"}, capture_output=True, text=True)
            self.assertEqual(result.returncode, 64)
            self.assertIn("共同 MCP", result.stderr)
            self.assertEqual(list(Path(home).iterdir()), [])


if __name__ == "__main__":
    unittest.main()