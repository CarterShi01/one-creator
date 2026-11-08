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
import sys

from .graph_managed import ManagedGraphSettings, ManagedOCGraph
from .graph_policy import OCHostPolicy


def compile_service_application():
    """Compile the same Runtime Index the service serves, without opening Channels."""
    from contexture.server.application import compile_application

    from .application import app as oc_application

    from .runtime import OcApplicationRuntime
    from .storage import configure_storage

    catalog, runtime = configure_storage()

    class ConfiguredRuntime(OcApplicationRuntime):
        def __init__(self):
            super().__init__(storage_catalog=catalog, sql_runtime=runtime)

    return compile_application(replace(oc_application, channels=ConfiguredRuntime))


def _graph(compiled, settings) -> ManagedOCGraph:
    def no_request_caller():
        raise PermissionError("offline administration has no request caller")
    return ManagedOCGraph(compiled, settings, OCHostPolicy(no_request_caller),
                          locale=os.environ.get("OC_MCP_LOCALE", "zh-CN"))


def doctor(settings: ManagedGraphSettings) -> dict:
    """Offline integrity check of a stopped store (framework store doctor)."""
    from dataclasses import asdict

    from contexture.server.managed_journal import managed_schema
    from contexture.server.managed_store_ops import StoreOperations

    assert settings.store is not None
    result = StoreOperations(schema=managed_schema()).doctor(settings.store.resolve())
    return {"ok": result.code == "ok", **asdict(result)}


async def run(command: str, settings: ManagedGraphSettings, compiled=None, *,
              bundle_path: str | None = None, base: str = "1") -> dict:
    if command == "doctor":
        return doctor(settings)
    graph = _graph(compiled or compile_service_application(), settings)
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
        if not graph.initialized():
            return {"ok": False, "graph_id": graph.graph_id, "error": "not_seeded"}
        head = graph.head()
        return {"ok": True, "graph_id": graph.graph_id, "revision": head.revision,
                "definition_digest": head.definition_digest, "nodes": len(head.definition.nodes),
                "watermark": graph.journal.watermark}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Managed Runtime graph administration")
    parser.add_argument("command", choices=("seed", "status", "doctor", "export", "promote",
                                             "migration-export", "migrate", "import-expertcompose"))
    parser.add_argument("--bundle", help="promote: bundle file from another instance")
    parser.add_argument("--base", default="1", help="promote: common base revision (default: seed)")
    args = parser.parse_args(argv)
    settings = ManagedGraphSettings.from_env()
    if settings.mode != "managed":
        print(json.dumps({"ok": False, "error": "configure OC_GRAPH_STORE or the Storage Catalog root"}))
        return 2
    result = asyncio.run(run(args.command, settings, bundle_path=args.bundle, base=args.base))
    if args.command in {"export", "migration-export"} and result.get("ok"):
        print(json.dumps(result["bundle"], ensure_ascii=False, sort_keys=True))
        return 0
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
