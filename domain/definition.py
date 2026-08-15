"""Typed, non-reflectable metadata for one concrete Domain."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Mapping

from .refs import LogicalRef, domain_ref, logical_id


@dataclass(frozen=True)
class TruthSpec:
    kind: str
    owner: str
    paths: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        logical_id(self.owner, label="truth owner")
        object.__setattr__(self, "paths", tuple(self.paths))
        if not self.kind:
            raise ValueError("truth kind is required")


@dataclass(frozen=True)
class OperatorSpec:
    id: str
    summary: str
    operations: tuple[LogicalRef, ...] = ()
    resources: tuple[LogicalRef, ...] = ()
    invocation: str = "manage"

    def __post_init__(self) -> None:
        logical_id(self.id, label="operator id")
        if not self.summary:
            raise ValueError("operator summary is required")
        if self.invocation not in ("manage", "consult"):
            raise ValueError(f"unknown operator invocation: {self.invocation}")
        object.__setattr__(self, "operations", tuple(self.operations))
        object.__setattr__(self, "resources", tuple(self.resources))


@dataclass(frozen=True)
class DomainDefinition:
    ref: LogicalRef
    title: str
    summary: str
    truth: TruthSpec
    operator: OperatorSpec | None = None
    metadata: Mapping[str, object] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.ref.scheme != "domain" or len(self.ref.parts) != 1:
            raise ValueError(f"DomainDefinition.ref must be a DomainRef: {self.ref}")
        if self.truth.owner != self.ref.parts[0]:
            raise ValueError("truth owner must equal DomainRef id")
        if not self.title or not self.summary:
            raise ValueError("DomainDefinition title and summary are required")
        if self.operator:
            prefix = f"domain://{self.ref.parts[0]}/"
            foreign = [str(ref) for ref in (*self.operator.operations,
                                             *self.operator.resources)
                       if not str(ref).startswith(prefix)]
            if foreign:
                raise ValueError(f"operator references another Domain: {foreign}")
        object.__setattr__(self, "metadata", dict(self.metadata))

    @classmethod
    def from_v1(cls, document: Mapping[str, object]) -> "DomainDefinition":
        """Compatibility adapter for generated ``domain.yaml`` documents.

        This keeps v1 as the source during the additive wave.  The adapter emits
        only target-neutral facts; provider paths, Hand, commands, and wire
        bindings deliberately do not cross this boundary.
        """
        name = str(document.get("domain") or "")
        truth = dict(document.get("truth") or {})
        return cls(
            ref=domain_ref(name),
            title=str(document.get("title") or name),
            summary=str(document.get("summary") or ""),
            truth=TruthSpec(
                kind=str(truth.get("kind") or "unknown"),
                owner=str(truth.get("owner") or name),
                paths=tuple(truth.get("paths") or ()),
            ),
        )

    @classmethod
    def declare(cls, name: str, *, title: str, summary: str, truth_kind: str,
                truth_paths: tuple[str, ...] = (), operator_id: str | None = None,
                operator_summary: str | None = None) -> "DomainDefinition":
        """Concise source declaration used by concrete Managers.

        Runtime bindings, Hand targets, commands and install paths are excluded:
        they belong to Brain, Agent Profile and Distribution respectively.
        """
        return cls(
            ref=domain_ref(name), title=title, summary=summary,
            truth=TruthSpec(kind=truth_kind, owner=name, paths=truth_paths),
            operator=(OperatorSpec(id=operator_id,
                                   summary=operator_summary or summary)
                      if operator_id else None),
        )


__all__ = ["DomainDefinition", "OperatorSpec", "TruthSpec"]
