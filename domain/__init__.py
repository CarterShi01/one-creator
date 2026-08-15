"""`domain/`: the meta-specification of a first-class citizen.

It answers one question: what counts as a first-class citizen.

    Citizen   instance type: fields, persistence, invariants, idempotent upsert
    Manager   operation surface: @read / @write / @compile, and this domain's
              profile definition
    Field     field modifiers: founder_only / transition_only / server_managed
              (together Field.write_locked), maxlen/truncate, nonempty, derived,
              invariant
    schema    type annotations → JSON Schema, shared by the reflector and
              gen-catalog

`domain/` is not itself a citizen: it has no `core/` and no declaration data. The
criterion "has `core/` ⟺ has an as-code declaration source ⟺ is a citizen" is
visible in the directory shape.

Dependency surface is a hard constraint: stdlib + PyYAML, never pydantic and
never brain-mcp. The direction is always brain-mcp → domain → citizen.
"""
from . import schema
from .operation import cas
from .citizen import (
    KEY_RE,
    BrokenRef,
    Citizen,
    CitizenError,
    CitizenNotFound,
    ConflictError,
    InvariantError,
    registry as citizen_registry,
    run_script,
)
from .document import (
    Document,
    registry as document_registry,
)
from .field import (
    MISSING,
    Field,
    derived,
    field,
    founder_only,
    invariant,
    item,
    maxlen,
    nonempty,
    server_managed,
    transition_only,
    truncate,
)
from .manager import (
    HumanConfirmation,
    amend,
    append,
    document,
    Manager,
    compile,  # noqa: A004  the verb on the gate, deliberately shadowing the builtin
    read,
    registry as manager_registry,
    transition,
    write,
)
from .operation import OperationSpec, ValidatorSpec, current_operation
from .definition import DomainDefinition, OperatorSpec, TruthSpec
from .provider import CompositeProvider, DomainSurfaceProvider
from .refs import (LogicalRef, RefError, domain_ref, logical_id, object_ref,
                   operation_ref, profile_ref, resource_ref)
from .surface import (DomainSurface, DomainSurfaceCatalog, ObjectSurface,
                      OperationSurface, ResourceSurface)
from .context import (
    CONTEXT_CONFIG_VERSION,
    ContextChannel,
    ContextConfig,
    ContextContractError,
    ContextEnvironment,
    ContextEnvironmentConfig,
    ContextGuide,
    ContextInstructions,
    ContextInventory,
    ContextPack,
    ContextProtocol,
    ContextSink,
    ContextSource,
    SessionEnvelope,
    compile_context,
    context_config_field,
    default_context_config,
    validate_protocol,
)
from .store import (BodyFile, InjectedDocumentStore, InjectedStore, StoreError,
                    YamlDir, YamlDoc, YamlList)

__all__ = [
    "BrokenRef", "Citizen", "CitizenError", "CitizenNotFound", "ConflictError",
    "Document", "document", "document_registry",
    "InvariantError",
    "CONTEXT_CONFIG_VERSION", "ContextChannel", "ContextConfig",
    "ContextContractError", "ContextEnvironment", "ContextEnvironmentConfig",
    "ContextGuide", "ContextInstructions", "ContextInventory", "ContextPack",
    "ContextProtocol", "ContextSink", "ContextSource", "SessionEnvelope",
    "DomainDefinition", "DomainSurface", "DomainSurfaceCatalog", "DomainSurfaceProvider",
    "CompositeProvider", "Field", "HumanConfirmation", "KEY_RE", "LogicalRef", "Manager",
    "MISSING", "ObjectSurface", "OperationSpec", "OperationSurface", "OperatorSpec",
    "RefError", "ResourceSurface", "TruthSpec",
    "StoreError", "ValidatorSpec",
    "BodyFile", "InjectedDocumentStore", "InjectedStore", "YamlDir", "YamlDoc", "YamlList",
    "citizen_registry", "compile", "compile_context", "context_config_field",
    "default_context_config", "derived", "field", "founder_only", "invariant",
    "current_operation", "domain_ref", "item", "logical_id", "manager_registry", "maxlen",
    "nonempty", "object_ref", "operation_ref", "profile_ref", "read", "resource_ref",
    "amend", "append", "cas", "run_script", "schema", "server_managed", "transition",
    "transition_only", "truncate", "validate_protocol", "write",
]
