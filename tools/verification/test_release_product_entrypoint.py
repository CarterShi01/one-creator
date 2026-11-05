"""Run the release shell in a disposable fake host; no Docker, SSH or release."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
STUB = r'''#!__PYTHON__
import json, os, sys
from pathlib import Path
name = Path(sys.argv[0]).name
args = sys.argv[1:]
root = Path(os.environ["FIXTURE_ROOT"])
stdin = sys.stdin.read() if name == "uv" and args[-1:] == ["-"] else ""
with (root / "calls.jsonl").open("a") as log:
    log.write(json.dumps([name, args, stdin]) + "\n")
if name == "git":
    if args[:1] == ["rev-parse"]: print("fixture-revision")
elif name == "tailscale": print("127.0.0.1")
elif name == "docker":
    if args[:1] == ["inspect"]: print("healthy")
elif name == "uv":
    if "path" in args: print(root / "locked-contexture")
    elif "distribution/package/build_release.py" in args:
        assert "--target" in args, "product build must select explicit targets"
        target = args[args.index("--target") + 1]
        assert target in {"claude-code", "codex"}
        (root / "distribution/.gen/releases" / (target + ".tar.gz")).write_bytes(b"fixture")
    elif stdin:
        assert "PROVIDER_HERMES_SCOPE" not in stdin
        assert "register_provisioned" not in stdin
    else:
        assert args == ["run", "python", "tools/verification/agent_interface_gate.py", "offline"]
elif name == "curl":
    url = args[-1]
    if "-w" in args: print("401" if url.endswith("/mcp") else "404" if "__missing" in url else "200")
    elif url.endswith("/admission"): print('{"principals":[]}')
    elif url.endswith("/api/health"): print('{"facade":"ready"}')
    elif url == "https://mcp.enjoyapier.cloud/health": print("ok")
    elif url.endswith("/handbook/"): print('<main data-oc-handbook="1"><h1>OC Handbook</h1></main>')
    elif url == "https://oc.enjoyapier.cloud/": print('<script src="assets/fixture.js"></script>')
    else: print("{}")
'''


class ProductReleaseTests(unittest.TestCase):
    def run_fixture(self, *, verify=False, legacy=False, missing=False):
        with tempfile.TemporaryDirectory(prefix="oc-release-contract-", dir="/tmp") as raw:
            root = Path(raw)
            (root / "tools").mkdir()
            shutil.copyfile(ROOT / "tools/release-cockpit.sh", root / "tools/release-cockpit.sh")
            (root / "distribution/.gen/releases").mkdir(parents=True)
            (root / "locked-contexture/contexture").mkdir(parents=True)
            (root / "locked-contexture/contexture/__init__.py").touch()
            private = root / "storage/providers/hermes/home"
            private.mkdir(parents=True)
            (private / "credential").write_bytes(b"sentinel-never-read-or-write")
            before = (private / "credential").stat().st_mtime_ns
            binary = root / "bin"
            binary.mkdir()
            for name in ("git", "docker", "curl", "ssh", "rsync", "tailscale", "uv"):
                path = binary / name
                path.write_text(STUB.replace("__PYTHON__", sys.executable))
                path.chmod(0o755)
            env = {key: value for key, value in os.environ.items() if not key.startswith("OC_")}
            env.update(PATH=str(binary) + os.pathsep + os.environ["PATH"], FIXTURE_ROOT=str(root),
                OC_STORAGE_ROOT=str(root / "storage"), OC_ACCOUNT_SESSION_SECRET="fixture-secret",
                OC_KANBOARD_API_TOKEN="fixture-kanboard", OC_APP_PUBLIC_URL="https://entry.example")
            if not missing:
                env["OC_COCKPIT_TOKEN" if legacy else "OC_RELEASE_VERIFY_TOKEN"] = "fixture-http-token"
            result = subprocess.run(["bash", str(root / "tools/release-cockpit.sh"),
                *(["--verify"] if verify else [])], env=env, text=True, capture_output=True)
            calls = [json.loads(line) for line in (root / "calls.jsonl").read_text().splitlines()]
            self.assertEqual((private / "credential").read_bytes(), b"sentinel-never-read-or-write")
            self.assertEqual((private / "credential").stat().st_mtime_ns, before)
            self.assertNotIn("fixture-http-token", result.stdout + result.stderr)
            return result, calls

    def test_release_and_verify_do_not_manage_independent_or_legacy_agents(self):
        for verify in (False, True):
            with self.subTest(verify=verify):
                result, calls = self.run_fixture(verify=verify)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                for name, args, stdin in calls:
                    if name in {"docker", "uv", "ssh", "rsync"}:
                        self.assertNotIn("hermes", json.dumps([args, stdin]).lower())
                    if name == "docker":
                        self.assertNotIn("rm", args)
                        self.assertNotIn("stop", args)
                scripts = [stdin for name, _, stdin in calls if name == "uv" and stdin]
                self.assertEqual(len(scripts), int(verify))
                self.assertEqual(sum("agent_interface_gate.py" in str(args) for _, args, _ in calls), int(verify))

    def test_deprecated_explicit_credential_remains_read_only(self):
        result, _ = self.run_fixture(legacy=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("deprecated", result.stderr)

    def test_missing_credential_fails_before_build_or_service_mutation(self):
        result, calls = self.run_fixture(missing=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("OC_RELEASE_VERIFY_TOKEN is required", result.stderr)
        self.assertFalse(any(name in {"docker", "uv", "ssh", "rsync"} for name, _, _ in calls))


if __name__ == "__main__":
    unittest.main()