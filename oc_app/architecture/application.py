"""Composition root for the independent Architecture/Brain application."""

from __future__ import annotations

from pathlib import Path

from contexture import Contexture
from contexture.server import compile_disclosure_application

from .business_roles import OneCreatorBusiness
from .prompts import BrainPrompt
from .presentation import ARCHITECTURE_PRESENTATION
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
):
    """Compile and validate this dataset without touching Runtime objects."""

    compiled = compile_disclosure_application(app)
    validate_architecture(
        compiled,
        repository_root=repository_root,
        runtime_manifest=runtime_manifest,
    )
    return compiled


__all__ = ["app", "compile_architecture"]
