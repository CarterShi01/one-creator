"""Offline administration of the managed Runtime graph store.

Run with the service stopped (the journal has a single owner)::

    OC_STORAGE_ROOT=/srv/oc \\
        python -m oc_app.bootstrap.graph_admin seed      # once, from the reviewed seed
    ... graph_admin status                               # head, nodes, release state
    ... graph_admin doctor                               # verify chain, receipts, replay
    ... graph_admin export > team.bundle.json            # C3: bundle of the accepted head
    ... graph_admin promote --bundle team.bundle.json [--base 1]   # three-way merge in
    ... graph_admin migration-export > m.json            # old store, before a core change
    ... graph_admin migrate --bundle m.json              # fresh store seeded by the new build
    ... graph_admin compatibility                         # can the accepted head run on this build?
    ... graph_admin upgrade-core --release-id VERSION     # atomic core migration with rollback
    ... graph_admin import-expertcompose --bundle blueprint.json   # decision 1: ExpertCompose as a source

``seed`` acts as the deployment: the reviewed seed manifest and instruction
reviews committed with this build are the approval. It never overwrites an
existing graph.
"""

from __future__ import annotations

import argparse
import asyncio
from dataclasses import replace
import json
import os
from pathlib import Path
import re
import sys

from .graph_managed import ManagedGraphSettings, ManagedOCGraph
from .graph_policy import OCHostPolicy


# These failures mean that the accepted graph is structurally sound but its
# locked core was compiled against an older product build.  Everything else
# remains fail-closed: an update must never relabel arbitrary journal damage as
# a product migration.
CORE_MIGRATION_ERRORS = frozenset({
    "binding_contract_invalid",
    "binding_contract_required",
    "binding_not_found",
    "core_nodes_retired",
    "profile_identity_migration_required",
})
_RELEASE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}\Z")


def _accepted_team_catalog():
    """Build the exact Team catalog the long-running service composes."""
    from oc_app.capabilities.team.declarations import hand_descriptors

    from .graph_team import AcceptedTeamCatalog
    return AcceptedTeamCatalog(hand_descriptors())


def compile_service_application(*, team_catalog=None):
    """Compile the same Runtime Index the service serves, without opening Channels."""
    from contexture.server.application import compile_application

    from .application import app as oc_application

    from .runtime import OcApplicationRuntime
    from .storage import configure_storage

    catalog, runtime = configure_storage()
    team_catalog = team_catalog or _accepted_team_catalog()

    class ConfiguredRuntime(OcApplicationRuntime):
        def __init__(self):
            super().__init__(storage_catalog=catalog, sql_runtime=runtime,
                             team_catalog=team_catalog)

    return compile_application(replace(oc_application, channels=ConfiguredRuntime))


def _graph(compiled, settings, *, team_catalog=None) -> ManagedOCGraph:
    def no_request_caller():
        raise PermissionError("offline administration has no request caller")
    return ManagedOCGraph(compiled, settings, OCHostPolicy(no_request_caller),
                          locale=os.environ.get("OC_MCP_LOCALE", "zh-CN"),
                          team_catalog=team_catalog or _accepted_team_catalog())


def doctor(settings: ManagedGraphSettings) -> dict:
    """Offline integrity check of a stopped store (framework store doctor)."""
    from dataclasses import asdict

    from contexture.server.managed_journal import managed_schema
    from contexture.server.managed_store_ops import StoreOperations

    if settings.store is None:
        raise ValueError("a managed graph store is required")
    result = StoreOperations(schema=managed_schema()).doctor(settings.store.resolve())
    return {"ok": result.code == "ok", **asdict(result)}


def compatibility(graph: ManagedOCGraph) -> dict:
    """Compile the accepted head against this build without publishing it."""
    from contexture.core.graph.errors import GraphError

    if not graph.initialized():
        return {"ok": True, "compatible": True, "initialized": False,
                "graph_id": graph.graph_id, "reason": "not_seeded"}
    head = graph.head()
    # A user Tool copied from a Tool this build retires would migrate into a
    # Tool whose every call fails; refuse and name it (checked before compile,
    # whose binding_not_found would otherwise read as migratable).
    bound = graph.bound_to_retired()
    if bound:
        return {"ok": True, "compatible": False, "initialized": True,
                "migratable": False, "graph_id": graph.graph_id,
                "revision": head.revision, "error": "bound_to_retired",
                "bound_to_retired": bound}
    try:
        graph.provider.compile(head)
    except GraphError as error:
        migratable = error.code in CORE_MIGRATION_ERRORS
        # A retired seeded Tool fails compile (binding_not_found) before the
        # retirement check below; still name what a core upgrade will drop.
        return {"ok": True, "compatible": False, "initialized": True,
                "migratable": migratable,
                "graph_id": graph.graph_id, "revision": head.revision,
                "error": error.code, "bound_to_retired": [],
                **({"core_nodes_retired": graph.retired_core_ids()} if migratable else {})}
    retired = graph.retired_core_ids()
    if retired:
        return {"ok": True, "compatible": False, "initialized": True,
                "migratable": True, "graph_id": graph.graph_id,
                "revision": head.revision, "error": "core_nodes_retired",
                "core_nodes_retired": retired, "bound_to_retired": []}
    return {"ok": True, "compatible": True, "initialized": True,
            "graph_id": graph.graph_id, "revision": head.revision,
            "definition_digest": head.definition_digest, "bound_to_retired": []}


def _unused_sibling(store: Path, label: str, release_id: str) -> Path:
    stem = f"{store.name}.{label}-{release_id}"
    for index in range(1000):
        candidate = store.with_name(stem if index == 0 else f"{stem}.{index}")
        if not candidate.exists() and not candidate.is_symlink():
            return candidate
    raise RuntimeError("no unused graph migration path is available")


async def upgrade_core(settings: ManagedGraphSettings, compiled=None, *,
                       release_id: str) -> dict:
    """Atomically replace an incompatible core while retaining user edits.

    The old journal is closed before it is renamed.  A fresh journal is seeded
    from this build and receives the old seed-to-head delta through the
    governed three-way migration.  Any conflict or exception restores the old
    journal before this command returns.
    """
    if _RELEASE_ID.fullmatch(release_id) is None:
        raise ValueError("a bounded release id is required")
    assert settings.store is not None
    store = settings.store
    if store.is_symlink():
        raise ValueError("the managed graph store cannot be a symbolic link")
    team_catalog = _accepted_team_catalog()
    compiled = compiled or compile_service_application(team_catalog=team_catalog)
    old = _graph(compiled, settings, team_catalog=team_catalog)
    async with old.administration():
        checked = compatibility(old)
        if checked["compatible"]:
            return {**checked, "upgraded": False, "noop": True}
        if not checked.get("migratable"):
            return {**checked, "ok": False, "upgraded": False}
        bundle = old.migration_bundle()

    if not store.is_dir():
        return {"ok": False, "upgraded": False, "error": "graph_store_missing"}
    previous = _unused_sibling(store, "pre", release_id)
    store.rename(previous)
    failure: dict | None = None
    try:
        fresh = _graph(compiled, settings, team_catalog=team_catalog)
        async with fresh.administration():
            if fresh.initialized():
                raise RuntimeError("fresh graph migration store is not empty")
            fresh.seed(reason=f"seed reviewed core for {release_id}")
            migrated = fresh.migrate_from(bundle)
            if not migrated.get("ok"):
                failure = {"ok": False, "upgraded": False,
                           "error": "migration_conflict",
                           "conflicts": migrated.get("conflicts", [])}
            else:
                verified = compatibility(fresh)
                if not verified.get("compatible"):
                    failure = {**verified, "ok": False, "upgraded": False,
                               "error": "migrated_graph_incompatible"}
    except BaseException:
        # Do not strand the instance on a half-created journal, even when an
        # unexpected compiler or filesystem failure escapes for diagnosis.
        if store.exists() or store.is_symlink():
            store.rename(_unused_sibling(store, "failed", release_id))
        previous.rename(store)
        raise
    if failure is not None:
        if store.exists() or store.is_symlink():
            store.rename(_unused_sibling(store, "failed", release_id))
        previous.rename(store)
        return failure
    return {"ok": True, "upgraded": True, "graph_id": old.graph_id,
            "migration": migrated, "previous_store": previous.name}


async def run(command: str, settings: ManagedGraphSettings, compiled=None, *,
              bundle_path: str | None = None, base: str = "1",
              release_id: str | None = None) -> dict:
    if command == "doctor":
        return doctor(settings)
    if command == "upgrade-core":
        if not release_id:
            raise ValueError("upgrade-core requires --release-id")
        return await upgrade_core(settings, compiled, release_id=release_id)
    team_catalog = _accepted_team_catalog()
    graph = _graph(compiled or compile_service_application(team_catalog=team_catalog), settings,
                   team_catalog=team_catalog)
    async with graph.administration():
        if command in {"export", "promote", "migration-export", "migrate", "import-expertcompose"}:
            if not graph.initialized():
                return {"ok": False, "graph_id": graph.graph_id, "error": "not_seeded"}
            if command in {"export", "migration-export"}:
                # Printed, never written here: the operator redirects stdout.
                value = graph.export_bundle() if command == "export" else graph.migration_bundle()
                return {"ok": True, "graph_id": graph.graph_id, "revision": graph.head().revision,
                        "bundle": value}
            if not bundle_path:
                raise ValueError("a bundle file is required")
            with open(bundle_path, encoding="utf-8") as handle:
                value = json.load(handle)
            if command == "migrate":
                return graph.migrate_from(value)
            if command == "import-expertcompose":
                from .graph_expertcompose import import_blueprint
                return import_blueprint(graph, value, source=str(value.get("blueprint_id") or "blueprint"))
            return graph.promote(value, base_revision=base)
        if command == "seed":
            if graph.initialized():
                head = graph.head()
                return {"ok": True, "seeded": False, "graph_id": graph.graph_id, "revision": head.revision}
            state = graph.seed()
            return {"ok": True, "seeded": True, "graph_id": graph.graph_id, "result": str(state)[:200]}
        if command == "compatibility":
            return compatibility(graph)
        if not graph.initialized():
            return {"ok": False, "graph_id": graph.graph_id, "error": "not_seeded"}
        head = graph.head()
        return {"ok": True, "graph_id": graph.graph_id, "revision": head.revision,
                "definition_digest": head.definition_digest, "nodes": len(head.definition.nodes),
                "watermark": graph.journal.watermark}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Managed Runtime graph administration")
    parser.add_argument("command", choices=("seed", "status", "doctor", "export", "promote",
                                             "migration-export", "migrate", "import-expertcompose",
                                             "compatibility", "upgrade-core"))
    parser.add_argument("--bundle", help="promote: bundle file from another instance")
    parser.add_argument("--base", default="1", help="promote: common base revision (default: seed)")
    parser.add_argument("--release-id", help="upgrade-core: bounded product release id")
    args = parser.parse_args(argv)
    settings = ManagedGraphSettings.from_env()
    if settings.mode != "managed":
        print(json.dumps({"ok": False, "error": "configure OC_GRAPH_STORE or the Storage Catalog root"}))
        return 2
    result = asyncio.run(run(args.command, settings, bundle_path=args.bundle, base=args.base,
                             release_id=args.release_id))
    if args.command in {"export", "migration-export"} and result.get("ok"):
        print(json.dumps(result["bundle"], ensure_ascii=False, sort_keys=True))
        return 0
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
