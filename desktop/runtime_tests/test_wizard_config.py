from __future__ import annotations

import base64
import contextlib
import copy
import hashlib
import io
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock
import uuid

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from desktop import runtime
from distribution.client import product_rpc
from distribution.package.build_product_bridge import build
from desktop.runtime_tests import test_product_bridge as bridge_tests
from desktop.runtime_tests.test_runtime import ROOT


class WizardFixture:
    def configure(self, directory):
        self.secret = "wizard-sentinel-" + uuid.uuid4().hex
        self.model = {"provider": "openai-compatible", "endpoint": "https://embedding.example.test/v1",
                      "api_key": self.secret, "model": "explicit-embedding-model", "dimension": 1536}
        self.official = "https://home.example.test"
        key = Ed25519PrivateKey.generate().public_key()
        pem = key.public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
        der = key.public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
        self.home_document = {"schema": "contextoctopus.identity-handoff-keys/1", "issuer": self.official,
                              "keys": [{"key_id": hashlib.sha256(der).hexdigest()[:24],
                                        "public_key_pem": pem.decode()}]}
        self.home_requests, self.installs, self.chmods = [], [], []
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        if os.name == "nt":
            # Only POSIX filesystem primitives are simulated on this Windows
            # test host; the existing config writer and schema checks run.
            original_chmod = os.chmod
            def chmod(path, mode, **kwargs):
                self.chmods.append((Path(path), mode))
                return original_chmod(path, mode)
            self.stack.enter_context(mock.patch("os.geteuid", create=True, return_value=0))
            self.stack.enter_context(mock.patch("deployment.config.os.chmod", side_effect=chmod))
            self.stack.enter_context(mock.patch("deployment.config.stat.S_IMODE", return_value=0o600))
            shim = types.SimpleNamespace(LOCK_EX=2, LOCK_NB=4, LOCK_UN=8, flock=lambda *args: None)
            self.stack.enter_context(mock.patch.dict(sys.modules, {"fcntl": shim}))
        from deployment import config
        import deployment.executor
        self.config_writer = self.stack.enter_context(mock.patch(
            "deployment.config.write_private_config", wraps=config.write_private_config))
        self.release = types.SimpleNamespace(
            root=directory / "release", release_id="fixture-release",
            config_schema_path=ROOT / "deployment" / "personal" / "config.schema.json",
        )
        self.signature = {"verified": True}
        self.stack.enter_context(mock.patch("deployment.release.load_release", return_value=self.release))
        self.stack.enter_context(mock.patch("deployment.signature.verify_release_signature", return_value=self.signature))
        self.acquisition = self.stack.enter_context(mock.patch(
            "deployment.acquire.acquire_release_url", return_value=(self.release, self.signature)))
        from deployment.doctor import run_doctor
        self.original_doctor = run_doctor
        def doctor(plan, **kwargs):
            if not any(item[0].instance_root == plan.instance_root for item in self.installs):
                self.assertFalse(plan.instance_root.exists() and any(plan.instance_root.iterdir()),
                                 "preflight must not adopt a root populated by staging/wizard input")
            return {"host_ready": True, "install_ready": True, "failures": [], "checks": []}
        self.stack.enter_context(mock.patch("deployment.doctor.run_doctor", side_effect=doctor))
        self.stack.enter_context(mock.patch("deployment.executor.execute_install", side_effect=self.install_domain))
        self.tool = directory / "owned-tool"
        self.tool.write_bytes(b"fixture executable, never run")

    def home_http(self, endpoint, path, **kwargs):
        self.assertEqual(endpoint, self.official)
        self.assertEqual(path, "/api/home/identity-handoff/keys")
        self.assertNotIn(self.secret, json.dumps(kwargs))
        self.assertNotIn("body", kwargs)
        self.assertNotIn("token", kwargs)
        self.home_requests.append((endpoint, path, kwargs))
        return 200, self.home_document

    def install_domain(self, placement, doctor, release, signature, **kwargs):
        from deployment.config import load_config, write_private_config
        self.assertTrue(doctor["host_ready"])
        self.assertTrue(signature["verified"])
        source = kwargs["private_config"]
        self.assertNotIn(self.secret, str(source))
        self.assertNotEqual(source, placement.instance_root / "config" / "instance.json")
        environment = load_config(source, release)
        self.assertEqual(environment["OC_EMBEDDING_API_KEY"], self.secret)
        self.assertEqual(environment["OC_EMBEDDING_DIMENSION"], "1536")
        target = placement.instance_root / "config" / "instance.json"
        placement.instance_root.mkdir(mode=0o700, parents=True, exist_ok=True)
        target.parent.mkdir(mode=0o700, exist_ok=True)
        write_private_config(target, environment, apply=True)
        self.installs.append((placement, source, kwargs))
        return {"ok": True}

    def local_status(self, root):
        installed = any(item[0].instance_root == root for item in self.installs)
        return {"installed": installed, "live": installed, "ready": installed, "ownerReady": False}

    def which(self, name):
        return str(self.tool) if name in {"docker", "cosign"} else None

    def assert_private_result(self, response, state_root, instance_root):
        self.assertTrue(response["ok"], response)
        self.assertNotIn(self.secret, json.dumps(response))
        state = (state_root / "state.json").read_text()
        self.assertNotIn(self.secret, state)
        self.assertNotIn("modelProvider", state)
        canonical = instance_root / "config" / "instance.json"
        document = json.loads(canonical.read_bytes())
        self.assertEqual(document["schema"], "contextoctopus.instance-config/1")
        self.assertEqual(document["environment"]["OC_EMBEDDING_API_KEY"], self.secret)
        self.assertEqual(document["environment"]["OC_OFFICIAL_HOME_ORIGIN"], self.official)
        self.assertEqual(document["environment"]["OC_PRIVATE_PUBLIC_ORIGIN"], "http://127.0.0.1:8787")
        self.assertFalse(any("configuration-" in str(p) for p in instance_root.parent.rglob("instance.json")))
        if os.name == "nt":
            self.assertIn((canonical, 0o600), self.chmods)
        else:
            self.assertEqual(stat.S_IMODE(canonical.stat().st_mode), 0o600)
            self.assertEqual(stat.S_IMODE(canonical.parent.stat().st_mode), 0o700)


class WizardConfigTests(WizardFixture, unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix=".oc-wizard-tests-", dir=ROOT)
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.configure(self.root)
        self.state = self.root / "product"
        self.effects = runtime.Effects(client_root=self.root / "client", http=self.home_http)
        self.effects.local_status = self.local_status
        self.effects.begin_owner = lambda root: False
        self.effects.owner_continuation = lambda root, endpoint: None
        self.stack.enter_context(mock.patch("shutil.which", side_effect=self.which))
        self.stack.enter_context(mock.patch.object(runtime.sys, "platform", "darwin"))

    def call(self, **inputs):
        return runtime.dispatch({"action": "create", "input": {"confirmed": True,
            "releaseUrl": "https://releases.contextoctopus.com/personal.tar", **inputs},
            "stateRoot": str(self.state)}, self.effects)

    def test_fresh_darwin_wizard_uses_existing_canonical_writer_without_json_input(self):
        response = self.call(modelProvider=self.model, officialHome=self.official)
        self.assert_private_result(response, self.state, self.state / "instance")
        self.assertEqual(len(self.installs), 1)
        self.assertEqual(len(self.home_requests), 1)
        self.assertGreaterEqual(self.config_writer.call_count, 2)
        self.assertNotIn(self.secret, repr(self.acquisition.call_args))
        archive = self.root / "bridge.pyz"
        with tempfile.TemporaryDirectory(prefix=".oc-wizard-private-input-", dir=ROOT / "deployment") as sensitive:
            runtime._write_json(Path(sensitive) / "instance.json", {
                "schema": "contextoctopus.instance-config/1",
                "environment": {"OC_EMBEDDING_API_KEY": self.secret},
            })
            build(archive)
        self.assertNotIn(self.secret.encode(), archive.read_bytes())

    def test_linux_wizard_keeps_the_existing_direct_install_route(self):
        with mock.patch.object(runtime.sys, "platform", "linux"), \
             mock.patch.object(self.effects, "_wsl_rpc", side_effect=AssertionError("Linux must not use WSL")):
            response = self.call(modelProvider=self.model, officialHome=self.official)
        self.assert_private_result(response, self.state, self.state / "instance")
        self.assertEqual(len(self.installs), 1)

    def test_invalid_models_never_disclose_keys_or_write_private_config(self):
        invalid = [
            {"provider": "other"}, {"endpoint": "http://public.example.test/v1"},
            {"endpoint": "https://user:password@embedding.example.test/v1"},
            {"endpoint": "https://embedding.example.test/v1?key=hidden"},
            {"api_key": ""}, {"api_key": "  "}, {"api_key": self.secret + "\n"},
            {"model": ""}, {"model": "  "}, {"dimension": 0}, {"dimension": 65537},
            {"dimension": True}, {"dimension": 1.5}, {"dimension": "一千"},
            {"unknown": "value"},
        ]
        for changed in invalid:
            response = self.call(modelProvider={**self.model, **changed}, officialHome=self.official)
            self.assertFalse(response["ok"], response)
            self.assertEqual(response["error"]["code"], "model_provider_invalid")
            self.assertNotIn(self.secret, json.dumps(response))
        self.assertFalse((self.state / "state.json").exists())
        self.assertFalse((self.state / "instance").exists())
        self.assertEqual(self.config_writer.call_count, 0)
        self.assertEqual(self.home_requests, [])

    def test_advanced_config_and_model_are_mutually_exclusive(self):
        for field in ("configFile", "configPath"):
            result = self.call(modelProvider=self.model, officialHome=self.official,
                               **{field: str(self.root / "advanced.json")})
            self.assertEqual(result["error"]["code"], "configuration_conflict")
            self.assertNotIn(self.secret, json.dumps(result))
        self.assertEqual(self.config_writer.call_count, 0)

    def test_official_home_required_and_validated_without_guesses(self):
        self.assertEqual(self.call(modelProvider=self.model)["error"]["code"], "official_home_required")
        for origin in ("http://home.example.test", "https://user:pass@home.example.test", "https://home.example.test/path"):
            result = self.call(modelProvider=self.model, officialHome=origin)
            self.assertEqual(result["error"]["code"], "official_home_invalid")
        self.assertEqual(self.home_requests, [])

    def test_untrusted_home_key_cannot_generate_configuration(self):
        self.home_document["keys"][0]["key_id"] = "0" * 24
        response = self.call(modelProvider=self.model, officialHome=self.official)
        self.assertEqual(response["error"]["code"], "official_home_unavailable")
        self.assertEqual(self.config_writer.call_count, 0)
        self.assertEqual(self.installs, [])
        self.assertNotIn(self.secret, json.dumps(response))

    def test_metadata_can_supply_public_home_but_never_model_defaults(self):
        bundle = self.root / "bundle"
        bundle.mkdir()
        (bundle / "personal-release.json").write_text(json.dumps({
            "officialHome": self.official, "modelProvider": self.model,
        }))
        with mock.patch.object(runtime.sys, "frozen", True, create=True), mock.patch.object(runtime.sys, "executable", str(bundle / "oc-runtime")):
            values = runtime.Effects._release_inputs({})
            self.assertEqual(values, {"officialHome": self.official})
            response = self.call(modelProvider=self.model)
        self.assert_private_result(response, self.state, self.state / "instance")

    def test_real_darwin_doctor_uses_local_os_gate_and_preserves_owned_mount_contract(self):
        from deployment.model import build_plan
        from deployment.executor import InstallError, validate_compose_model
        from deployment.compose import command_prefix
        from deployment.config import runtime_owned_environment
        from deployment.docker_environment import local_docker_environment
        root = self.state / "darwin-instance"
        plan = build_plan("local", root)
        commands = []
        def runner(command):
            commands.append(tuple(command))
            output = ("29.1.2" if "version" in command and "compose" not in command
                      else "2.30.0" if "version" in command else "[]")
            return subprocess.CompletedProcess(command, 0, output, "")
        with mock.patch("deployment.doctor.platform.system", return_value="Darwin"), \
             mock.patch("deployment.doctor.platform.machine", return_value="arm64"), \
             mock.patch("deployment.doctor._memory_bytes", return_value=16 * 1024**3), \
             mock.patch("deployment.doctor.os.cpu_count", return_value=8), \
             mock.patch("deployment.doctor.shutil.disk_usage", return_value=types.SimpleNamespace(free=80 * 1024**3)):
            report = self.original_doctor(plan, runner=runner, port_checker=lambda host, port: True, release_available=True)
            self.assertTrue(report["host_ready"], report)
            os_check = next(row for row in report["checks"] if row["id"] == "operating-system")
            self.assertEqual(os_check["observed"], "darwin")
            self.assertEqual(os_check["status"], "pass")
            cloud = self.original_doctor(build_plan("existing-server", root),
                                         runner=runner, port_checker=lambda host, port: True, release_available=True)
            self.assertIn("operating-system", cloud["failures"])
        image = "ghcr.io/example/fixture@sha256:" + "a" * 64
        release = types.SimpleNamespace(root=self.root / "release", compose_path=self.root / "release" / "compose.yaml",
                                        images=({"reference": image},))
        spec = {"services": {"oc-app": {"image": image, "user": "501:20",
            "volumes": [{"type": "bind", "source": str(root / "config"), "target": "/var/lib/contextoctopus/config"},
                        {"type": "bind", "source": str(root / "data" / "oc"), "target": "/var/lib/contextoctopus/storage"}],
            "ports": [{"host_ip": "127.0.0.1", "published": "8787", "target": 8932, "protocol": "tcp"}]}}}
        self.assertTrue(validate_compose_model(spec, release, plan)["ok"])
        escaped = copy.deepcopy(spec)
        escaped["services"]["oc-app"]["volumes"][0]["source"] = str(self.root / "unowned")
        with self.assertRaises(InstallError):
            validate_compose_model(escaped, release, plan)
        prefix = command_prefix(self.tool, root, release)
        self.assertIn(str(root / "config" / "runtime.env"), prefix)
        self.assertIn("--project-name", prefix)
        self.assertNotIn(self.secret, " ".join(prefix))
        with mock.patch("os.geteuid", create=True, return_value=501), mock.patch("os.getegid", create=True, return_value=20):
            owned = runtime_owned_environment(root, instance_id="a" * 32, instance_key_thumbprint="b" * 64)
        self.assertEqual((owned["CONTEXTOCTOPUS_RUNTIME_UID"], owned["CONTEXTOCTOPUS_RUNTIME_GID"]), ("501", "20"))
        with mock.patch.dict(os.environ, {"DOCKER_HOST": "ssh://not-local", "DOCKER_CONTEXT": "not-local",
                                         "MODEL_SENTINEL": self.secret}):
            clean = local_docker_environment()
        self.assertNotIn("DOCKER_HOST", clean)
        self.assertNotIn("DOCKER_CONTEXT", clean)
        self.assertNotIn(self.secret, json.dumps(clean))

    def test_darwin_finder_path_discovers_existing_docker_desktop_without_global_install(self):
        desired = Path("/Applications/Docker.app/Contents/Resources/bin/docker")
        original_is_file = Path.is_file
        with mock.patch("shutil.which", return_value=None), \
             mock.patch.object(Path, "is_file", lambda path: path == desired or original_is_file(path)), \
             mock.patch("os.access", return_value=True), \
             mock.patch.dict(os.environ, {"PATH": "minimal-finder-path"}):
            self.assertEqual(runtime.Effects._docker_path(), str(desired))
            self.assertEqual(os.environ["PATH"].split(os.pathsep)[0], str(desired.parent))


class WindowsWizardConfigTests(WizardFixture, unittest.TestCase):
    setUpTransport = bridge_tests.ProductBridgeTests.setUp
    call = bridge_tests.ProductBridgeTests.call

    def setUp(self):
        self.setUpTransport()
        self.configure(self.root)
        self.worker = runtime.Effects(client_root=self.root / "worker-client", http=self.home_http)
        self.worker.local_status = self.local_status
        self.worker.begin_owner = lambda root: False
        self.worker.owner_continuation = lambda root, endpoint: None
        self.frames, self.docker_commands = [], []
        original = self.client.run
        def container_runner(command, cwd=None, **options):
            if command[:1] != ["/bin/bash"] or "--product-bridge" not in command:
                return original(command, cwd, **options)
            self.docker_commands.append(command)
            if "--product-observe" not in command and "--product-existing" not in command:
                self.assertIn("--product-workdir", command)
            self.assertNotIn(self.secret, " ".join(command))
            self.frames.append(json.loads(options["input_bytes"]))
            output = io.StringIO()
            with mock.patch.object(runtime.sys, "platform", "linux"), mock.patch.object(runtime.sys, "frozen", False, create=True), mock.patch("shutil.which", side_effect=self.which):
                code = product_rpc.main(["--deployment-worker"], effects=self.worker,
                                        stdin=io.BytesIO(options["input_bytes"]), stdout=output)
            self.assertNotIn(self.secret, output.getvalue())
            return subprocess.CompletedProcess(command, code, output.getvalue(), "")
        self.client.run = container_runner
        image = "ghcr.io/cartershi01/contextoctopus-personal-installer@sha256:" + "d" * 64
        (self.bundle / "personal-release.json").write_text(json.dumps({
            "releaseUrl": "https://releases.contextoctopus.com/personal.tar",
            "installerImage": image, "installerVersion": "1.2.3", "officialHome": self.official,
        }))

    def test_fresh_windows_wizard_generates_only_inside_approved_container(self):
        with mock.patch.object(runtime.sys, "frozen", True, create=True), mock.patch.object(runtime.sys, "executable", str(self.bundle / "oc-runtime.exe")):
            result = self.call("create", confirmed=True, modelProvider=self.model)
        self.assertTrue(result["ok"], result)
        actual = self.installs[0][0].instance_root
        self.assert_private_result(result, self.state, actual)
        self.assertFalse((self.state / "instance" / "config" / "instance.json").exists())
        self.assertEqual(len(self.home_requests), 1)
        self.assertEqual(len(self.installs), 1)
        self.assertTrue(any("modelProvider" in frame["input"]["values"] for frame in self.frames))
        for frame in self.frames:
            if frame["action"] == "deployment-install":
                root, work = Path(frame["input"]["root"]), Path(frame["input"]["workdir"])
                self.assertNotEqual(root, work)
                self.assertNotIn(root, work.parents)
        self.assertFalse(any(self.home.rglob("input-*/instance.json")))
        self.assertNotIn(self.secret, (self.bundle / "personal-release.json").read_text())
        self.assertNotIn(self.secret.encode(), (self.bundle / "distribution" / "cli" / "oc-product.pyz").read_bytes())


if __name__ == "__main__":
    unittest.main()
