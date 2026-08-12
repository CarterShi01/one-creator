"""Data interface for the Team domain.

Two citizens in two declaration sources with two authorities — the very difference
a single `scope` parameter used to flatten away:

    Role      `roles[]`     in team/core/roster.yaml   authority = domain-truth
    Resource  `resources[]` in team/core/catalog.yaml  authority = capability-catalog

Field declaration order is persistence order, matching the files' actual key order:

    Role      name · labels · model · description · bind
    Resource  name · labels · description · license|mcp|command|hook · metadata

Reordering changes the persisted bytes.

The closed sets from the schemas move into the fields unchanged: both schemas are
`additionalProperties: false`, so the key sets were already closed. Typed fields
are therefore not a narrowing, only a different notation for an existing closed
set.

One field is deliberately left undeclared: Role's `metadata`, which the schema has
and no data uses. `Citizen.upsert` preserves undeclared keys, so it can grow
naturally.

`core/*.schema.json` deliberately survives. Of eleven measured constraints the
classes hold six and miss five, and every miss is a *nested payload shape* — the
base's field system cannot express the internal structure of a nested object, so a
`dict` reflects to `{"type":"object"}` and stops. Flat scalars and scalar lists
never hit that wall. Those two schemas are the only post holding those five
classes of violation, not legacy baggage; the conclusion is pinned in
`team/team-ops/selftest_schema_coverage.py`, which will say so when the base grows
nested contracts.

Body sidecars are not stores: `roles/*.md`, `skills/*.md` and `commands/*.md` are
the *bodies of declaration rows*, not independent citizens (criterion: could it
exist without the declaration row?). `BodyFile` is a standalone helper that is not
wired into `Citizen`, so it hangs here as a plain class attribute the Manager uses
explicitly.

A Resource's body lands in a different directory per `labels.kind`, so it carries a
kind→BodyFile table rather than a single sidecar.
"""
from domain import BodyFile, Citizen, YamlList, field, invariant, item, nonempty

_ROLE_NAME = r"^[a-z][a-z0-9-]*$"


class Role(Citizen,
           store=YamlList("team/core/roster.yaml", "roles", key="name", env="OC_TEAM_ROSTER"),
           key="name", key_field=field(pattern=_ROLE_NAME)):
    """One routing identity: the A2A AgentCard's description and the Hermes routing
    string both derive from here.

    `name` is the routing identity referenced by workflow and card assignees, and
    stays stable.
    """

    # Declaration order is persistence order (see the module docstring). Optional
    # fields get no default: a default makes `Citizen.upsert` fill it in when
    # absent, which changes the persisted bytes.
    labels: dict = field()
    model: str | None = field()
    description: str = nonempty(minlen=1)
    # `bind[]`'s element structure lives in the class via `shape=`. Without it a
    #   bare `field()` lets a misspelled key through — only the schema would catch
    #   it — and a misspelled bind resolves silently to [], quietly costing that
    #   role a capability.
    bind: list | None = field(item=item(shape={
        "skill":     field(annotation=str | None),
        "mcp":       field(annotation=str | None),
        "cc-plugin": field(annotation=str | None),
        "allow":     field(annotation=list | None, item=item(annotation=str)),
    }))
    metadata: dict | None = field()

    #: The role prompt's body sidecar; absence is legal (a new role has no prompt yet).
    __body__ = BodyFile("team/core/roles")

    @classmethod
    def scheme(cls):
        """A role's stable reference is `agent://<name>`, OC's logical executor identity —
        not a Hand. The default lowercased class name would give `role://`, a scheme
        nothing in the repo uses."""
        return "agent"

    @invariant()
    def labels_declare_hard_axes(self):
        """The hard axis `hand` must be explicit: routing picks the executor by it, and
        without it the work lands on no hand.

        `project` has a schema default of `'*'`; `hand` does not, so only it is
        checked here.
        """
        assert (self.labels or {}).get("hand"), "labels.hand 缺失(硬轴必须显式)"


class Resource(Citizen,
               store=YamlList("team/core/catalog.yaml", "resources", key="name", env="OC_TEAM_CATALOG"),
               key="name", key_field=field(minlen=1)):
    """One entry in the global capability catalog: skill / mcp / cc-plugin / command /
    hook.

    `labels.kind` is the protocol discriminator; `hand`/`project` default to `'*'`
    (global).
    """

    labels: dict = field()
    description: str = nonempty(minlen=1)
    license: str | None = field()
    # Three kind-exclusive payload blocks, their shapes taken verbatim from the
    # schema. Closed sets use `choices=` (the schema's enum), and undeclared keys
    # are rejected (additionalProperties: false).
    mcp: dict | None = field(shape={
        "transport": field(choices=("http", "stdio", "cli"), annotation=str | None),
        "endpoint":  field(annotation=str | None),
        "identity":  field(annotation=str | None),
    })
    # An attribute name cannot contain a hyphen while the storage key must; that is
    # what `source=` is for.
    cc_plugin: dict | None = field(source="cc-plugin")
    command: dict | None = field(shape={
        "argument-hint": field(annotation=str | None),
    })
    hook: dict | None = field(shape={
        "intent":  field(choices=("session-start", "periodic-nudge", "post-turn", "pre-tool"),
                         annotation=str | None),
        "file":    field(annotation=str | None),
        "gate":    field(annotation=str | None),
        "matcher": field(annotation=str | None),
        "scope":   field(choices=("global", "role", "project"), annotation=str | None),
        "enabled": field(annotation=bool | None),
    })
    metadata: dict | None = field()

    #: Bodies live in a different directory per kind, unlike Role's single sidecar.
    __bodies__ = {
        "skill": BodyFile("team/core/skills", exclude=("README",)),
        "command": BodyFile("team/core/commands", exclude=("README",)),
    }

    @classmethod
    def scheme(cls):
        """The capability catalog lives in the `team://` address space. The default
        `resource://` is used nowhere in the repo."""
        return "team"

    @classmethod
    def body_for(cls, kind):
        """This kind's body sidecar; None for kinds that have no body concept."""
        return cls.__bodies__.get(kind)

    @invariant()
    def labels_declare_kind(self):
        """`kind` is the protocol discriminator: without it there is no telling which payload
        block applies."""
        assert (self.labels or {}).get("kind"), "labels.kind 缺失(协议判别位)"
