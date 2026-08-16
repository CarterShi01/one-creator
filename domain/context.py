"""Define the context contract shared by context-enabled domain objects.

Persistent configuration stores instance differences only. Runtime handles stay
in ``ContextEnvironment`` and compiled packs stay derived.

See docs/design/2-interfaces/context.md.
"""

from __future__ import annotations

from dataclasses import dataclass, field as dataclass_field
from typing import Any, Mapping, Protocol, runtime_checkable

from .field import Field, MISSING, field, item


CONTEXT_CONFIG_VERSION = 1
_SESSION_POLICIES = frozenset({"current", "none"})
_MEMORY_SCOPES = frozenset({"principal", "project"})
_EXTERNAL_POLICIES = frozenset({"none", "explicit-refs"})
_INHERITANCE = frozenset({"project", "goals", "workitem"})
_ACCESS = frozenset({"local-file", "mcp-resource", "query-tool"})


class ContextContractError(ValueError):
    """A context declaration or instance configuration violates the contract."""


def _tuple(value):
    return tuple(value or ())


def _unique(values, label):
    items = tuple(values)
    if len(set(items)) != len(items):
        raise ContextContractError("%s contains duplicate values" % label)
    return items


def _mapping(value, label):
    if not isinstance(value, Mapping):
        raise ContextContractError("%s must be an object" % label)
    return dict(value)


def _keys(value, *, required, optional=(), label):
    data = _mapping(value, label)
    missing = sorted(set(required) - set(data))
    unknown = sorted(set(data) - set(required) - set(optional))
    if missing:
        raise ContextContractError("%s is missing keys: %s" % (label, missing))
    if unknown:
        raise ContextContractError("%s has unknown keys: %s" % (label, unknown))
    return data


@dataclass(frozen=True)
class ContextEnvironmentConfig:
    """Persist the environment capabilities an object may request or narrow."""

    session_policy: str = "current"
    memory_scopes: tuple[str, ...] = ()
    desk_policy: str = "none"
    notebook_policy: str = "none"
    inheritance: tuple[str, ...] = ()
    explicit_refs: tuple[str, ...] = ()

    def __post_init__(self):
        object.__setattr__(self, "memory_scopes",
                           _unique(self.memory_scopes, "memory_scopes"))
        object.__setattr__(self, "inheritance",
                           _unique(self.inheritance, "inheritance"))
        object.__setattr__(self, "explicit_refs",
                           _unique(self.explicit_refs, "explicit_refs"))
        if self.session_policy not in _SESSION_POLICIES:
            raise ContextContractError("unknown session policy: %s" % self.session_policy)
        if set(self.memory_scopes) - _MEMORY_SCOPES:
            raise ContextContractError("unknown memory scopes: %s" %
                                       sorted(set(self.memory_scopes) - _MEMORY_SCOPES))
        if self.desk_policy not in _EXTERNAL_POLICIES:
            raise ContextContractError("unknown desk policy: %s" % self.desk_policy)
        if self.notebook_policy not in _EXTERNAL_POLICIES:
            raise ContextContractError("unknown notebook policy: %s" % self.notebook_policy)
        if set(self.inheritance) - _INHERITANCE:
            raise ContextContractError("unknown inheritance values: %s" %
                                       sorted(set(self.inheritance) - _INHERITANCE))
        for ref in self.explicit_refs:
            _validate_ref(ref, "explicit_refs")

    @classmethod
    def from_mapping(cls, raw):
        data = _keys(raw, required=("session_policy", "memory_scopes", "desk_policy",
                                    "notebook_policy", "inheritance", "explicit_refs"),
                     label="context.environment")
        return cls(session_policy=data["session_policy"],
                   memory_scopes=_tuple(data["memory_scopes"]),
                   desk_policy=data["desk_policy"],
                   notebook_policy=data["notebook_policy"],
                   inheritance=_tuple(data["inheritance"]),
                   explicit_refs=_tuple(data["explicit_refs"]))

    def to_dict(self):
        return {
            "session_policy": self.session_policy,
            "memory_scopes": list(self.memory_scopes),
            "desk_policy": self.desk_policy,
            "notebook_policy": self.notebook_policy,
            "inheritance": list(self.inheritance),
            "explicit_refs": list(self.explicit_refs),
        }


@dataclass(frozen=True)
class ContextSource:
    """Describe one readable input without copying its body."""

    id: str
    kind: str
    ref: str
    purpose: str
    when_to_read: str
    required: bool = False
    access: str = "mcp-resource"
    audience: tuple[str, ...] = ("assistant",)
    budget: int | None = None

    def __post_init__(self):
        _validate_token(self.id, "source id")
        _validate_token(self.kind, "source kind")
        _validate_ref(self.ref, "source ref")
        if self.access not in _ACCESS:
            raise ContextContractError("unknown source access: %s" % self.access)
        if not self.purpose or not self.when_to_read:
            raise ContextContractError("source purpose and when_to_read are required")
        object.__setattr__(self, "audience", _unique(self.audience, "source audience"))
        if self.budget is not None and self.budget < 0:
            raise ContextContractError("source budget must be non-negative")

    def to_dict(self):
        out = {"id": self.id, "kind": self.kind, "ref": self.ref,
               "purpose": self.purpose, "when_to_read": self.when_to_read,
               "required": self.required, "access": self.access,
               "audience": list(self.audience)}
        if self.budget is not None:
            out["budget"] = self.budget
        return out


@dataclass(frozen=True)
class ContextSink:
    """Describe one write destination while leaving authorization to its owner."""

    id: str
    kind: str
    operation: str
    purpose: str
    when_to_write: str
    target_ref: str | None = None
    approval: str | None = None

    def __post_init__(self):
        _validate_token(self.id, "sink id")
        _validate_token(self.kind, "sink kind")
        _validate_token(self.operation, "sink operation")
        if self.target_ref is not None:
            _validate_ref(self.target_ref, "sink target_ref")
        if not self.purpose or not self.when_to_write:
            raise ContextContractError("sink purpose and when_to_write are required")

    def to_dict(self):
        out = {"id": self.id, "kind": self.kind, "operation": self.operation,
               "purpose": self.purpose, "when_to_write": self.when_to_write}
        if self.target_ref is not None:
            out["target_ref"] = self.target_ref
        if self.approval is not None:
            out["approval"] = self.approval
        return out


@dataclass(frozen=True)
class ContextChannel:
    """Describe one collaboration path without creating a second message store."""

    id: str
    protocol: str
    purpose: str
    read_via: str | None = None
    write_via: str | None = None
    audience: tuple[str, ...] = ("assistant",)
    durability: str = "runtime"

    def __post_init__(self):
        _validate_token(self.id, "channel id")
        _validate_token(self.protocol, "channel protocol")
        if not self.purpose:
            raise ContextContractError("channel purpose is required")
        object.__setattr__(self, "audience", _unique(self.audience, "channel audience"))

    def to_dict(self):
        out = {"id": self.id, "protocol": self.protocol, "purpose": self.purpose,
               "audience": list(self.audience), "durability": self.durability}
        if self.read_via is not None:
            out["read_via"] = self.read_via
        if self.write_via is not None:
            out["write_via"] = self.write_via
        return out


@dataclass(frozen=True)
class ContextConfig:
    """Persist instance-specific bindings and narrowing rules with the host."""

    version: int
    environment: ContextEnvironmentConfig
    sources: tuple[Mapping[str, Any], ...] = ()
    sinks: tuple[Mapping[str, Any], ...] = ()
    channels: tuple[Mapping[str, Any], ...] = ()

    def __post_init__(self):
        if self.version != CONTEXT_CONFIG_VERSION:
            raise ContextContractError("unsupported context config version: %s" % self.version)
        for name in ("sources", "sinks", "channels"):
            rows = tuple(dict(item) for item in getattr(self, name))
            object.__setattr__(self, name, rows)
            _validate_bindings(rows, name)

    @classmethod
    def from_mapping(cls, raw, *, host_kind=None):
        data = _keys(raw, required=("version", "environment", "sources", "sinks", "channels"),
                     label="context")
        config = cls(version=data["version"],
                     environment=ContextEnvironmentConfig.from_mapping(data["environment"]),
                     sources=_tuple(data["sources"]), sinks=_tuple(data["sinks"]),
                     channels=_tuple(data["channels"]))
        config.validate_host(host_kind)
        return config

    def validate_host(self, host_kind):
        if host_kind == "goal" and "workitem" in self.environment.inheritance:
            raise ContextContractError("Goal context cannot inherit WorkItem context")
        allowed = {"goal": {"project"}, "project": {"goals"},
                   "workitem": {"project", "goals"}}.get(host_kind)
        if allowed is not None:
            extra = set(self.environment.inheritance) - allowed
            if extra:
                raise ContextContractError("%s context cannot inherit: %s" %
                                           (host_kind, sorted(extra)))
        return self

    def to_dict(self):
        return {"version": self.version, "environment": self.environment.to_dict(),
                "sources": [dict(item) for item in self.sources],
                "sinks": [dict(item) for item in self.sinks],
                "channels": [dict(item) for item in self.channels]}


@dataclass(frozen=True)
class ContextGuide:
    """Explain the context topology of one host type without instance facts."""

    title: str
    text: str

    def to_dict(self):
        return {"title": self.title, "text": self.text}


@dataclass(frozen=True)
class ContextInventory:
    """Index readable sources, write destinations, and collaboration channels."""

    sources: tuple[ContextSource, ...] = ()
    sinks: tuple[ContextSink, ...] = ()
    channels: tuple[ContextChannel, ...] = ()

    def __post_init__(self):
        for name in ("sources", "sinks", "channels"):
            values = tuple(getattr(self, name))
            object.__setattr__(self, name, values)
            _unique((item.id for item in values), "inventory.%s ids" % name)

    def to_dict(self):
        return {"sources": [item.to_dict() for item in self.sources],
                "sinks": [item.to_dict() for item in self.sinks],
                "channels": [item.to_dict() for item in self.channels]}


@dataclass(frozen=True)
class ContextInstructions:
    """Carry executable discipline for the current host and receiver."""

    items: tuple[str, ...] = ()

    def __post_init__(self):
        object.__setattr__(self, "items", _unique(self.items, "instructions"))
        if any(not item.strip() for item in self.items):
            raise ContextContractError("instructions must be non-empty strings")

    def to_dict(self):
        return {"items": list(self.items)}


@dataclass(frozen=True)
class ContextEnvironment:
    """Hold authenticated runtime values and non-serializable capability handles."""

    principal_ref: str
    receiver: str
    visibility: str
    budget: int
    hand_ref: str | None = None
    role_ref: str | None = None
    session_handle: Any = None
    memory_handle: Any = None
    desk_handle: Any = None
    notebook_handle: Any = None
    resource_reader: Any = None

    def __post_init__(self):
        _validate_ref(self.principal_ref, "environment principal_ref")
        if self.budget < 0:
            raise ContextContractError("environment budget must be non-negative")


@dataclass(frozen=True)
class ContextPack:
    """Represent one receiver-specific, reconstructable context compilation."""

    subject_ref: str
    receiver: str
    guide: ContextGuide
    inventory: ContextInventory
    instructions: ContextInstructions
    omitted: tuple[str, ...] = ()
    truncated: bool = False
    schema_version: int = 1

    def __post_init__(self):
        _validate_ref(self.subject_ref, "pack subject_ref")
        object.__setattr__(self, "omitted", _unique(self.omitted, "pack omitted"))

    def to_dict(self):
        return {"schema_version": self.schema_version, "subject_ref": self.subject_ref,
                "receiver": self.receiver, "guide": self.guide.to_dict(),
                "inventory": self.inventory.to_dict(),
                "instructions": self.instructions.to_dict(),
                "omitted": list(self.omitted), "truncated": self.truncated}


@dataclass(frozen=True)
class SessionEnvelope:
    """Keep the hand-neutral context pack separate from provider wire payloads."""

    subject: Mapping[str, Any]
    context: ContextPack
    runtime_policy: Mapping[str, Any] = dataclass_field(default_factory=dict)

    def to_dict(self):
        return {"subject": dict(self.subject), "context": self.context.to_dict(),
                "runtime_policy": dict(self.runtime_policy)}


@runtime_checkable
class ContextProtocol(Protocol):
    """Compile one host's context without owning its identity or persistence."""

    target: type
    resource_template: str

    def guide(self) -> ContextGuide: ...
    def inventory(self, subject, environment: ContextEnvironment) -> ContextInventory: ...
    def instructions(self, subject, environment: ContextEnvironment) -> ContextInstructions: ...
    def compile(self, subject, environment: ContextEnvironment) -> ContextPack: ...


def compile_context(protocol, subject, environment):
    """Assemble and budget a pack through one canonical helper."""
    inventory = protocol.inventory(subject, environment)
    required = [source for source in inventory.sources if source.required]
    optional = [source for source in inventory.sources if not source.required]
    keep_optional = max(0, environment.budget - len(required))
    kept = tuple(required + optional[:keep_optional])
    omitted = tuple(source.id for source in optional[keep_optional:])
    subject_ref = subject.__class__.ref_of(subject.key)
    return ContextPack(subject_ref=subject_ref, receiver=environment.receiver,
                       guide=protocol.guide(),
                       inventory=ContextInventory(kept, inventory.sinks,
                                                  inventory.channels),
                       instructions=protocol.instructions(subject, environment),
                       omitted=omitted, truncated=bool(omitted))


def validate_protocol(protocol):
    """Reject an incomplete protocol before reflection or runtime registration."""
    missing = [name for name in ("target", "resource_template", "guide", "inventory",
                                 "instructions", "compile")
               if not hasattr(protocol, name)]
    if missing:
        raise TypeError("context protocol is missing: %s" % missing)
    target = getattr(protocol, "target")
    fields = getattr(target, "__fields__", {})
    if "context" not in fields:
        raise TypeError("%s must declare a required context field" % target.__name__)
    if "| None" in str(getattr(fields["context"], "annotation", "")):
        raise TypeError("%s.context cannot be optional" % target.__name__)
    template = str(getattr(protocol, "resource_template"))
    scheme = target.scheme() + "://"
    if not template.startswith(scheme) or not template.endswith("/context"):
        raise TypeError("context resource must use the target scheme and /context suffix")
    return protocol


def default_context_config(*, memory_scopes=(), desk_policy="none",
                           notebook_policy="none", inheritance=(), explicit_refs=()):
    """Build the persisted default without copying type-level inventory rules."""
    return ContextConfig(
        version=CONTEXT_CONFIG_VERSION,
        environment=ContextEnvironmentConfig(
            session_policy="current", memory_scopes=tuple(memory_scopes),
            desk_policy=desk_policy, notebook_policy=notebook_policy,
            inheritance=tuple(inheritance), explicit_refs=tuple(explicit_refs)),
        sources=(), sinks=(), channels=()).to_dict()


def context_config_field(*, factory=None, server_managed=False):
    """Return the strict nested Field used by context-enabled citizens."""
    environment = field(annotation=dict, shape={
        "session_policy": field(annotation=str, choices=tuple(sorted(_SESSION_POLICIES))),
        "memory_scopes": field(annotation=list, uniqueitems=True,
                               item=item(annotation=str, choices=tuple(sorted(_MEMORY_SCOPES)))),
        "desk_policy": field(annotation=str, choices=tuple(sorted(_EXTERNAL_POLICIES))),
        "notebook_policy": field(annotation=str, choices=tuple(sorted(_EXTERNAL_POLICIES))),
        "inheritance": field(annotation=list, uniqueitems=True,
                             item=item(annotation=str, choices=tuple(sorted(_INHERITANCE)))),
        "explicit_refs": field(annotation=list, uniqueitems=True,
                               item=item(annotation=str, minlen=1)),
    }, required=("session_policy", "memory_scopes", "desk_policy", "notebook_policy",
                 "inheritance", "explicit_refs"))
    binding = item(annotation=dict, shape={
        "id": field(annotation=str, pattern=r"^[a-z][a-z0-9_-]*$"),
        "kind": field(annotation=str, pattern=r"^[a-z][a-z0-9_-]*$"),
        "ref": field(annotation=str | None, minlen=1),
        "operation": field(annotation=str | None, pattern=r"^[a-z][a-z0-9_]*$"),
        "required": field(annotation=bool | None),
        "disabled": field(annotation=bool | None),
        "audience": field(annotation=list | None, uniqueitems=True,
                          item=item(annotation=str, choices=("user", "assistant"))),
        "budget": field(annotation=int | None, minimum=0),
    }, required=("id", "kind"))
    return Field(factory=factory or default_context_config, annotation=dict,
                 server_managed=server_managed, shape={
        "version": field(annotation=int, choices=(CONTEXT_CONFIG_VERSION,)),
        "environment": environment,
        "sources": field(annotation=list, item=binding),
        "sinks": field(annotation=list, item=binding),
        "channels": field(annotation=list, item=binding),
    }, required=("version", "environment", "sources", "sinks", "channels"))


def _validate_bindings(rows, label):
    ids = []
    for index, raw in enumerate(rows):
        data = _keys(raw, required=("id", "kind"),
                     optional=("ref", "operation", "required", "disabled",
                               "audience", "budget"), label="context.%s[%d]" % (label, index))
        _validate_token(data["id"], "%s id" % label)
        _validate_token(data["kind"], "%s kind" % label)
        ids.append(data["id"])
        if data.get("ref") is not None:
            _validate_ref(data["ref"], "%s ref" % label)
        if data.get("operation") is not None:
            _validate_token(data["operation"], "%s operation" % label)
        if data.get("required") and data.get("disabled"):
            raise ContextContractError("required %s binding cannot be disabled" % label)
        if data.get("budget") is not None and data["budget"] < 0:
            raise ContextContractError("%s budget must be non-negative" % label)
    _unique(ids, "context.%s ids" % label)


def _validate_token(value, label):
    import re
    if not isinstance(value, str) or not re.fullmatch(r"[a-z][a-z0-9_-]*", value):
        raise ContextContractError("%s must be a token: %r" % (label, value))


def _validate_ref(value, label):
    import os
    from urllib.parse import urlparse
    if not isinstance(value, str) or not value:
        raise ContextContractError("%s must be a non-empty ref" % label)
    if os.path.isabs(value) or value.startswith(("./", "../")):
        raise ContextContractError("%s cannot contain a physical path" % label)
    parsed = urlparse(value)
    if not parsed.scheme or not parsed.netloc:
        raise ContextContractError("%s must be a stable URI" % label)
