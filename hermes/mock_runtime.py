"""Render independent mock deployment artifacts without invoking Docker."""
from __future__ import annotations
import argparse
import copy
import json
from pathlib import Path
import sys
import yaml

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
ROLES = ("conversation", "cron", "information", "notebook", "team")
DIRECT_DEPENDENCIES = ("n8n", "langbot", "langbot_plugin_runtime", "rsshub", "rsshub-poller")


def _environment_map(service):
    environment = service.get("environment") or {}
    if isinstance(environment, list):
        environment = dict(item.split("=", 1) for item in environment)
    return environment


def _direct_dependency_services(root):
    """Re-home Hermes-only connectors in the independent Hermes project."""
    sources = (
        root / "hermes/providers/n8n/compose.yaml",
        root / "hermes/instances/information/connectors/langbot/docker-compose.langbot.yml",
        root / "hermes/instances/information/connectors/rsshub/docker-compose.rsshub.yml",
    )
    services = {}
    for path in sources:
        payload = yaml.safe_load(path.read_text()) or {}
        services.update(copy.deepcopy(payload.get("services") or {}))

    state = "${HERMES_MOCK_STATE_ROOT:?Set independent mock state root}"
    langbot = root / "hermes/instances/information/connectors/langbot"
    rsshub = root / "hermes/instances/information/connectors/rsshub"
    for name, service in services.items():
        service.pop("container_name", None)
        if name != "n8n":
            service.pop("profiles", None)
        service["networks"] = ["mock"]
        environment = _environment_map(service)
        if "OC_INFORMATION_HERMES_URL" in environment:
            environment["OC_INFORMATION_HERMES_URL"] = (
                "${HERMES_INFORMATION_INTERNAL_URL:-http://information-hermes:8646}"
            )
        if "OC_INFORMATION_HERMES_KEY" in environment:
            environment["OC_INFORMATION_HERMES_KEY"] = (
                "${HERMES_INFORMATION_API_KEY:?Set Information Hermes connector key}"
            )
        service["environment"] = environment

    services["n8n"]["volumes"] = [state + "/n8n:/home/node/.n8n"]
    services["langbot"]["volumes"] = [
        state + "/langbot:/app/data",
        str(langbot / "plugins/oc-forward") + ":/app/data/plugins/oc-forward:ro",
    ]
    services["langbot_plugin_runtime"]["volumes"] = [
        state + "/langbot/plugins:/app/data/plugins",
        str(langbot / "plugins/oc-forward") + ":/app/data/plugins/oc-forward:ro",
    ]
    services["rsshub-poller"]["volumes"] = [
        str(rsshub) + ":/app:ro",
        state + "/rsshub-poller:/state",
    ]
    return services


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
                # All migrated state is owned by the single independent
                # runtime account.  Do not retain the old Core role-specific
                # UID variables from the source Compose files: the private
                # Hermes environment deliberately exposes only UID/GID, and a
                # fallback to 1000 makes mode-700 migrated Homes unreadable.
                service["user"] = "${UID:-1000}:${GID:-1000}"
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
                    service["command"] = ["/one-creator/hermes/mock_bootstrap.py", "conversation"]
                    # The migrated Home loads a large native tool inventory on
                    # a cold start.  Keep Compose from declaring the gateway
                    # dead seconds before its first successful health probe.
                    service.setdefault("healthcheck", {})["start_period"] = "120s"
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
                # Upstream initializes its virtualenv in the writable layer on
                # first boot.  A locked cold image can legitimately take more
                # than the old 150-second health window on this host.
                service.setdefault("healthcheck", {})["start_period"] = "300s"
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
    services.update(_direct_dependency_services(root))
    return {"name": "${HERMES_MOCK_PROJECT:-hermes-mock}", "services": services,
            "networks": {"mock": {"driver": "bridge"}},
            "volumes": {"mock-agent-source": {}},
            "secrets": {
                "oc_information_hermes_key": {"environment": "HERMES_INFORMATION_API_KEY"},
                "oc_lark_group": {"environment": "LARK_NOTIFY_CHAT_ID"},
            }}


def source_manifest(root=ROOT):
    # Stable patch identity; source preparation is owned entirely by Hermes.
    return [{"id": lock.id, "commit": lock.commit, "key": lock.materialization_key,
             "build_path": str(lock.build_path.relative_to(root))}
            for lock in load_mock_locks(root)]


def load_mock_locks(root=ROOT):
    from hermes.build.source_manager import load_locks
    return load_locks(Path(root) / "hermes")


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
