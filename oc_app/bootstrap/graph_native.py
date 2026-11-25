"""Trusted local native bridge; never imported by the static default.

The compiled Index supplies bindings, not a second capability roster. The
reviewed SeedManifest is the sole stable-node/publication identity authority.
Host-wide channels are borrowed only inside an explicit serving lifespan; a
generation owns its borrow handles, not the Host's shared application services.
Host shutdown stops new borrows and waits for real generation retirement even
when the shutdown caller is cancelled; cancellation does not close live channels.
"""

from __future__ import annotations

import asyncio
import hashlib
import inspect
import platform
from collections.abc import Mapping
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from contexture.application.managed_generation import (
        PreparationAdapterRegistration,
        ReadyGeneration,
    )
    from contexture.application.managed_releases import VerifiedReleaseManifest
    from contexture.application.managed_runtime import ExecutionAdapterRegistration
    from contexture.application.managed_serving import CapturedRelease
    from contexture.core.graph.compiler import StructuralPlan
    from contexture.core.graph.events import RevisionState
    from contexture.core.graph.policy import VerifiedContext

    from .graph_runtime import LoweringContracts
    from .graph_team import AcceptedTeamCatalog, TeamGraphProjection


def source_artifact(paths):
    """Hash exact trusted source/dependency files; no git HEAD-only identity.

    Deployment must include the complete dependency closure (including SDK,
    Pydantic, Python artifact and application configuration identity). This
    helper does not pretend that inspecting a handler discovers that closure.
    """
    digest = hashlib.sha256()
    for label, path in sorted(paths.items()):
        data = Path(path).read_bytes()
        digest.update(label.encode() + b"\0" + hashlib.sha256(data).digest())
    if not paths:
        raise ValueError("explicit source/dependency artifacts required")
    return "sha256:" + digest.hexdigest()


@dataclass(frozen=True)
class NativeTransportEvidence:
    """Only a trusted Host resolver constructs this, never Tool arguments."""

    context: object
    principal: object
    selection: frozenset[str]
    sdk_context: object = None


class NativeChannels:
    """Single Host owner, explicit non-overlapping lifespan, tracked borrows."""

    def __init__(self, compiled):
        self.compiled = compiled
        self.active = False
        self.borrowers = 0
        self._idle = asyncio.Event()
        self._idle.set()

    @asynccontextmanager
    async def lifespan(self):
        if self.active:
            raise RuntimeError("native channels already serving")
        async with self.compiled.index.provisioned():
            self.active = True
            try:
                yield self
            finally:
                self.active = False
                if self.borrowers:
                    from contexture.application.managed_generation import settle
                    await settle(asyncio.create_task(self._idle.wait()))


@dataclass
class _Borrow:
    owner: NativeChannels
    binding: object
    active: bool = True
    team_projection: TeamGraphProjection | None = None
    node_id: str = ""


class NativeToolAdapter:
    """Pinned SDK/explicit-schema ABI, preserving native validation and errors.

    Managed JSON-schema preflight remains stricter than SDK coercion. This ABI
    does not claim that a coercible but schema-invalid raw value is accepted by
    ManagedRuntime. No business body runs during capture, lower or prepare.
    """

    def __init__(self, *, channels, native, node_id, evidence, team_catalog=None):
        self.channels, self.native = channels, native
        self.node_id, self.evidence = node_id, evidence
        self.contract_digest: str | None = None
        self.team_catalog = team_catalog

    def prepare(self, *, binding, node_id, context, team_projection=None):
        # Attested per exact binding contract (R10): any accepted Tool node that
        # names this deployed binding is prepared, so runtime-created Tools run
        # without a restart. The borrow remembers the node it serves.
        if (binding.registration.binding_id != self.node_id
                or binding.registration.contract_digest != self.contract_digest
                or context.graph_id == "" or not node_id):
            raise ValueError("native preparation identity mismatch")
        self._check_schema(binding)
        return self._borrow(binding, team_projection, node_id)

    def _check_schema(self, binding):
        from contexture.core.graph.canonical import canonical_json
        from contexture.core.graph.errors import GraphError
        if canonical_json(self.native.schema) != canonical_json(binding.registration.input_schema):
            raise GraphError("binding_contract_invalid", "Native schema changed after capture")

    async def _call_native(self, arguments, sdk_context):
        """Run one captured Tool and translate OC domain conflicts at the bridge."""

        from contexture.core.graph.errors import GraphError
        from mcp.server.mcpserver.exceptions import ToolError

        from oc_app.kernel.failures import CodedBusinessFailure

        try:
            return await self.native.call(arguments, sdk_context)
        except ToolError as error:
            cause = error.__cause__
            if isinstance(cause, GraphError):
                raise cause
            if isinstance(cause, CodedBusinessFailure):
                if cause.error_code == "revision_conflict":
                    raise GraphError("revision_conflict", "Context revision changed") from None
                if cause.error_code == "schema_invalid":
                    raise GraphError("schema_invalid", "OC rejected the supplied value") from None
            raise

    @asynccontextmanager
    async def _borrow(self, binding, team_projection=None, node_id=""):
        if not self.channels.active:
            raise RuntimeError("native Host channels are not serving")
        handle = _Borrow(self.channels, binding, team_projection=team_projection, node_id=node_id)
        self.channels.borrowers += 1
        self.channels._idle.clear()
        try:
            yield handle
        finally:
            handle.active = False
            self.channels.borrowers -= 1
            if not self.channels.borrowers:
                self.channels._idle.set()

    async def call(self, binding, arguments, context, resource):
        from contexture.core.graph.canonical import thaw_json
        from contexture.core.graph.errors import GraphError
        from contexture.core.principal import Principal, bound
        evidence = self.evidence.current()
        if (not isinstance(evidence, NativeTransportEvidence) or evidence.context != context
                or not isinstance(evidence.principal, Principal)
                or not isinstance(resource, _Borrow) or not resource.active
                or resource.node_id not in evidence.selection
                or resource.owner is not self.channels or not self.channels.active
                or resource.binding is not binding
                or binding.registration.contract_digest != self.contract_digest):
            raise GraphError("permission_denied", "Native transport/resource evidence mismatch")
        self._check_schema(binding)
        # No await between fresh transport evidence and native binding dispatch.
        # Identity comes from Host evidence, never manufactured from actor strings.
        if self.team_catalog is None:
            with bound(evidence.principal):
                return await self._call_native(thaw_json(arguments), evidence.sdk_context)
        from .graph_team import CatalogEvidence
        if resource.team_projection is None:
            raise GraphError("profile_scope_invalid", "Native generation lacks its accepted Team projection")

        def current():
            from contexture.core.graph.policy import VerifiedContext
            refreshed = self.evidence.current()
            if (not isinstance(refreshed, NativeTransportEvidence)
                    or not isinstance(refreshed.context, VerifiedContext)):
                raise GraphError("permission_denied", "Current native catalog routing evidence required")
            return CatalogEvidence(refreshed.context, refreshed.selection)

        with self.team_catalog.bind(resource.team_projection,
                evidence=CatalogEvidence(context, evidence.selection), current=current), bound(evidence.principal):
            return await self._call_native(thaw_json(arguments), evidence.sdk_context)


@dataclass(frozen=True)
class NativeBridge:
    contracts: LoweringContracts
    channels: NativeChannels
    preparation: Mapping[str, PreparationAdapterRegistration]
    execution: tuple[ExecutionAdapterRegistration, ...]
    team_catalog: AcceptedTeamCatalog | None = None


@dataclass(frozen=True)
class _TeamPreparation:
    native: NativeToolAdapter
    projection: TeamGraphProjection

    def prepare(self, *, binding, node_id, context):
        return self.native.prepare(binding=binding, node_id=node_id, context=context,
                                   team_projection=self.projection)


class NativeGraphProvider:
    """Compile accepted journal snapshots against an explicitly pinned bridge.

    This supplies compilation/resource ports, not identity, approval, seeding or
    release authority. It never consults a second authored tree for live state.
    New executable bindings require a fresh trusted bridge, not authored JSON.
    """

    def __init__(self, *, graph_id: str, bridge: NativeBridge):
        from contexture.core.graph.canonical import validate_id
        self.graph_id = validate_id(graph_id)
        self.bridge = bridge

    def compile(self, snapshot: RevisionState) -> StructuralPlan:
        from contexture.core.graph.compiler import GraphCompiler
        from contexture.core.graph.errors import GraphError
        if (snapshot.definition.graph_id != self.graph_id
                or snapshot.definition.application_name != self.bridge.channels.compiled.name
                or snapshot.definition.mode != "runtime"):
            raise GraphError("contract_mismatch", "Native snapshot identity differs")
        contracts = self.bridge.contracts
        plan = GraphCompiler.compile(snapshot.definition, registry=contracts.registry,
            compiler_contract_version=contracts.compiler_contract_version,
            compiler_build=contracts.compiler_build,
            app_dependency_contract=contracts.dependency,
            environment_compatibility=contracts.environment_compatibility,
            locale=contracts.locale)
        if self.bridge.team_catalog is not None:
            from .graph_team import PROFILE_EXTENSION
            for identity, metadata in contracts.node_extensions.items():
                original = metadata.get(PROFILE_EXTENSION)
                current = snapshot.definition.nodes.get(identity)
                if original is None or current is None:
                    continue
                active = current.extensions.get(PROFILE_EXTENSION)
                if (not isinstance(original, Mapping) or not isinstance(active, Mapping)
                        or active.get("profile_id") != original.get("profile_id")):
                    raise GraphError("profile_identity_migration_required",
                                     "Business Profile identity requires an explicit trusted migration")
        return plan

    def verify(self, request, snapshot: RevisionState,
               context: VerifiedContext) -> VerifiedReleaseManifest:
        from contexture.application.managed_releases import VerifiedReleaseManifest
        plan = self.compile(snapshot)
        return VerifiedReleaseManifest(self.graph_id, snapshot.revision,
                                       snapshot.definition_digest, plan.manifest)

    async def prepare(self, captured: CapturedRelease) -> ReadyGeneration:
        from contexture.application.managed_generation import prepare_generation
        from contexture.core.graph.errors import GraphError
        plan = self.compile(captured.snapshot)
        deployed = {node: entry.entry.binding.binding_id for node, entry in plan.bindings.items()}
        if (plan.manifest.manifest_digest != captured.request.manifest_digest
                or not set(deployed.values()) <= self.bridge.preparation.keys()):
            raise GraphError("binding_unavailable", "Pinned native bridge differs")
        adapters = {node: self.bridge.preparation[binding] for node, binding in deployed.items()}
        if self.bridge.team_catalog is not None:
            from dataclasses import replace

            from .graph_team import TeamGraphProjection
            projection = TeamGraphProjection.build(plan, revision=captured.snapshot.revision,
                generation_uuid=captured.generation_id, hands=self.bridge.team_catalog.hand_types)
            for node, registration in adapters.items():
                if not isinstance(registration.adapter, NativeToolAdapter):
                    raise GraphError("profile_contract_invalid", "Native Team preparation requires captured adapters")
                adapters[node] = replace(registration, adapter=_TeamPreparation(registration.adapter, projection))
        return await prepare_generation(plan, graph_id=self.graph_id,
            revision=captured.snapshot.revision, generation_uuid=captured.generation_id,
            adapters=adapters)


def capture_native_bindings(compiled, manifest, *, artifact_digest, dependency,
                            evidence, compiler_build, locale="en", team_catalog=None):
    """Capture all existing bound Tools once, never register or invoke them.

    Accept only the actual SDK TypeHintBinding/ExplicitSchemaBinding implementations. Unsupported
    custom bindings/resolvers fail closed rather than inventing empty schemas.
    artifact_digest is a trusted closure attestation, not inferred from {} or
    just the repository commit. Source lock is deliberately not changed.
    """
    from contexture.application.managed_generation import PreparationAdapterRegistration
    from contexture.application.managed_runtime import ExecutionAdapterRegistration
    from contexture.core.graph.bindings import BindingRegistration, RegistryGeneration
    from contexture.core.graph.canonical import freeze_json
    from contexture.core.graph.model import BindingDescriptor, Portability
    from contexture.core.model import Tool
    from contexture.server.binding import ExplicitSchemaBinding, TypeHintBinding

    from .graph_runtime import LoweringContracts

    manifest.validate(compiled, "runtime")
    channels = NativeChannels(compiled)
    identities = dict(manifest.node_ids)
    registrations, descriptors, preparations, executions = [], {}, {}, []
    def decode_object(arguments):
        if not isinstance(arguments, dict):
            raise TypeError("native decoded kwargs required")
        return dict(arguments)

    for ref, tool in compiled.index.walk():
        if not isinstance(tool, Tool):
            continue
        native = compiled.index.binding_of(ref)
        if type(native) is TypeHintBinding:
            contract = native.call_contract
            if contract.uses_resolvers or contract.context_kwarg is not None:
                raise TypeError("SDK resolver/context ABI needs explicit support: " + ref)
            abi = "oc-typehint-binding/v1"
            decoder = contract.validate_arguments
            validator_id = "oc-sdk-pydantic-validation-v1"
            decoder_id = "oc-sdk-pre-parse-json-v1"
            defaults_id = "oc-sdk-arg-model-defaults-v1"
            coercion_id = "oc-sdk-pydantic-coercion-v1"
        elif type(native) is ExplicitSchemaBinding:
            abi = "oc-explicit-schema-binding/v1"
            decoder = decode_object
            validator_id = "oc-draft202012-validation-v1"
            decoder_id = "oc-json-object-copy-v1"
            defaults_id = "oc-no-defaults-v1"
            coercion_id = "oc-no-coercion-v1"
        else:
            raise TypeError("exact supported native binding required: " + ref)
        if native.tool is not tool:
            raise TypeError("native Tool identity mismatch: " + ref)
        # Interface identity only: the exact interpreter is pinned per release
        # in environment_compatibility, never in the stored graph.
        portability = Portability.from_json({"kind": "native", "language": "python",
            "version": platform.python_version_tuple()[0], "factory": abi.replace("/", "-")})
        node_id = identities[ref]
        adapter = NativeToolAdapter(channels=channels, native=native,
                                    node_id=node_id, evidence=evidence, team_catalog=team_catalog)
        def validate(decoded):
            if not isinstance(decoded, dict):
                raise TypeError("native decoded kwargs required")
        # Resource argument-free proof is signature evidence, NOT schema == {}.
        invoke = getattr(tool, "invoke", None)
        if not callable(invoke):
            raise TypeError("callable native Tool handler required: " + ref)
        parameters = tuple(inspect.signature(invoke).parameters.values())
        argument_free = not parameters
        schema = freeze_json(native.schema)
        if not isinstance(schema, Mapping):
            raise TypeError("native object schema required: " + ref)
        registration = BindingRegistration(binding_id=node_id, version=artifact_digest,
            kind="registered", portability=portability,
            effect="read_only" if tool.read_only else "write", abi=abi,
            artifact_digest=artifact_digest, input_schema=schema,
            validator_contract_id=validator_id, decoder_contract_id=decoder_id,
            default_contract_id=defaults_id, coercion_contract_id=coercion_id,
            handler=native.call, decoder=decoder, validator=validate,
            resource_policy={"ownership": "host-borrow", "native_schema": schema,
                             "managed_raw_gate": "json-schema-before-sdk"},
            argument_free=argument_free)
        adapter.contract_digest = registration.contract_digest
        descriptor = BindingDescriptor.from_json({"kind": "registered", "binding_id": node_id,
            "version": artifact_digest, "portability": portability.as_json(),
            "expected_contract_digest": registration.contract_digest})
        registrations.append(registration)
        descriptors[node_id] = descriptor
        preparations[node_id] = PreparationAdapterRegistration(node_id, artifact_digest,
            registration.abi, registration.contract_digest, adapter)
        executions.append(ExecutionAdapterRegistration(None, node_id, artifact_digest,
            registration.abi, registration.contract_digest, adapter))
    registry = RegistryGeneration(build=compiler_build, registrations=registrations)
    extensions = {}
    if team_catalog is not None:
        from .graph_team import AcceptedTeamCatalog, capture_profile_extensions
        if not isinstance(team_catalog, AcceptedTeamCatalog):
            raise TypeError("explicit AcceptedTeamCatalog required")
        extensions = capture_profile_extensions(compiled, manifest)
    return NativeBridge(LoweringContracts(registry, MappingProxyType(descriptors), dependency,
        "compiler-v1", compiler_build, ("python:" + platform.python_version(),), locale,
        node_extensions=extensions), channels,
        MappingProxyType(preparations), tuple(executions), team_catalog)
