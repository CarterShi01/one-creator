"""Read-only local inventory; generated mappings are proposals, NOT seed authority."""

from dataclasses import replace
import hashlib
from inspect import getattr_static
import json
from pathlib import Path
import subprocess

from contexture.core.model import Role, Skill, Tool
from contexture import Channels
from contexture.server.application import compile_application, compile_disclosure_application


def main():
    root = Path(__file__).resolve().parents[2]
    from oc_app.bootstrap.application import app
    from oc_app.architecture.application import app as architecture

    rows = {}
    for dataset, declaration in (("runtime", app), ("architecture", architecture)):
        # Runtime constructors include business services. Structural inventory
        # deliberately substitutes a no-op dependency envelope; no Tool calls.
        # This is NOT a real runtime-bound registry/Host equivalence assertion.
        class NoBusinessServices(Channels):
            pass
        try:
            compiled = (compile_application(replace(declaration, channels=NoBusinessServices))
                        if dataset == "runtime" else compile_disclosure_application(declaration))
            entries = tuple(compiled.index.walk())
            custom = []
            methods = ("compile", "card", "routing_card", "_compile_route", "_compile_inspect",
                       "_compile_active", "members", "branches", "__getattribute__")
            for ref, node in entries:
                base = Role if isinstance(node, Role) else Skill if isinstance(node, Skill) else Tool
                overrides = [m for m in methods if getattr_static(node, m) is not getattr_static(base, m)]
                if overrides:
                    custom.append({"ref": ref, "class": type(node).__module__ + "." + type(node).__name__,
                                   "unsupported_methods": overrides})
            rows[dataset] = {
                "name": compiled.name, "node_count": len(entries),
                "tool_count": sum(isinstance(node, Tool) for _, node in entries),
                "custom_lowering_blockers": custom,
                "literals": [{"ref": ref, "status": "unreviewed", "text": node.instructions}
                             for ref, node in entries if isinstance(node, (Role, Skill))],
                "seed_mapping_proposal_not_authorized": {
                    ref: dataset + "-" + hashlib.sha256(ref.encode()).hexdigest()
                    for ref, _ in entries},
                "runtime_channels": "no-business-services inventory only" if dataset == "runtime" else None,
            }
            if dataset == "architecture":
                from oc_app.bootstrap.graph_runtime import (
                    GraphRuntimeConfig, LoweringContracts, SeedManifest, bootstrap_graph,
                )
                from contexture.core.graph.bindings import AppDependencyContract
                ids = rows[dataset]["seed_mapping_proposal_not_authorized"]
                proposals = SeedManifest(dataset, "oc.architecture.inventory", compiled.name,
                    tuple(ids.items()), tuple("inventory-prompt-" + str(i) for i in range(len(compiled.prompts))))
                try:
                    result = bootstrap_graph(compiled, dataset=dataset,
                        config=GraphRuntimeConfig("shadow"), manifest=proposals,
                        contracts=LoweringContracts(None, {}, AppDependencyContract("inventory", "1"),
                            "compiler-v1", "inventory-only", (), "zh-CN", "sha256:" + "a" * 64))
                    rows[dataset]["shadow_structural_compare"] = "pass"
                    rows[dataset]["definition_digest"] = result.plan.definition_digest
                except Exception as error:
                    rows[dataset]["lowering_blocked"] = {"type": type(error).__name__, "detail": str(error)}
            else:
                rows[dataset]["lowering_blocked"] = (
                    "333 Tools require explicit trusted binding/decoder/validator registry evidence; "
                    "inventory substitutes no-business-services Channels, not real runtime dependencies")
        except Exception as error:
            rows[dataset] = {"inventory_blocked": type(error).__name__, "detail": str(error)}
    source_lock = root / "oc_app/runtime/contexture.source.lock.yaml"
    paths = [root / n for n in ("oc_app/bootstrap/graph_runtime.py", "oc_app/bootstrap/service.py",
                               "oc_app/architecture/application.py", "oc_app/tests/test_graph_bootstrap.py",
                               "oc_app/tests/measure_graph_bootstrap.py")]
    report = {"baseline": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip(),
              "source_lock_sha256": hashlib.sha256(source_lock.read_bytes()).hexdigest(),
              "hashes": {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths},
              "datasets": rows}
    output = root / "output/wp12-inventory.json"
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print(json.dumps({key: {k: v for k, v in row.items() if k not in
                           {"literals", "seed_mapping_proposal_not_authorized"}}
                      for key, row in rows.items()}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()