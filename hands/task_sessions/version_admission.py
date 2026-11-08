"""Explicit trusted worker evidence; graph coordinates never grant permission."""

import hashlib
import re
from collections.abc import Iterator, Mapping
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass
from typing import Protocol

from contexture.core.graph.canonical import (
    canonical_json,
    decode_json,
    parse_counter,
    validate_id,
)
from contexture.core.graph.references import parse_reference

from oc_app.modules.team.api.types import ProfileGraphVersion


def _digest(value: object) -> str:
    return "sha256:" + hashlib.sha256(canonical_json(value)).hexdigest()


def _hash(value: str) -> str:
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", value):
        raise ValueError("worker evidence requires an exact SHA256 digest")
    return value


@dataclass(frozen=True, slots=True)
class WorkerSelection:
    provider: str
    agent_ref: str
    host_ref: str

    def __post_init__(self) -> None:
        for value in (self.provider, self.agent_ref, self.host_ref):
            validate_id(value)

    def to_dict(self) -> dict:
        return {"provider": self.provider, "agent_ref": self.agent_ref, "host_ref": self.host_ref}


@dataclass(frozen=True, slots=True)
class VerifiedWorkerCapability:
    """Created by an independently trusted control-plane adapter, not JSON input."""

    worker: WorkerSelection
    execution_digest: str
    capability_digest: str
    artifact_digest: str
    authority_revision: str

    def __post_init__(self) -> None:
        if not isinstance(self.worker, WorkerSelection):
            raise TypeError("trusted worker selection required")
        for value in (self.execution_digest, self.capability_digest, self.artifact_digest):
            _hash(value)
        validate_id(self.authority_revision)

    def to_dict(self) -> dict:
        return {
            "schema_version": "oc.worker-execution-admission/1",
            **self.worker.to_dict(),
            "execution_digest": self.execution_digest,
            "capability_digest": self.capability_digest,
            "artifact_digest": self.artifact_digest,
            "authority_revision": self.authority_revision,
        }


class WorkerCapabilitySource(Protocol):
    """Host/MCP evidence adapter supplied only by trusted composition.

    verify must prove exact installed support, not infer it from Agent names or
    harnesses. hold fences installation/evidence revocation for the complete
    synchronous operation, including nested calls on this worker. Business
    authorization stays with Work/Project and is not supplied by this port.
    """

    def verify(self, worker: WorkerSelection, subject: Mapping[str, object]
               ) -> VerifiedWorkerCapability: ...
    def hold(self, capability: VerifiedWorkerCapability) -> AbstractContextManager[None]: ...


def is_managed_execution(execution: dict) -> bool:
    return ("profile_versions" in execution
            or execution.get("schema_version") == "oc.task-execution-descriptor/2")


def execution_subject(execution: dict) -> dict:
    """Frozen allocation/route identity; ordinary Task lifecycle revisions may advance."""
    if execution.get("schema_version") != "oc.task-execution-descriptor/2":
        raise RuntimeError("unsupported: managed execution requires descriptor/2")
    rows = execution.get("profile_versions")
    if not isinstance(rows, list) or not rows or len(rows) > 128:
        raise ValueError("managed execution requires bounded exact Profile versions")
    versions = []
    for row in rows:
        if not isinstance(row, dict) or set(row) != {
            "profile_ref", "participation", "graph_version",
        }:
            raise ValueError("invalid managed Profile version entry")
        if not all(isinstance(row[name], str) and row[name]
                   for name in ("profile_ref", "participation")):
            raise ValueError("managed Profile identity and participation required")
        version = ProfileGraphVersion.from_dict(row["graph_version"])
        validate_id(version.graph_id)
        validate_id(version.node_id)
        parse_counter(version.revision)
        _hash(version.definition_digest)
        _hash(version.manifest_digest)
        reference = parse_reference(version.reference)
        if (reference.graph_id, reference.generation_uuid, reference.node_id) != (
            version.graph_id, version.generation_uuid, version.node_id,
        ):
            raise ValueError("managed Profile reference coordinates differ")
        for identity in version.skill_node_ids:
            validate_id(identity)
        versions.append({**row, "graph_version": version.to_dict()})
    names = ("task_ref", "context_ref", "execution_ref", "publication_ref", "dag_role",
             "root_task_id", "allocation_digest")
    if any(not isinstance(execution.get(name), str) or not execution[name] for name in names):
        raise ValueError("managed execution subject coordinates required")
    if not re.fullmatch(r"[0-9a-f]{64}", execution["allocation_digest"]):
        raise ValueError("managed allocation digest required")
    return {**{name: execution[name] for name in names}, "profile_versions": versions}


def require_supported_execution(execution: dict, *,
                                source: WorkerCapabilitySource | None = None) -> None:

    schema = execution.get("schema_version")
    if schema is not None and schema not in {
        "oc.task-execution-descriptor/1", "oc.task-execution-descriptor/2",
    }:
        raise RuntimeError("unsupported: unknown execution descriptor schema")
    if is_managed_execution(execution) and source is None:
        raise RuntimeError(
            "unsupported: the Provider has no trusted installed Profile/Graph "
            "version capability; a graph pin is not execution permission"
        )
    if is_managed_execution(execution):
        execution_subject(execution)


def frozen_worker(policy: dict | None) -> WorkerSelection:
    receipt = (policy or {}).get("worker_admission")
    if receipt is None:
        raise RuntimeError("upgrade_required: execution has no frozen worker admission")
    if not isinstance(receipt, dict):
        raise TypeError("worker admission must be a typed receipt mapping")
    if receipt.get("schema_version") != "oc.worker-execution-admission/1":
        raise RuntimeError("unsupported: worker admission schema")
    return WorkerSelection(receipt["provider"], receipt["agent_ref"], receipt["host_ref"])


@contextmanager
def admitted_execution(execution: dict, *, source: WorkerCapabilitySource | None,
                       worker: WorkerSelection | None, prior: dict | None = None
                       ) -> Iterator[VerifiedWorkerCapability | None]:
    require_supported_execution(execution, source=source)
    if not is_managed_execution(execution):
        if prior is not None and "worker_admission" in prior:
            raise RuntimeError("upgrade_required: frozen managed execution cannot become static")
        yield None
        return
    if source is None or worker is None:
        raise RuntimeError("unsupported: exact trusted worker selection required")
    subject = execution_subject(execution)
    expected = _digest(subject)
    previous = None
    if prior is not None:
        if frozen_worker(prior) != worker:
            raise RuntimeError("upgrade_required: frozen worker identity differs")
        frozen = prior.get("execution")
        if not isinstance(frozen, dict) or _digest(execution_subject(frozen)) != expected:
            raise RuntimeError("upgrade_required: frozen Profile allocation or route differs")
        previous = prior["worker_admission"]
    capability = source.verify(worker, subject)
    if (not isinstance(capability, VerifiedWorkerCapability)
            or capability.worker != worker or capability.execution_digest != expected):
        raise RuntimeError("unsupported: installed worker evidence differs from exact execution")
    if previous is not None and any(
        previous.get(name) != capability.to_dict()[name]
        for name in ("execution_digest", "capability_digest", "artifact_digest")
    ):
        raise RuntimeError("upgrade_required: installed worker capability or artifact changed")
    with source.hold(capability):
        yield capability


def freeze_admission(policy: dict, execution: dict,
                     capability: VerifiedWorkerCapability | None) -> dict:
    if capability is None:
        return policy
    detached = decode_json(canonical_json(execution))
    if not isinstance(detached, dict):
        raise TypeError("execution descriptor must be a JSON object")
    return {**policy, "execution": detached, "worker_admission": capability.to_dict()}
