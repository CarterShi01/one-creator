"""Declare which Project-dimension capabilities one project carries.

A Project is where the capabilities that are addressed *per project* hang: its
WorkItems, its Intent graph, its Memory, its documents. Each is owned by its own
citizen and keeps its own truth — this module never holds any of that. It holds
one thing only: **whether this project has that capability at all.**

That is deliberately not a context concern. `ContextConfig` (`domain/context.py`)
answers "which of the things this project has go into the pack I am compiling
for this receiver, under this budget" — a projection question, asked fresh every
time, for a host that may not even be a Project. Whether the project has an
Intent graph in the first place is a fact about the project, true between
compilations and independent of who is asking. Folding the second into the first
would make `ContextConfig`'s closed sets grow a member per capability, and turn
a public abstraction into the place Project keeps its own settings.

The two compose in one direction: components decide what exists, context decides
what of it travels. A disabled component is absent from every pack regardless of
what the context configuration asks for; an enabled one is merely eligible.

**Each component is an object, not a bare boolean.** There is nothing but
`enabled` in it today, and a boolean would say the same thing more briefly — but
it would say it in a shape that cannot grow. Per-component settings (whether a
project's memory rides along in Git, whether it is held centrally) are real
questions with no reader in the system yet; a knob nobody reads is a second
truth source waiting to disagree with the first. The object shape is what lets
one be added, when its reader exists, without migrating every declaration.
"""

from __future__ import annotations

from dataclasses import dataclass

from domain import field


COMPONENTS_VERSION = 1

# The closed set, and what each name means as a capability rather than as a
# directory. `document` is the only one whose truth has no citizen behind it
# today (`storage/core/layout.yaml` files it under an ownerless `resources`
# authority), which is a gap in that layer, not a reason to leave the capability
# undeclarable here.
COMPONENTS = ("workitem", "intent", "memory", "document")


class ComponentsContractError(ValueError):
    """A components declaration violates the contract."""


@dataclass(frozen=True)
class ComponentsConfig:
    """One project's enabled capabilities, as persisted."""

    version: int
    enabled: frozenset[str]

    def __post_init__(self):
        if self.version != COMPONENTS_VERSION:
            raise ComponentsContractError(
                "unsupported components config version: %s" % self.version)
        unknown = sorted(set(self.enabled) - set(COMPONENTS))
        if unknown:
            raise ComponentsContractError("unknown components: %s" % unknown)

    def has(self, name: str) -> bool:
        """Whether this project carries one capability.

        An unknown name is a caller bug, not a disabled component: answering
        `False` would let a typo read as a deliberate opt-out and silently drop
        the source it guards.
        """
        if name not in COMPONENTS:
            raise ComponentsContractError("unknown component: %s" % name)
        return name in self.enabled

    @classmethod
    def from_mapping(cls, raw):
        if not isinstance(raw, dict):
            raise ComponentsContractError("components must be an object")
        missing = sorted({"version", *COMPONENTS} - set(raw))
        unknown = sorted(set(raw) - {"version", *COMPONENTS})
        if missing:
            raise ComponentsContractError("components is missing keys: %s" % missing)
        if unknown:
            raise ComponentsContractError("components has unknown keys: %s" % unknown)
        enabled = []
        for name in COMPONENTS:
            entry = raw[name]
            if not isinstance(entry, dict) or set(entry) != {"enabled"}:
                raise ComponentsContractError(
                    "components.%s must be an object with exactly `enabled`" % name)
            if not isinstance(entry["enabled"], bool):
                raise ComponentsContractError(
                    "components.%s.enabled must be a boolean" % name)
            if entry["enabled"]:
                enabled.append(name)
        return cls(version=int(raw["version"]), enabled=frozenset(enabled))

    def to_dict(self):
        return {"version": self.version,
                **{name: {"enabled": name in self.enabled} for name in COMPONENTS}}


def default_components():
    """Every capability on.

    A project that has said nothing about its components has not opted out of
    anything, and the depth this design offers is in how far a project may
    narrow itself — not in how much it must switch on before it works.
    """
    return ComponentsConfig(version=COMPONENTS_VERSION,
                            enabled=frozenset(COMPONENTS)).to_dict()


def components_field(*, factory=None):
    """The strict nested Field holding one project's component declaration."""
    return field(annotation=dict, factory=factory or default_components, shape={
        "version": field(annotation=int, minimum=COMPONENTS_VERSION,
                         maximum=COMPONENTS_VERSION),
        **{name: field(annotation=dict,
                       shape={"enabled": field(annotation=bool)},
                       required=("enabled",))
           for name in COMPONENTS},
    }, required=("version", *COMPONENTS))


__all__ = ["COMPONENTS", "COMPONENTS_VERSION", "ComponentsConfig",
           "ComponentsContractError", "components_field", "default_components"]
