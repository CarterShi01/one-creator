"""Render independent mock deployment artifacts without invoking Docker."""
from __future__ import annotations
import argparse
import copy
import json
from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parents[1]
ROLES = ("conversation", "cron", "information", "notebook", "team")


def render(root=ROOT):
    services = {}
    for role in ROLES:
        source = yaml.safe_load((root / f"hermes/instances/{role}/compose.yaml").read_text())
        for name, original in source["services"].items():
            if name in {"hermes-provider", "hermes-agent-source-preparer"}:
                continue
            service = copy.deepcopy(original)
            service.pop("container_name", None)
            service.pop("depends_on", None)
            service.pop("build", None)
            service["image"] = "${HERMES_MOCK_" + ("WEBUI" if name == "hermes-webui" else "AGENT") + "_IMAGE:-hermes-mock/" + ("webui" if name == "hermes-webui" else "agent") + ":locked}"
            service["networks"] = ["mock"]
            env = service.get("environment") or {}
            if isinstance(env, list):
                env = dict(item.split("=", 1) for item in env)
            env.update({"OC_APP_BASE_URL": "${HERMES_OC_BASE_URL:?Set public OC base URL}",
                        "OC_MCP_URL": "${HERMES_OC_MCP_URL:?Set public OC MCP URL}",
                        "HERMES_INSTANCE": role,
                        "HERMES_MOCK_ISOLATED_ENV": "1",
                        "HERMES_REPORTED_PROVIDER_ID": "${HERMES_" + role.upper() + "_PROVIDER_ID:?Set registered role provider ID}",
                        "HERMES_IDEA_TOP3_REF": "${HERMES_IDEA_TOP3_REF:-}",
                        "PYTHONPATH": "/opt/hermes:/one-creator", "PYTHONDONTWRITEBYTECODE": "1"})
            if name != "hermes-webui":
                prefix = "OC_" + role.upper()
                env["HERMES_MODEL_API_KEY"] = "${HERMES_MODEL_API_KEY:?Set mock model key}"
                env[prefix + "_MODEL"] = "${HERMES_MODEL:-tc-code}"
                env[prefix + "_MODEL_BASE_URL"] = "${HERMES_MODEL_BASE_URL:?Set external model router URL}"
                env["OC_TOKEN"] = "${HERMES_" + role.upper() + "_OC_TOKEN:?Set ordinary role identity}"
                env.pop("OC_MESSAGE_PRODUCER_TOKEN", None)
                env.pop("OC_MAINTENANCE_KEY", None)
                env["API_SERVER_KEY" if role == "conversation" else prefix + "_HERMES_KEY"] = "${HERMES_" + role.upper() + "_API_KEY:?Set private mock API key}"
                if role != "conversation":
                    env["HERMES_NATIVE_REPORT_STATE"] = "/state/receipts"
                    service["entrypoint"] = ["/opt/hermes/.venv/bin/python"]
                    service["command"] = ["/one-creator/hermes/mock_bootstrap.py", role]
                    service["healthcheck"] = {"test": ["CMD", "/opt/hermes/.venv/bin/python", "-c",
                        "import urllib.request; urllib.request.urlopen('http://127.0.0.1:" +
                        str({"cron": 8645, "team": 8644, "information": 8646, "notebook": 8647}[role]) +
                        "/health/ready', timeout=3).read()"], "interval": "30s", "timeout": "5s", "retries": 3}
                else:
                    # Keep upstream s6 gateway and existing native sessions/config.
                    env["OC_COCKPIT_TOKEN"] = env["OC_TOKEN"]
                    env["HERMES_NATIVE_REPORT_STATE"] = "/reporting"
                service["volumes"] = ["${HERMES_MOCK_STATE_ROOT:?Set independent mock state root}/" + role +
                    (":/home/hermes/.hermes" if role == "conversation" else ":/state"),
                    str(root / "hermes") + ":/one-creator/hermes:ro"]
                if role == "conversation":
                    service["volumes"].append("mock-agent-source:/opt/hermes")
                    service["volumes"].append("${HERMES_MOCK_STATE_ROOT:?Set independent mock state root}/conversation-reporting:/reporting")
                    # One gateway owner only: do not inherit s6 plus launch a
                    # second gateway from the foreground keepalive command.
                    service["entrypoint"] = ["/opt/hermes/.venv/bin/python"]
                    service["user"] = "${UID:-1000}:${GID:-1000}"
                    service["command"] = ["/one-creator/hermes/mock_bootstrap.py", "conversation"]
                    env["HERMES_GATEWAY_BOOTSTRAP_STATE"] = "stopped"
            else:
                service["volumes"] = ["${HERMES_MOCK_STATE_ROOT:?Set independent mock state root}/conversation:/home/hermeswebui/.hermes",
                                      "mock-agent-source:/home/hermeswebui/.hermes/hermes-agent:ro",
                                      str(root / "hermes") + ":/one-creator/hermes:ro",
                                      "${HERMES_MOCK_STATE_ROOT:?Set independent mock state root}/conversation-reporting:/reporting"]
                env["HERMES_NATIVE_REPORT_STATE"] = "/reporting"
                env["HERMES_INSTANCE"] = "conversation"
                env["HERMES_WEBUI_PURE_CHAT_BASE_URL"] = "${HERMES_MODEL_BASE_URL:?Set external model router URL}"
                env["HERMES_WEBUI_PURE_CHAT_API_KEY"] = "${HERMES_MODEL_API_KEY:?Set mock model key}"
                env["HERMES_WEBUI_PASSWORD"] = "${HERMES_WEBUI_PASSWORD:?Set independent upstream WebUI password}"
                env["OC_TOKEN"] = "${HERMES_CONVERSATION_OC_TOKEN:?Set ordinary conversation identity}"
                env["HERMES_MODEL_API_KEY"] = "${HERMES_MODEL_API_KEY:?Set mock model key}"
                env["HERMES_HOME"] = "/home/hermeswebui/.hermes"
                service["depends_on"] = {"hermes-agent": {"condition": "service_healthy"}}
            service["environment"] = env
            services[name] = service
    services["conversation-reporter"] = {
        "image": "${HERMES_MOCK_AGENT_IMAGE:-hermes-mock/agent:locked}", "entrypoint": ["/opt/hermes/.venv/bin/python"],
        "command": ["-m", "hermes.conversation_reporting"], "restart": "unless-stopped",
        "user": "${UID:-1000}:${GID:-1000}", "read_only": True, "cap_drop": ["ALL"],
        "security_opt": ["no-new-privileges:true"], "networks": ["mock"],
        "environment": {"PYTHONPATH": "/one-creator", "PYTHONDONTWRITEBYTECODE": "1",
            "OC_MCP_URL": "${HERMES_OC_MCP_URL:?Set public OC MCP URL}",
            "OC_TOKEN": "${HERMES_CONVERSATION_OC_TOKEN:?Set ordinary conversation identity}",
            "HERMES_REPORTED_PROVIDER_ID": "${HERMES_CONVERSATION_PROVIDER_ID:?Set registered provider ID}",
            "HERMES_CONVERSATION_API_KEY": "${HERMES_CONVERSATION_API_KEY:?Set mock API key}"},
        "volumes": ["${HERMES_MOCK_STATE_ROOT:?Set independent mock state root}/conversation-reporting:/state",
                    str(root / "hermes") + ":/one-creator/hermes:ro"],
    }
    services["mock-facade"] = {
        "image": "${HERMES_MOCK_AGENT_IMAGE:-hermes-mock/agent:locked}",
        "entrypoint": ["/opt/hermes/.venv/bin/python"],
        "command": ["-m", "hermes.mock.facade"], "restart": "unless-stopped",
        "user": "${UID:-1000}:${GID:-1000}", "read_only": True,
        "cap_drop": ["ALL"], "security_opt": ["no-new-privileges:true"],
        "networks": ["mock"], "ports": ["127.0.0.1:${HERMES_MOCK_FACADE_PORT:-8788}:8788"],
        "environment": {"PYTHONPATH": "/one-creator", "PYTHONDONTWRITEBYTECODE": "1",
            "HERMES_MOCK_ORIGIN": "${HERMES_MOCK_ORIGIN:?Set exclusive mock origin}",
            "HERMES_MOCK_PASSWORD": "${HERMES_MOCK_PASSWORD:?Set independent private password}",
            "HERMES_CONVERSATION_API_KEY": "${HERMES_CONVERSATION_API_KEY:?Set native private key}"},
        "volumes": [str(root / "hermes") + ":/one-creator/hermes:ro",
            "${HERMES_MOCK_UI_DIST:?Set absolute dist-mock-hermes path}:/ui:ro"],
    }
    return {"name": "${HERMES_MOCK_PROJECT:-hermes-mock}", "services": services,
            "networks": {"mock": {"driver": "bridge"}}, "volumes": {"mock-agent-source": {}}}


def source_manifest(root=ROOT):
    # Same files/patch hashes and IDs as source_manager: retain core lock discovery
    # for packaging users, but mock commands select only these two sources.
    return [{"id": lock.id, "commit": lock.commit, "key": lock.materialization_key,
             "build_path": str(lock.build_path.relative_to(root))}
            for lock in load_mock_locks(root)]


def load_mock_locks(root=ROOT):
    from ops.source_manager import SourceLock, COMMIT
    declaration = yaml.safe_load((root / "hermes/mock/locks.yaml").read_text())
    locks = []
    for relative in declaration["source_locks"]:
        path = (root / relative).resolve()
        if not path.is_relative_to(root.resolve()):
            raise ValueError("source lock escapes mock source tree")
        payload = yaml.safe_load(path.read_text())
        checkout = (root / payload["checkout"]).resolve()
        patches = tuple((root / patch).resolve() for patch in payload.get("patches", []))
        if (payload.get("schema_version") != 1 or not COMMIT.fullmatch(payload["commit"])
                or not checkout.is_relative_to((root / "vendor").resolve())
                or any(not patch.is_relative_to(root.resolve()) or not patch.is_file() for patch in patches)):
            raise ValueError("invalid mock source lock")
        locks.append(SourceLock(payload["id"], payload["repository"], payload["commit"],
                                checkout, patches, path))
    if {lock.id for lock in locks} != {"hermes-agent", "hermes-webui"} or len(locks) != 2:
        raise ValueError("mock source selection must contain exactly both Hermes sources")
    return locks


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--output", type=Path, default=ROOT / "hermes/mock/compose.yaml")
    args = parser.parse_args()
    output = "# GENERATED by hermes.mock_runtime; do not use core apply.\n" + yaml.safe_dump(render(), sort_keys=False)
    if args.check:
        return 0 if args.output.is_file() and args.output.read_text() == output else 1
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(output)
    print(json.dumps({"compose": str(args.output), "sources": source_manifest()}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())