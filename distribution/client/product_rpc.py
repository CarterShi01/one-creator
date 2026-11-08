"""Structured WSL access to existing OC Client and Host lifecycle authorities."""

from __future__ import annotations

import contextlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import time
import urllib.request
import urllib.error

from desktop import runtime as facade


class DeploymentContainer:
    """The shipped signed-installer launcher, with Linux custody inside WSL."""

    def __init__(self, *, bridge_root, run, home=None):
        self.bridge_root, self.run = bridge_root, run
        self.home = home or Path.home()

    def root_for(self, key):
        import hashlib
        return self.home / ".oc" / "product" / "instances" / hashlib.sha256(key.encode()).hexdigest()[:32]

    def _input_path(self, value):
        if Path(value).is_absolute():
            return value
        converted = self.run(["wslpath", "-a", "-u", value], timeout=10)
        path = converted.stdout.strip()
        if converted.returncode or not path.startswith("/") or any(ord(c) < 32 for c in path):
            facade.fail("invalid_path", "Installer input cannot be safely addressed inside WSL.")
        return path

    def invoke(self, action, inputs):
        from deployment.build_personal_installer import build_personal_installer
        import re
        import secrets
        if "modelProvider" in inputs and inputs.get("config") is not None:
            facade.fail("configuration_conflict", "Choose wizard values or an advanced private configuration, not both.")
        image, version = inputs.get("installerImage"), inputs.get("installerVersion")
        if (not isinstance(image, str) or not re.fullmatch(
                r"oc\.enjoyapier\.cloud/contextoctopus/personal/installer@sha256:[0-9a-f]{64}", image)
                or not isinstance(version, str) or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+(?:-[0-9A-Za-z.-]+)?", version)):
            facade.fail("installer_metadata_required", "Approved digest-pinned installer image and version are required in Personal release metadata.")
        key = inputs.get("key")
        if not isinstance(key, str) or not key or len(key) > 4096:
            facade.fail("invalid_path", "A product-owned instance custody key is required.")
        root = self.root_for(key)
        facade.absolute_path(str(root), "WSL instance")
        parent = root.parent
        observe = action in {"deployment-doctor", "deployment-status", "deployment-owner"}
        existing = action in {"deployment-control", "deployment-owner-start"}
        if not observe and not existing:
            parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        launcher_parent = self.bridge_root if observe or existing else parent
        launcher = launcher_parent / (".installer-" + secrets.token_hex(8))
        build_personal_installer(launcher, version=version, image=image)
        values = {k: v for k, v in inputs.get("values", {}).items()
                  if k in {"releaseUrl", "releaseArchive", "releaseDir"}}
        if "modelProvider" in inputs:
            values.update(modelProvider=inputs["modelProvider"], officialHome=inputs.get("officialHome"))
        command = ["/bin/bash", str(launcher), "product-rpc", "--instance-root", str(root),
                   "--product-bridge", str(self.bridge_root / "bridge_main.py")]
        if observe:
            command.append("--product-observe")
        elif existing:
            command.append("--product-existing")
        for field in ("releaseArchive", "releaseDir"):
            if field in values:
                values[field] = self._input_path(values[field])
                command.extend(["--release-archive" if field == "releaseArchive" else "--release-dir", values[field]])
        config = inputs.get("config")
        config_path = None
        if config is not None:
            config_path = parent / ("input-" + root.name) / "instance.json"
            facade._write_json(config_path, config)
            values["configPath"] = str(config_path)
            command.extend(["--config", str(config_path)])
        payload = {"action": action, "input": {
            "root": str(root), "values": values, "instanceId": inputs.get("instanceId"),
            "start": inputs.get("start"), "endpoint": inputs.get("endpoint"),
        }}
        if action in {"deployment-prepare", "deployment-install"}:
            workdir = parent / ("work-" + root.name)
            command.extend(["--product-workdir", str(workdir)])
            payload["input"]["workdir"] = str(workdir)
        try:
            completed = self.run(command, timeout=850, input_bytes=json.dumps(payload).encode())
        finally:
            launcher.unlink(missing_ok=True)
            if config_path is not None:
                config_path.unlink(missing_ok=True)
                try:
                    config_path.parent.rmdir()
                except OSError:
                    pass
        if not completed.stdout.strip():
            facade.fail("installer_runtime_unavailable", "The approved signed-installer container could not run; check the WSL local Docker socket, Compose plugin and approved image availability.")
        document = facade._json(completed.stdout.encode())
        if not isinstance(document, dict) or type(document.get("ok")) is not bool:
            facade.fail("invalid_response", "The signed installer returned an invalid structured result.")
        if not document["ok"]:
            error = document.get("error", {})
            facade.fail(error.get("code", "deployment_failed"),
                        error.get("message", "The existing signed installation failed."))
        if completed.returncode or not isinstance(document.get("result"), dict):
            facade.fail("deployment_failed", "The signed installer did not confirm operation completion.")
        return document["result"]


def deployment_worker(request, *, effects=None):
    effects = effects or facade.Effects()
    if not isinstance(request, dict) or set(request) != {"action", "input"}:
        facade.fail("invalid_request", "Expected one signed-installer worker request.")
    inputs, action = request["input"], request["action"]
    allowed = {"deployment-prepare", "deployment-doctor", "deployment-install", "deployment-status",
               "deployment-control", "deployment-owner", "deployment-owner-start"}
    if not isinstance(action, str) or action not in allowed:
        facade.fail("unknown_action", "Unknown signed-installer operation.")
    if not isinstance(inputs, dict) or set(inputs) - {"root", "values", "instanceId", "start", "endpoint", "workdir"}:
        facade.fail("invalid_input", "Unsupported signed-installer fields.")
    root = facade.absolute_path(inputs.get("root"), "WSL instance")
    values = inputs.get("values") or {}
    if not isinstance(values, dict):
        facade.fail("invalid_input", "Installer values must be an object.")
    if action == "deployment-prepare":
        effects.prepare_create(root, values)
        return {"prepared": True}
    if action == "deployment-doctor":
        return effects.doctor(root, {})
    if action == "deployment-install":
        import re
        if not isinstance(inputs.get("instanceId"), str) or not re.fullmatch(r"[a-f0-9]{32}", inputs["instanceId"]):
            facade.fail("invalid_input", "Installer operation requires its reserved instance identity.")
        prepared = effects.prepare_create(root, values)
        workdir = facade.absolute_path(inputs.get("workdir"), "Installer workspace")
        if workdir == root or root in workdir.parents:
            facade.fail("invalid_path", "Installer workspace must not populate an uninstalled instance root.")
        effects.install(root, inputs["instanceId"], prepared, workdir / "acquisition")
        return effects.local_status(root)
    if action == "deployment-status":
        return {**effects.local_status(root), "exists": root.exists()}
    if action == "deployment-control":
        if type(inputs.get("start")) is not bool:
            facade.fail("invalid_input", "Service control requires an explicit boolean.")
        effects.local_control(root, inputs["start"])
        return effects.local_status(root)
    if action == "deployment-owner":
        return {"authorization": effects.owner_continuation(root, facade.endpoint_origin(inputs["endpoint"]))}
    if action == "deployment-owner-start":
        return {"ready": effects.begin_owner(root)}
    facade.fail("unknown_action", "Unknown signed-installer operation.")


class ProductEffects(facade.Effects):
    def __init__(self, *, bridge_root: Path, **kwargs):
        super().__init__(**kwargs)
        self.bridge_root = bridge_root

    def connect_agent(self, endpoint, agent):
        from distribution.client import mcp_registration
        from distribution.client.state.layout import ClientLayout
        command = sys.executable
        arguments = ["-B", str(self.bridge_root / "bridge_main.py"), "--mcp-proxy"]
        previous_transport = None
        contract = self.client_root / "mcp-registration.json"
        if contract.exists():
            saved = facade._json(facade._private_read(contract))
            old = saved.get("transport", {}) if isinstance(saved, dict) else {}
            installed = str(Path.home() / ".local" / "bin" / "oc")
            if old.get("command") == installed and old.get("args") == ["mcp", "proxy", "--hand", "mcp"] and Path(installed).is_file():
                command, arguments = installed, old["args"]
            elif old.get("command") == sys.executable and isinstance(old.get("args"), list) and len(old["args"]) == 3:
                import re
                old_args = old["args"]
                if old_args[0] == "-B" and old_args[2] == "--mcp-proxy" and isinstance(old_args[1], str):
                    old_entry = facade.absolute_path(old_args[1], "Owned MCP bridge")
                    try:
                        relative = old_entry.relative_to(Path.home() / ".oc" / "product" / "bridges")
                    except ValueError:
                        relative = None
                    if relative is not None and len(relative.parts) == 2 and re.fullmatch(r"[a-f0-9]{64}", relative.parts[0]) and relative.parts[1] == "bridge_main.py" and old_entry.is_file():
                        previous_transport = old
        with self._client_transport(mcp_registration, endpoint):
            declaration = mcp_registration.register(
                layout=ClientLayout(self.client_root), command=command, arguments=arguments,
                previous_transport=previous_transport,
            )
        return {"agent": agent, "hand": "mcp", "registration": declaration,
                "registrationState": "host-action-required", "sessionsOwned": False,
                **self.execution_metadata(endpoint)}

    def _runtime_wheel(self, endpoint):
        """Use the existing authenticated component/digest/applier contract."""
        registry = self._registry()
        token = registry.token("client-device", allow_legacy=False, allow_environment=False)
        status, manifest = self.http(endpoint, "/bundle/omnigent-runtime/manifest", token=token)
        if (status != 200 or not isinstance(manifest, dict)
                or manifest.get("schema") != "oc.component-release/1"
                or manifest.get("component") != "omnigent-runtime"):
            facade.fail("runtime_release_unavailable", "OC did not supply the locked execution runtime manifest.")
        expected = manifest.get("tar_digest")
        import hashlib
        import re
        if not isinstance(expected, str) or not re.fullmatch(r"sha256:[0-9a-f]{64}", expected):
            facade.fail("runtime_release_invalid", "Execution runtime manifest digest is invalid.")
        parent = self.client_root / "components" / "omnigent-runtime-acquisition"
        parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        package = parent / (expected[7:] + ".tar.gz")
        if not package.exists():
            request = urllib.request.Request(endpoint + "/bundle/omnigent-runtime",
                                             headers={"Authorization": "Bearer " + token})
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), facade._NoRedirect())
            deadline, content = time.monotonic() + 60, bytearray()
            try:
                with opener.open(request, timeout=4) as response:
                    while True:
                        if time.monotonic() > deadline:
                            facade.fail("runtime_release_unavailable", "Execution runtime acquisition timed out before Host activation.")
                        block = response.read1(65536)
                        if not block:
                            break
                        content.extend(block)
                        if len(content) > 32 * 1024 * 1024:
                            facade.fail("runtime_release_invalid", "Execution runtime archive exceeded its size limit.")
            except (OSError, urllib.error.URLError):
                facade.fail("runtime_release_unavailable", "The existing authenticated execution component could not be acquired; no Host was activated.")
            if "sha256:" + hashlib.sha256(content).hexdigest() != expected:
                facade.fail("runtime_release_invalid", "Execution runtime archive digest did not match its manifest.")
            facade._private_write(package, bytes(content))
        if "sha256:" + hashlib.sha256(facade._private_read(package, 32 * 1024 * 1024)).hexdigest() != expected:
            facade.fail("runtime_release_invalid", "Cached execution runtime archive was modified.")
        unpacked = parent / expected[7:]
        if not unpacked.exists():
            unpacked.mkdir(mode=0o700)
            with tarfile.open(package) as archive:
                members = archive.getmembers()
                if len(members) > 128 or sum(m.size for m in members) > 32 * 1024 * 1024:
                    facade.fail("runtime_release_invalid", "Execution runtime expansion exceeded its limit.")
                for member in members:
                    relative = Path(member.name)
                    if (relative.is_absolute() or ".." in relative.parts or "\\" in member.name
                            or not member.isfile()):
                        facade.fail("runtime_release_invalid", "Execution runtime contains an unsupported archive member.")
                    target = unpacked / relative
                    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                    source = archive.extractfile(member)
                    if source is None:
                        facade.fail("runtime_release_invalid", "Execution runtime archive member is unreadable.")
                    facade._private_write(target, source.read(32 * 1024 * 1024 + 1))
        from distribution.package.managed_unit_release import APPLIER
        if (unpacked / "apply.py").read_bytes() != APPLIER.encode():
            facade.fail("runtime_release_invalid", "Execution runtime applier differs from the existing owned lifecycle.")
        package_metadata = facade._json(facade._private_read(unpacked / "package.json"))
        records = package_metadata.get("files") if isinstance(package_metadata, dict) else None
        if (package_metadata.get("schema") != "oc.component-package/1"
                or package_metadata.get("component") != "omnigent-runtime"
                or package_metadata.get("release_digest") != manifest.get("version")
                or package_metadata.get("config_template") is not None
                or not isinstance(records, list) or len(records) != 2):
            facade.fail("runtime_release_invalid", "Execution package metadata did not match the existing component contract.")
        for row in records:
            relative = row.get("path") if isinstance(row, dict) else None
            if (not isinstance(relative, str) or Path(relative).name != relative
                    or not (relative == "release.json" or re.fullmatch(r"omnigent-[A-Za-z0-9._+-]+\.whl", relative))
                    or "sha256:" + hashlib.sha256((unpacked / "payload" / relative).read_bytes()).hexdigest() != row.get("digest")):
                facade.fail("runtime_release_invalid", "Execution component payload failed its owned-file digest contract.")
        root = self.client_root / "components" / "omnigent-runtime"
        state = self.client_root / "installations" / "omnigent-runtime" / "user.json"
        result = self.run([sys.executable, "-B", str(unpacked / "apply.py"),
                           "--root", str(root), "--state", str(state), "--config", str(root / "release.json")],
                          timeout=60)
        if result.returncode:
            facade.fail("runtime_install_failed", "The existing owned execution component applier failed.")
        wheels = list(root.glob("omnigent-*.whl"))
        if len(wheels) != 1:
            facade.fail("runtime_release_invalid", "The locked execution component must contain exactly one wheel.")
        return str(wheels[0])

    def _host(self, activation_observer=None):
        from distribution.client.omnigent_host import HostLifecycle, link_runtime_host
        from distribution.client.agent_mcp_environment import resolve
        def run(command, **kwargs):
            cwd = kwargs.pop("cwd", None)
            check = kwargs.pop("check", False)
            result = self.run(command, cwd, timeout=180)
            if check and result.returncode:
                raise subprocess.CalledProcessError(result.returncode, command)
            return result
        def transport(request, timeout):
            from urllib.parse import urlsplit
            registry = self._registry()
            endpoint = registry.endpoint(allow_environment=False)
            parsed = urlsplit(request.full_url)
            if facade.endpoint_origin(f"{parsed.scheme}://{parsed.netloc}") != endpoint or parsed.path != "/v1/hands/host-links":
                facade.fail("brain_conflict", "Host linking cannot change the confirmed Client authority.")
            status, value = self.http(endpoint, parsed.path, method="POST",
                                      body=facade._json(request.data),
                                      token=registry.token("client-device", allow_legacy=False, allow_environment=False))
            return status, json.dumps(value).encode()
        return HostLifecycle(
            state_path=self.client_root / "installations" / "omnigent-host" / "user.json",
            config_path=self.client_root / "components" / "omnigent-host" / "config.json",
            run=run,
            runtime_linker=lambda host, machine: link_runtime_host(host, machine, client_root=self.client_root, transport=transport),
            agent_mcp=lambda: resolve(client_root=self.client_root),
            activation_observer=activation_observer,
        )

    def _oc(self, arguments, *, timeout=60):
        if arguments[:2] == ["omnigent", "connect"]:
            endpoint = self._registry().endpoint(allow_environment=False)
            provider = arguments[arguments.index("--server") + 1]
            machine = arguments[arguments.index("--machine") + 1]
            def activated(selected):
                observed = self.execution_status(selected)
                if observed.get("hostId"):
                    facade._write_json(self.client_root / "installations" / "product-execution" / "receipt.json", {
                        "schema": "oc.product-execution/1", "endpoint": endpoint,
                        "providerUrl": selected, "machineRef": machine, "hostId": observed["hostId"],
                    })
            lifecycle = self._host(activation_observer=activated)
            try:
                lifecycle._require_node()
            except (OSError, RuntimeError, ValueError, subprocess.SubprocessError):
                facade.fail("prerequisite_missing", "The existing execution Host requires an available Node.js 22+ runtime.")
            if lifecycle._binary(required=False) is None and not shutil.which("uv"):
                facade.fail("prerequisite_missing", "The existing locked Host installer requires uv; no substitute provider was installed.")
            wheel = None if lifecycle._binary(required=False) else self._runtime_wheel(endpoint)
            try:
                lifecycle.connect(provider, wheel=wheel, non_interactive=True, machine_ref=machine)
            except (OSError, RuntimeError, ValueError, subprocess.SubprocessError):
                facade.fail("provider_authorization_required", "The existing Host could not verify provider login/activation. Authorize the same account with the provider's supported login flow, then retry.")
            return ""
        if arguments[:2] == ["omnigent", "stop"]:
            self._host().stop(arguments[arguments.index("--server") + 1])
            return ""
        facade.fail("unknown_action", "Unsupported structured Client operation.")


def execute(request, *, effects):
    if not isinstance(request, dict) or set(request) != {"action", "input"}:
        facade.fail("invalid_request", "Expected one structured Client request.")
    action, inputs = request["action"], request["input"]
    if not isinstance(action, str) or not isinstance(inputs, dict):
        facade.fail("invalid_input", "Client input must be an object.")
    if isinstance(action, str) and action.startswith("deployment-"):
        if action not in {"deployment-prepare", "deployment-doctor", "deployment-install", "deployment-status",
                          "deployment-control", "deployment-owner", "deployment-owner-start"}:
            facade.fail("unknown_action", "Unknown signed-installer operation.")
        if set(inputs) - {"key", "installerImage", "installerVersion", "values", "config", "modelProvider",
                          "officialHome", "instanceId", "start", "endpoint"}:
            facade.fail("invalid_input", "Unknown signed-installer controller fields.")
        return DeploymentContainer(bridge_root=effects.bridge_root, run=effects.run).invoke(action, inputs)
    fields = {
        "check": {"endpoint"}, "authorized": {"endpoint"},
        "enroll": {"endpoint", "code"}, "pending": {"endpoint"},
        "register": {"endpoint", "agent"}, "metadata": {"endpoint"},
        "execution-status": {"providerUrl"},
        "prepare-execution": {"endpoint", "providerUrl", "machineRef", "receipt"},
        "set-execution": {"endpoint", "enabled", "providerUrl", "machineRef", "receipt"},
        "disconnect": {"endpoint"},
        "execution-receipt": {"endpoint"},
    }
    if action not in fields or set(inputs) - fields[action]:
        facade.fail("invalid_input", "Unknown structured Client operation or fields.")
    if inputs.get("providerUrl") is not None:
        inputs["providerUrl"] = facade.endpoint_origin(inputs["providerUrl"])
    if action == "set-execution" and type(inputs.get("enabled")) is not bool:
        facade.fail("invalid_input", "Execution activation must be an explicit boolean.")
    if action == "register" and inputs.get("agent") not in {"claude-code", "codex", "mcp"}:
        facade.fail("invalid_agent", "Agent must be claude-code, codex or mcp.")
    if action == "enroll" and inputs.get("code") is not None:
        import re
        if not isinstance(inputs["code"], str) or not re.fullmatch(r"[A-Z2-9]{4}(?:-[A-Z2-9]{4}){2}", inputs["code"]):
            facade.fail("invalid_authorization_code", "Use the browser's one-time device authorization code.")
    endpoint = facade.endpoint_origin(inputs.get("endpoint")) if "endpoint" in inputs else None
    if action == "check":
        effects.check_connection(endpoint)
        return {}
    if action == "authorized":
        return {"authorized": effects.authorized(endpoint)}
    if action == "enroll":
        return {"authorization": effects.enroll(endpoint, inputs.get("code"))}
    if action == "pending":
        return {"authorization": effects.pending_authorization(endpoint)}
    if action == "register":
        return effects.connect_agent(endpoint, inputs["agent"])
    if action == "metadata":
        return effects.execution_metadata(endpoint)
    if action == "execution-status":
        return effects.execution_status(inputs.get("providerUrl"))
    if action == "prepare-execution":
        effects.prepare_execution(endpoint, inputs["providerUrl"], inputs["machineRef"], inputs.get("receipt"))
        return {}
    if action == "set-execution":
        return {"receipt": effects.set_execution(endpoint, inputs["enabled"], provider_url=inputs["providerUrl"],
                                                machine_ref=inputs.get("machineRef"), receipt=inputs.get("receipt"))}
    if action == "disconnect":
        effects.disconnect(endpoint)
        return {}
    if action == "execution-receipt":
        return {"receipt": effects.owned_execution_receipt(endpoint)}
    facade.fail("unknown_action", "Unknown structured Client operation.")


def main(argv=None, *, bridge_root=None, effects=None, stdin=None, stdout=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv == ["--mcp-proxy"]:
        for key in ("OC_TOKEN", "OC_ACCOUNT_TOKEN", "OC_APP_BASE_URL", "OC_CLIENT_HOME",
                    "OC_ARCHITECTURE_BASE_URL", "OC_ARCHITECTURE_TOKEN"):
            os.environ.pop(key, None)
        from distribution.client.mcp_bridge import main as proxy
        return proxy(["--hand", "mcp"])
    output = stdout or sys.stdout
    try:
        if argv and argv != ["--deployment-worker"]:
            facade.fail("invalid_request", "Client RPC accepts only bounded stdin JSON.")
        body = (stdin or sys.stdin.buffer).read(facade.MAX_REQUEST + 1)
        if len(body) > facade.MAX_REQUEST:
            facade.fail("request_too_large", "Client request exceeded its size limit.")
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            if argv == ["--deployment-worker"]:
                result = deployment_worker(facade._json(body), effects=effects)
            else:
                result = execute(facade._json(body), effects=effects or ProductEffects(bridge_root=bridge_root))
        response = {"ok": True, "result": result}
    except Exception as error:
        response = {"ok": False, "error": facade._public_error(error)}
    output.write(json.dumps(response, separators=(",", ":")) + "\n")
    output.flush()
    return 0 if response["ok"] else 1


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[2]
    raise SystemExit(main(bridge_root=root))
