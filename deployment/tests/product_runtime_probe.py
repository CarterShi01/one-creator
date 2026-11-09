"""Executed as text from an empty directory with only staged product PYTHONPATH."""
import json
import os
from pathlib import Path
import socket
import sys
import tempfile
from unittest.mock import patch

import contexture
from contexture.server import compile_application
from oc_app.bootstrap.services import ApplicationServices

root = Path(contexture.__file__).parents[1]
assert not (root / ".git").exists()
with tempfile.TemporaryDirectory() as temporary, patch.dict(os.environ, {
    "OC_STORAGE_ROOT": temporary,
    "OC_RUNTIME_PROFILE": "personal",
    "OC_RESIDENT_REPORTED_PROVIDERS_JSON": "[]",
}), patch.object(socket.socket, "connect", side_effect=AssertionError("network forbidden")):
    app = ApplicationServices(storage_root=temporary, account_session_secret="offline-fixture-" + "x" * 32)
    assert not app.relational.path.exists()
    assert app.information_api.processor is None
    assert app.resident_api.registrations == ()
    from oc_app.bootstrap.application import app as declaration
    compiled = compile_application(declaration)
    catalog = compiled.catalog(view="model", detail="definition").snapshot().as_json()
    assert catalog["nodes"] and catalog["roots"]
    from oc_app.bootstrap.graph_managed import load_seed_manifest
    seed = load_seed_manifest()
    assert seed.graph_id == "oc.runtime.main" and seed.node_ids
    assert not app.relational.path.exists()
    print("ACTUAL_APPLICATION_AND_READONLY_CATALOG_PASS", catalog["counts"], flush=True)
    for module in ["oc_app.capabilities.team.profiles.info_interaction_officer",
                   "oc_app.capabilities.team.profiles.notebook_editor"]:
        assert not (root / (module.replace(".", "/") + ".py")).exists()
    from oc_app.capabilities.team.profiles.personal_assistant import PersonalAssistant
    from oc_app.capabilities.team.profiles.team_consult import TeamConsult
    assert PersonalAssistant().hand.name == "external-agent"
    assert TeamConsult().hand.name == "external-agent"
    assert not any(n == "hermes" or n.startswith("hermes.") for n in sys.modules)
    print("PROVIDER_NEUTRAL_ROLE_CONTENT_PASS", flush=True)
    # Explicit initialization ONLY in disposable storage, never startup migration.
    app.storage_runtime.initialize()
    from oc_app.bootstrap.owner_import import initialize_empty
    for dataset in ("account", "schedule", "team", "usage"):
        initialize_empty(dataset=dataset, factory=app.relational)
    from oc_app.modules.project.domain.entities import Project
    fixture = Project(slug="minimal", title="Minimal", description="Offline initialization fixture",
                      owner_ref="principal://fixture", revision=1,
                      created_at="2026-11-05T00:00:00Z", updated_at="2026-11-05T00:00:00Z")
    assert app.project_repository.put(fixture, expected_revision=None)
    assert app.project_repository.project("minimal").title == "Minimal"
    import storage.files
    import oc_app.bootstrap.owner_import
    from oc_app.modules.team.providers.discovery import DiscoverySources
    assert {row["id"] for row in DiscoverySources().descriptors()} == {
        "team-curated", "mcp-registry", "github", "npm-registry", "url"}
    print("FOUR_OWNER_AND_MINIMAL_PROJECT_INITIALIZATION_PASS", flush=True)
