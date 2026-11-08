"""Composition root for the independent Architecture/Brain application."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from contexture import Contexture
from contexture.server import compile_disclosure_application

from .business_roles import OneCreatorBusiness
from .presentation import ARCHITECTURE_PRESENTATION
from .prompts import BrainPrompt
from .roles import OneCreatorSystem
from .validation import validate_architecture

app = Contexture(
    name="one-creator-architecture",
    roots=(OneCreatorSystem, OneCreatorBusiness),
    prompts=(BrainPrompt,),
    presentation=ARCHITECTURE_PRESENTATION,
)


def compile_architecture(
    *,
    repository_root: Path | None = None,
    runtime_manifest: Path | None = None,
    graph_config=None,
    graph_manifest=None,
    graph_contracts=None,
    graph_adapter=None,
    graph_review_instructions: bool = False,
):
    """Compile and validate this dataset without touching Runtime objects."""

    compiled = compile_disclosure_application(app)
    validate_architecture(
        compiled,
        repository_root=repository_root,
        runtime_manifest=runtime_manifest,
    )
    from oc_app.bootstrap.graph_runtime import (
        GraphRuntimeConfig,
        LoweringContracts,
        SeedManifest,
        bootstrap_graph,
    )
    if type(graph_review_instructions) is not bool:
        raise TypeError("Explicit Architecture instruction review switch required")
    if graph_review_instructions and not (
        isinstance(graph_config, GraphRuntimeConfig) and graph_config.mode == "shadow"
        and isinstance(graph_contracts, LoweringContracts) and isinstance(graph_manifest, SeedManifest)
    ):
        raise ValueError("Reviewed Architecture import requires explicit shadow contracts and seed manifest")
    if (isinstance(graph_config, GraphRuntimeConfig) and graph_config.mode == "shadow"
            and isinstance(graph_contracts, LoweringContracts)
            and isinstance(graph_manifest, SeedManifest)):
        from .introspection import managed_node_extensions
        captured = managed_node_extensions(compiled, dict(graph_manifest.node_ids))
        extensions = {identity: dict(value) for identity, value in graph_contracts.node_extensions.items()}
        for identity, metadata in captured.items():
            if "one-creator:node-catalog" in extensions.get(identity, {}):
                raise ValueError("Architecture owns its captured Node Catalog metadata")
            extensions.setdefault(identity, {}).update(metadata)
        reviews = dict(graph_contracts.instruction_reviews)
        if graph_review_instructions:
            from .instruction_reviews import reviewed_instructions
            captured_reviews = reviewed_instructions(compiled, graph_manifest)
            if reviews.keys() & captured_reviews.keys():
                raise ValueError("State one explicit Architecture instruction review authority")
            reviews.update(captured_reviews)
        graph_contracts = replace(graph_contracts, node_extensions=extensions,
                                  instruction_reviews=reviews)
    graph = bootstrap_graph(
        compiled, dataset="architecture", config=graph_config,
        manifest=graph_manifest, contracts=graph_contracts, adapter=graph_adapter,
    )
    return graph.managed if graph.mode == "managed" else compiled


__all__ = ["app", "compile_architecture"]
