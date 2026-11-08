"""Offline administration of the managed Runtime graph store.

Run with the service stopped (the journal has a single owner)::

    OC_GRAPH_MODE=managed OC_GRAPH_STORE=/srv/oc/graph \\
        python -m oc_app.bootstrap.graph_admin seed      # once, from the reviewed seed
    ... graph_admin status                               # head, nodes, release state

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


async def run(command: str, settings: ManagedGraphSettings, compiled=None) -> dict:
    graph = _graph(compiled or compile_service_application(), settings)
    async with graph.administration():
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
    parser.add_argument("command", choices=("seed", "status"))
    args = parser.parse_args(argv)
    settings = ManagedGraphSettings.from_env()
    if settings.mode != "managed":
        print(json.dumps({"ok": False, "error": "set OC_GRAPH_MODE=managed and OC_GRAPH_STORE"}))
        return 2
    result = asyncio.run(run(args.command, settings))
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
