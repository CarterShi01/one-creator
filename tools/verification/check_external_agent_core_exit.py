#!/usr/bin/env python3
"""Fail closed when Hermes or its direct dependency closure re-enters OC Core."""
from __future__ import annotations

import ast
import json
from pathlib import Path
import re
import sys


ROOT = Path(__file__).resolve().parents[2]

# These files are executable Core declarations or composition roots. Historical
# prose, negative tests and the external Agent package are intentionally not
# scanned as positive runtime declarations.
ACTIVE_DECLARATIONS = (
    ".env.example",
    "ops/startup-catalog.yaml",
    "ops/environments/core.yaml",
    "ops/compose/stack.yml",
    "oc_app/runtime/compose.yaml",
    "tools/architecture/contracts/system/owners.yaml",
    "oc_app/modules/operations/adapters/declaration_data/core/deployed_units.yaml",
    "oc_app/modules/information/declaration_data/topology.yaml",
    "oc_app/capabilities/schedule/domain.yaml",
    "hands/adapters/agents.json",
    "storage/core/oc-owned-resources.json",
)

ACTIVE_SOURCES = (
    "oc_app/bootstrap/services.py",
    "oc_app/bootstrap/optional_providers.py",
    "oc_app/http_api/application.py",
    "oc_app/http_api/routes.py",
    "oc_app/modules/account/adapters/credentials.py",
    "oc_app/modules/distribution/domain/policies.py",
    "distribution/client/connection.py",
    "distribution/client/state/migrate.py",
    "distribution/cli/oc",
    "ops/deploy/oc.py",
    "ops/observe/doctor.py",
)

RETIRED_NATIVE_SESSION_SOURCES = (
    "cockpit/frontend-core/src/route.ts",
    "cockpit/frontend-core/src/surface.ts",
    "cockpit/web-next/public/sw.js",
    "cockpit/web-next/src/surfaces/knowledge/knowledge-surface.tsx",
    "cockpit/frontend-core/src/surface.ts",
    "cockpit/web-next/surfaces.yaml",
    "cockpit/web-next/surfaces.yaml",
)

RETIRED_DIRECT_BINDING_SOURCES = (
    "oc_app/bootstrap/services.py",
    "oc_app/http_api/application.py",
    "cockpit/panel/src/server.ts",
    "cockpit/web-next/src/query/index.ts",
    "cockpit/web-next/src/surfaces/index.ts",
    "cockpit/web-next/src/app/shell/CockpitNextApplication.tsx",
    "cockpit/web-next/src/surfaces/agent/provider-observation-surface.tsx",
    "cockpit/web-next/src/surfaces/agent/provider-surface.tsx",
    "cockpit/web-next/src/surfaces/knowledge/knowledge-surface.tsx",
    "e2e/coverage-manifest.json",
)

FORBIDDEN_PATHS = (
    "oc_app/modules/assistant",
    "oc_app/http_api/assistant.py",
    "oc_app/modules/speech",
    "oc_app/http_api/speech.py",
    "cockpit/panel/src/speech.ts",
    "cockpit/web-next/src/query/speech.api.ts",
    "cockpit/web-next/src/surfaces/assistant",
    "ops/deploy/provision_notebook.py",
    "ops/deploy/provision_information.py",
    "distribution/targets/hermes.yaml",
    "distribution/apply/hermes_package_applier.py",
    "distribution/cli/oc-hermes-mock",
)

REQUIRED_EXTERNAL_ASSETS = (
    "hermes/README.md",
    "hermes/docs/deployment.md",
    "hermes/mock/.env.example",
    "hermes/operations/startup-catalog.yaml",
    "hermes/operations/deployed_units.yaml",
    "hermes/operations/information-topology.yaml",
    "hermes/architecture/owners.yaml",
    "hermes/client/agent-adapter.json",
    "hermes/providers/n8n/compose.yaml",
    "hermes/instances/information/connectors/langbot/docker-compose.langbot.yml",
    "hermes/instances/information/connectors/rsshub/docker-compose.rsshub.yml",
    "hermes/profiles/ambient-officer.md",
    "hermes/profiles/info-interaction-officer.md",
    "hermes/profiles/notebook-editor.md",
    "hermes/compat/oc_app/http_api/assistant.py.archived",
    "hermes/compat/oc_app/http_api/speech.py.archived",
    "hermes/compat/oc_app/modules/speech/__init__.py.archived",
    "hermes/compat/cockpit/panel/speech.ts.archived",
    "hermes/ui/legacy/web/assistant--speech-controls.ts.txt",
    "hermes/ui/legacy/web/query--speech.api.ts.txt",
    "hermes/compat/team/profiles/ambient_officer.py.archived",
    "hermes/compat/team/profiles/info_interaction_officer.py.archived",
    "hermes/compat/team/profiles/notebook_editor.py.archived",
)

DIRECT_DEPENDENCY_ASSETS = (
    "hermes/providers/n8n/compose.yaml",
    "hermes/instances/information/connectors/langbot/docker-compose.langbot.yml",
    "hermes/instances/information/connectors/rsshub/docker-compose.rsshub.yml",
)

DEDICATED = re.compile(
    r"(?i)(?:\bhermes\b|hermes[-_/]|provider\.hermes|OC_[A-Z0-9_]*HERMES|HERMES_[A-Z0-9_]+|"
    r"OC_(?:TEAM|CRON|NOTEBOOK|INFORMATION)_TOKEN|"
    r"team/(?:notebook-editor|info-interaction-officer|ambient-officer)|"
    r"\bn8n\b|\blangbot\b|\brsshub(?:-poller)?\b)"
)

RETIRED_NATIVE_SESSION = re.compile(r"\b(?:assistant_session|notebook_session)\b|notebook=agent")
RETIRED_DIRECT_BINDING = re.compile(
    r"(?:oc_app\.modules\.speech|SpeechHttpApplication|relaySpeech|"
    r"OC_SPEECH_[A-Z0-9_]+|/api/speech|/v1/speech|"
    r"src/surfaces/assistant|M7AssistantSurface|assistantHref|assistant_target)"
)


def _python_imports(path: Path) -> list[str]:
    if path.suffix != ".py":
        return []
    tree = ast.parse(path.read_bytes(), filename=str(path))
    errors: list[str] = []
    for node in ast.walk(tree):
        names: list[str] = []
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            names = [node.module or ""]
        for name in names:
            if name == "hermes" or name.startswith("hermes."):
                errors.append(f"{path.relative_to(ROOT)}:{node.lineno}: imports external Agent package")
    return errors


def main() -> int:
    errors: list[str] = []
    for relative in ACTIVE_DECLARATIONS:
        path = ROOT / relative
        if not path.is_file():
            errors.append(f"missing active Core declaration: {relative}")
            continue
        text = path.read_text(encoding="utf-8")
        match = DEDICATED.search(text)
        if match:
            errors.append(f"{relative}: dedicated Agent declaration {match.group(0)!r}")

    for relative in ACTIVE_SOURCES:
        path = ROOT / relative
        if not path.is_file():
            errors.append(f"missing active Core source: {relative}")
            continue
        text = path.read_text(encoding="utf-8")
        match = DEDICATED.search(text)
        if match:
            errors.append(f"{relative}: dedicated Agent branch {match.group(0)!r}")
        errors.extend(_python_imports(path))

    for relative in RETIRED_NATIVE_SESSION_SOURCES:
        path = ROOT / relative
        if not path.is_file():
            errors.append(f"missing active Cockpit source: {relative}")
            continue
        match = RETIRED_NATIVE_SESSION.search(path.read_text(encoding="utf-8"))
        if match:
            errors.append(f"{relative}: retired Core-native Agent session route {match.group(0)!r}")

    for relative in RETIRED_DIRECT_BINDING_SOURCES:
        path = ROOT / relative
        if not path.is_file():
            errors.append(f"missing active direct-binding source: {relative}")
            continue
        match = RETIRED_DIRECT_BINDING.search(path.read_text(encoding="utf-8"))
        if match:
            errors.append(f"{relative}: retired Hermes direct binding {match.group(0)!r}")

    for relative in FORBIDDEN_PATHS:
        if (ROOT / relative).exists():
            errors.append(f"retired Core path still exists: {relative}")
    for relative in REQUIRED_EXTERNAL_ASSETS:
        if not (ROOT / relative).is_file():
            errors.append(f"external Agent owner asset is missing: {relative}")
    for relative in DIRECT_DEPENDENCY_ASSETS:
        path = ROOT / relative
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8")
        if "HERMES_MOCK_STATE_ROOT" not in text:
            errors.append(f"{relative}: direct dependency lacks independent Hermes state")
        for forbidden in ("OC_STORAGE_ROOT", "one-creator_hermes-net", "container_name:"):
            if forbidden in text:
                errors.append(f"{relative}: direct dependency retains Core binding {forbidden!r}")

    account_permissions = (
        ROOT / "oc_app/modules/account/domain/permissions.py"
    ).read_text(encoding="utf-8")
    authorization_capabilities = (
        ROOT / "oc_app/modules/authorization/domain/capabilities.py"
    ).read_text(encoding="utf-8")
    if 'PermissionDefinition(\n        "assistant.use"' in account_permissions:
        errors.append("Account still advertises the retired Assistant permission")
    if 'CapabilityDefinition("assistant.use"' in authorization_capabilities:
        errors.append("Authorization still advertises the retired Assistant capability")
    if 'RETIRED_PERMISSION_IDS = frozenset({"assistant.use"})' not in account_permissions:
        errors.append("Account lost the legacy Assistant permission no-op migration")
    if 'RETIRED_CAPABILITY_IDS = frozenset({"assistant.use"})' not in authorization_capabilities:
        errors.append("Authorization lost the legacy Assistant capability no-op migration")
    if "Speech can record browser audio" in (ROOT / "cockpit/web-next/README.md").read_text(encoding="utf-8"):
        errors.append("Cockpit README still advertises Core-native Speech")
    if "语音转写、朗读和通知是 Cockpit 的输入输出辅助" in (
        ROOT / "docs/handbook/10-agent-and-automation.md"
    ).read_text(encoding="utf-8"):
        errors.append("product handbook still advertises Core-native Speech")

    manifest = json.loads((ROOT / "deployment/product-source-manifest.json").read_text(encoding="utf-8"))
    if "hermes" not in manifest.get("no_mock_roots", []):
        errors.append("product source manifest no longer excludes the external Agent root")
    required_legacy = {
        "oc_app/modules/assistant/**", "oc_app/http_api/assistant.py",
        "oc_app/modules/speech/**", "oc_app/http_api/speech.py",
    }
    if not required_legacy.issubset(set(manifest.get("legacy_dedicated_names", []))):
        errors.append("product source manifest no longer rejects the retired Assistant facade")

    if errors:
        for error in errors:
            print(f"FAIL {error}")
        return 1
    print(
        "External Agent Core-exit gate: PASS "
        f"({len(ACTIVE_DECLARATIONS)} declarations, {len(ACTIVE_SOURCES)} composition sources, "
        f"{len(REQUIRED_EXTERNAL_ASSETS)} external-owner assets)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
