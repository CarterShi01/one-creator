"""Static release contract for the immutable Personal OC App image."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

import yaml
from jsonschema import exceptions, validators

_REPOSITORY = Path(__file__).resolve().parents[1]
if str(_REPOSITORY) not in sys.path:
    sys.path.insert(0, str(_REPOSITORY))

IMAGE_CONTRACT_SCHEMA = "contextoctopus.personal-image-contract/1"
_BASE = (
    "python:3.12.12-slim-bookworm@"
    "sha256:593bd06efe90efa80dc4eee3948be7c0fde4134606dd40d8dd8dbcade98e669c"
)
_NODE_BASE = (
    "node:24-alpine@"
    "sha256:8a32c8cf649a49915a66e81e7a609223c708d0adabf288ee3f4077d765542f85"
)
_EDGE_BASE = (
    "nginxinc/nginx-unprivileged:1.29.4-alpine@"
    "sha256:a6c4f61f456b85b8fdf7ec7ab28cc3e299440e6fb4a9dea520e5fd8fd440025e"
)
_DOCKER_CLI_BASE = (
    "docker:29.1.2-cli@"
    "sha256:d525718bb067b852a3a33c49485e5f5ac412be1e6e76f7551bdc202d5a889f85"
)
_KANBOARD_IMAGE = (
    "oc.enjoyapier.cloud/contextoctopus/mirror/kanboard@"
    "sha256:e9dc25fa37246a89a9b353b5657222961bd221afa463c32112307bc0385cca29"
)
_POSTGRES_IMAGE = (
    "oc.enjoyapier.cloud/contextoctopus/mirror/postgres@"
    "sha256:aa6cb33cf4c19c765cefcf48d96176258800870a9a1e930ad126200f9d825139"
)
_OMNIGENT_BASE = (
    "oc.enjoyapier.cloud/contextoctopus/mirror/omnigent-server@"
    "sha256:9a964b9eb9c60122faf4f1fbbcd8e4284029978467dd3056871828c5df5e042f"
)
_UV_BASE = (
    "oc.enjoyapier.cloud/contextoctopus/mirror/uv@"
    "sha256:4de5495181a281bc744845b9579acf7b221d6791f99bcc211b9ec13f417c2853"
)
_DIRECT = {
    "anyio": "4.14.2",
    "cryptography": "50.0.0",
    "httpx2": "2.12.0",
    "jsonschema": "4.26.0",
    "jsonschema-rs": "0.60.3",
    "kanboard": "1.1.8",
    "mcp": "2.1.1",
    "mcp-types": "2.1.1",
    "pydantic": "2.13.4",
    "pyyaml": "6.0.3",
    "rfc8785": "0.1.4",
    "rpds-py": "2026.9.1",
    "uvicorn": "0.52.4",
}
_FORBIDDEN_PACKAGES = {
    "omnigent", "prefect", "pywebpush", "skillopt", "skillopt-sleep",
}
_PACKAGE = re.compile(r"^([A-Za-z0-9_.-]+)==([^ \\\n]+)(?: \\\n|$)", re.MULTILINE)
_HASH = re.compile(r"--hash=sha256:[0-9a-f]{64}")


class PersonalImageContractError(ValueError):
    """The Personal image inputs are incomplete or provider-contaminated."""


def _normalized(value: str) -> str:
    return re.sub(r"[-_.]+", "-", value).lower()


def _framework_runtime_dependencies(root: Path) -> set[str]:
    """Names of the vendored Contexture's runtime dependencies (its pyproject).

    The image copies Contexture source instead of installing its wheel, so its
    dependency closure must be locked explicitly; a missing one only fails at
    import time inside the container.
    """
    import tomllib

    pyproject = root / "vendor" / "contexture" / "pyproject.toml"
    if not pyproject.is_file():
        raise PersonalImageContractError(
            "Prepared vendor/contexture is required to verify the framework closure")
    with pyproject.open("rb") as handle:
        declared = tomllib.load(handle)["project"]["dependencies"]
    names = set()
    for requirement in declared:
        match = re.match(r"[A-Za-z0-9_.-]+", requirement)
        if match is None:
            raise PersonalImageContractError("Unreadable Contexture dependency")
        names.add(_normalized(match.group(0)))
    return names


def _requirements(path: Path) -> dict[str, str]:
    text = path.read_text(encoding="utf-8")
    matches = list(_PACKAGE.finditer(text))
    if not matches:
        raise PersonalImageContractError("Personal dependency lock is empty")
    result: dict[str, str] = {}
    for index, match in enumerate(matches):
        name = _normalized(match.group(1))
        if name in result:
            raise PersonalImageContractError("Personal dependency lock has a duplicate")
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        if not _HASH.search(text, match.end(), end):
            raise PersonalImageContractError("Personal dependency is not hash-locked")
        result[name] = match.group(2)
    return result


def validate_personal_image(repository_root: Path) -> dict[str, Any]:
    """Validate immutable inputs without building or contacting a registry."""

    from ops.source_manager import load_locks

    root = repository_root.resolve()
    from deployment.product_sources import select
    # Runtime profile switches do not prove artifact separation.
    product_receipt, product_files = select(root, "oc-app")
    select(root, "installer")
    if any(
        term in name.casefold() or term.encode() in body.lower()
        for name, body in product_files.items()
        for term in ("hermes", "openviking")
    ):
        raise PersonalImageContractError("Personal source payload contains an optional provider")
    graph_seed = "oc_app/runtime/graph-seed.runtime.json"
    if graph_seed not in product_files:
        raise PersonalImageContractError("Personal source payload omits the managed graph seed")
    try:
        seed = json.loads(product_files[graph_seed])
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise PersonalImageContractError("Personal managed graph seed is invalid") from error
    if seed.get("schema") != "oc.graph-seed/1" or not seed.get("node_ids"):
        raise PersonalImageContractError("Personal managed graph seed is incomplete")
    dockerfile = root / "deployment" / "server" / "oc-app.Dockerfile"
    edge_dockerfile = root / "deployment" / "server" / "edge.Dockerfile"
    installer_dockerfile = root / "deployment" / "server" / "installer.Dockerfile"
    omnigent_dockerfile = root / "hands" / "providers" / "omnigent" / "server.Dockerfile"
    automation_dockerfile = root / "automation" / "runtime" / "Dockerfile"
    compose_file = root / "deployment" / "server" / "compose.yaml"
    config_schema_file = root / "deployment" / "server" / "config.schema.json"
    lockfile = root / "deployment" / "server" / "requirements.lock"
    source = dockerfile.read_text(encoding="utf-8")
    if f"ARG PYTHON_IMAGE={_BASE}" not in source:
        raise PersonalImageContractError("Personal Python base is not digest-pinned")
    if source.count("FROM ${PYTHON_IMAGE}") != 3:
        raise PersonalImageContractError("Personal image must use one pinned base authority")
    for required in (
        "--require-hashes", "--only-binary=:all:",
        "ARG PIP_INDEX_URL=https://pypi.org/simple",
        "OC_RUNTIME_PROFILE=personal", "USER 10001:10001",
        "-m 0755 /var/lib/contextoctopus",
        "-m 0700 \\\n      /var/lib/contextoctopus/config",
        'ENTRYPOINT ["python", "-m", "oc_app.hosts.service.main"]',
    ):
        if required not in source:
            raise PersonalImageContractError("Personal image contract is incomplete")
    lowered = source.lower()
    for forbidden in (
        "copy hermes", "copy vendor/omnigent", "copy vendor/contexture",
        "prefect==", "skillopt==", "git clone", "apt-get", "curl ",
    ):
        if forbidden in lowered:
            raise PersonalImageContractError("Personal image contains a forbidden source")

    packages = _requirements(lockfile)
    for name, version in _DIRECT.items():
        if packages.get(name) != version:
            raise PersonalImageContractError(
                f"Personal direct dependency is not locked: {name}",
            )
    missing = sorted(_framework_runtime_dependencies(root) - set(packages))
    if missing:
        raise PersonalImageContractError(
            "Contexture runtime dependency is not in the Personal lock: " + ", ".join(missing))
    contaminated = sorted(set(packages) & _FORBIDDEN_PACKAGES)
    if contaminated:
        raise PersonalImageContractError("Personal dependency lock contains an optional provider")

    try:
        config_schema = json.loads(config_schema_file.read_text(encoding="utf-8"))
        validator = validators.validator_for(config_schema)
        validator.check_schema(config_schema)
        user_environment = config_schema["properties"]["environment"]
        required_input = set(user_environment["required"])
        declared_input = set(user_environment["properties"])
    except (
        OSError, UnicodeDecodeError, json.JSONDecodeError, KeyError, TypeError,
        exceptions.SchemaError,
    ) as error:
        raise PersonalImageContractError("Personal configuration schema is invalid") from error
    if required_input != {
        "OC_APP_ALLOWED_HOSTS",
        "OC_COOKIE_SECURE",
        "OC_HOME_HANDOFF_VERIFY_PUBLIC_KEY_B64",
        "OC_OMNIGENT_PUBLIC_ORIGIN",
        "OC_OFFICIAL_HOME_ORIGIN",
        "OC_PRIVATE_PUBLIC_ORIGIN",
    } or declared_input & {
        "OC_ACCOUNT_SESSION_SECRET",
        "OC_IDENTITY_ASSERTION_SECRET",
        "OC_KANBOARD_API_TOKEN",
        "OC_OPENVIKING_API_KEY",
    }:
        raise PersonalImageContractError("Personal configuration exposes installer-owned inputs")

    contexture = next(
        (item for item in load_locks("core") if item.id == "contexture"), None,
    )
    if contexture is None:
        raise PersonalImageContractError("Contexture source lock is missing")
    expected_source = str(contexture.build_path.relative_to(repository_root))
    if f"ARG CONTEXTURE_SOURCE={expected_source}" not in source:
        raise PersonalImageContractError("Personal Contexture source is not lock-bound")

    edge_source = edge_dockerfile.read_text(encoding="utf-8")
    installer_source = installer_dockerfile.read_text(encoding="utf-8")
    omnigent_source = omnigent_dockerfile.read_text(encoding="utf-8")
    automation_source = automation_dockerfile.read_text(encoding="utf-8")
    if f"ARG NODE_IMAGE={_NODE_BASE}" not in edge_source \
            or f"ARG EDGE_IMAGE={_EDGE_BASE}" not in edge_source \
            or edge_source.count("FROM --platform=$BUILDPLATFORM ${NODE_IMAGE}") != 2 \
            or "FROM ${NODE_IMAGE}" in edge_source \
            or "FROM ${EDGE_IMAGE} AS runtime" not in edge_source \
            or "VITE_OMNIGENT_SSO_ENABLED=0" not in edge_source \
            or "USER 101:101" not in edge_source \
            or "_oc_desktop" in edge_source \
            or "frontend/client" in edge_source:
        raise PersonalImageContractError("Personal edge image contract is incomplete")
    for required in (
        f"ARG DOCKER_CLI_IMAGE={_DOCKER_CLI_BASE}",
        "ARG OC_APP_IMAGE=contextoctopus-personal-oc-app:local",
        "FROM ${OC_APP_IMAGE} AS runtime",
        "--payload installer --destination /product",
        "COPY --from=product-source /opt/contextoctopus/ /opt/contextoctopus-installer/",
        "COPY --from=product-source /product/ /opt/contextoctopus-installer/",
        "WORKDIR /opt/contextoctopus-installer",
        'ENTRYPOINT ["python", "-B", "/opt/contextoctopus-installer/deployment/contextoctopus.py"]',
        "USER 10001:10001",
    ):
        if required not in installer_source:
            raise PersonalImageContractError("Personal installer image contract is incomplete")
    if any(value in installer_source.lower() for value in (
        "curl ", "wget ", "apt-get", "copy hermes", "copy vendor/omnigent",
    )):
        raise PersonalImageContractError("Personal installer image contains an untrusted bootstrap path")
    if f"FROM {_OMNIGENT_BASE}" not in omnigent_source \
            or "distribution/.gen/releases/omnigent-runtime.tar.gz" not in omnigent_source \
            or "COPY hands/providers/omnigent/oc_server_entrypoint.py /app/oc_server_entrypoint.py" not in omnigent_source \
            or 'CMD ["python", "/app/oc_server_entrypoint.py"]' not in omnigent_source:
        raise PersonalImageContractError("Personal Omnigent image is not source-lock-bound")
    if f"ARG PYTHON_IMAGE={_BASE}" not in automation_source \
            or f"ARG UV_IMAGE={_UV_BASE}" not in automation_source \
            or f"ARG CONTEXTURE_SOURCE={expected_source}/contexture" not in automation_source \
            or "prefect==3.8.3" not in automation_source \
            or "--payload oc-app" not in automation_source \
            or "COPY --from=product-source /product/ /one-creator/" not in automation_source \
            or "COPY vendor/omnigent" in automation_source:
        raise PersonalImageContractError("Personal automation image contract is incomplete")

    try:
        compose = yaml.safe_load(compose_file.read_text(encoding="utf-8"))
        services = compose["services"]
    except (OSError, UnicodeDecodeError, yaml.YAMLError, KeyError, TypeError) as error:
        raise PersonalImageContractError("Personal Compose is unreadable") from error
    if set(services) != {
        "edge", "oc-app", "kanboard", "omnigent-postgres",
        "omnigent-server", "prefect-postgres", "prefect-server",
        "work-automation",
    }:
        raise PersonalImageContractError("Personal Compose service selection is not terminal")
    if services["kanboard"].get("image") != (
        "${CONTEXTOCTOPUS_KANBOARD_IMAGE:?digest-pinned Kanboard image required}"
    ):
        raise PersonalImageContractError("Personal provider image is not release-owned")
    kanboard_volumes = services["kanboard"].get("volumes")
    if kanboard_volumes != [{
        "type": "bind",
        "source": "${CONTEXTOCTOPUS_DATA_ROOT:?owned data root required}/kanboard",
        "target": "/var/www/app/data",
        "bind": {"create_host_path": False},
    }, {
        "type": "tmpfs",
        "target": "/var/www/app/plugins",
        "tmpfs": {"size": 16 * 1024 * 1024, "mode": 0o777},
    }, {
        "type": "tmpfs",
        "target": "/etc/nginx/ssl",
        "tmpfs": {"size": 1024 * 1024, "mode": 0o700},
    }]:
        raise PersonalImageContractError(
            "Personal Kanboard storage must not create anonymous volumes",
        )
    compose_text = compose_file.read_text(encoding="utf-8").lower()
    if any(name in compose_text for name in (
        "hermes", "openviking", "skillopt",
        "network_mode: host", "privileged: true",
    )):
        raise PersonalImageContractError("Personal Compose contains a forbidden provider")
    if services["oc-app"].get("environment", {}).get("OC_CONTENT_PROVIDER") != "local":
        raise PersonalImageContractError("Personal Compose must use the base local content provider")
    ports = [
        port
        for service in services.values()
        for port in service.get("ports", [])
    ]
    if ports != [{
        "target": 8080,
        "published": "8787",
        "host_ip": "127.0.0.1",
        "protocol": "tcp",
    }, {
        "target": 8000,
        "published": "6767",
        "host_ip": "127.0.0.1",
        "protocol": "tcp",
    }]:
        raise PersonalImageContractError("Personal Compose exposes an unexpected port")
    oc_app_environment = services["oc-app"].get("environment", {})
    omnigent_environment = services["omnigent-server"].get("environment", {})
    if oc_app_environment.get("OC_OIDC_PROVIDER_ENABLED") != "1" \
            or not str(oc_app_environment.get("OC_OIDC_ISSUER", "")).endswith("/v1/oidc") \
            or omnigent_environment.get("OMNIGENT_AUTH_PROVIDER") != "oidc" \
            or not str(omnigent_environment.get("OMNIGENT_OIDC_ISSUER", "")).endswith("/v1/oidc") \
            or omnigent_environment.get("OMNIGENT_OIDC_INTERNAL_BASE_URL") != "http://oc-app:8932":
        raise PersonalImageContractError("Personal Workbench must reuse the OC Account through OIDC")
    networks = compose.get("networks") or {}
    if not isinstance(networks, dict) or any(
        not isinstance(spec, dict) or spec.get("external") is True or spec.get("ipam")
        for spec in networks.values()
    ):
        raise PersonalImageContractError(
            "Personal networks must use instance-owned dynamic Docker IPAM",
        )
    if oc_app_environment.get("OC_IDENTITY_PROVIDER") != "home_handoff" \
            or "${OC_PRIVATE_PUBLIC_ORIGIN" not in str(oc_app_environment.get("OC_APP_ALLOWED_ORIGINS", "")):
        raise PersonalImageContractError("Personal OC App must own the private browser session")
    automation_environment = services["work-automation"].get("environment", {})
    if oc_app_environment.get("OC_APP_TOKEN_VERIFIER") != (
        "oc_app.bootstrap.authentication:AutomationTeamTokenVerifier"
    ) or "OC_AUTOMATION_TEAM_TOKEN" not in oc_app_environment \
            or automation_environment.get("OC_AUTOMATION_TEAM_URL") != "http://oc-app:8932" \
            or "OC_AUTOMATION_TEAM_TOKEN" not in automation_environment:
        raise PersonalImageContractError(
            "Personal Automation must read the served managed Team with its bounded workload token",
        )
    return {
        "schema": IMAGE_CONTRACT_SCHEMA,
        "ok": True,
        "base": _BASE,
        "dependency_count": len(packages),
        "direct_dependencies": dict(sorted(_DIRECT.items())),
        "contexture_commit": contexture.commit,
        "contexture_materialization_key": contexture.materialization_key,
        "optional_provider_packages": contaminated,
        "product_source_file_count": len(product_receipt["files"]),
        "runtime_profile": "personal",
        "runtime_services": sorted(services),
        "provider_images": {
            "kanboard": _KANBOARD_IMAGE,
            "postgres": _POSTGRES_IMAGE,
        },
        "user_setup_field_count": len(required_input),
        "web_bases": {"node": _NODE_BASE, "edge": _EDGE_BASE},
        "installer_bases": {"docker_cli": _DOCKER_CLI_BASE},
        "user": "10001:10001",
    }


__all__ = [
    "IMAGE_CONTRACT_SCHEMA", "PersonalImageContractError",
    "validate_personal_image",
]


def main(argv: list[str] | None = None) -> int:
    values = list(sys.argv[1:] if argv is None else argv)
    root = Path(values[0]) if values else _REPOSITORY
    try:
        result = validate_personal_image(root)
    except (OSError, PersonalImageContractError, ValueError) as error:
        print(json.dumps({
            "schema": IMAGE_CONTRACT_SCHEMA,
            "ok": False,
            "error": str(error),
        }, sort_keys=True))
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
