"""Data interface for the Context domain.

Three citizens, all vocabularies registering which *kinds* of context carrier,
budget slot and harvest destination exist:

    Carrier         `carriers[]`          in core/carriers.yaml
    ContextSlot     `context_slots[]`     in core/context-slots.yaml
    HarvestSpecial  `harvest_specials[]`  in core/vocabulary.yaml

They live in `core/`, not in `domain.yaml`: that file is becoming a
reflection-derived artifact whose generator does not know `carriers`, so leaving
them there would let one casual switch erase every carrier silently.

`Carrier.id` is not a `carrier://` address — this domain's schemes are not 1:1
with its citizens. The schemes are the address space of the read templates, while
a carrier is a registry entry that `reads_via` points *at*; there is no
`carrier://adr`. So schemes are declared in `core/vocabulary.yaml` and surfaced by
`ContextManager.refs_schemes`, never inferred from `citizen.scheme()`.

Field optionality is recorded as it is: nine keys are always present, the rest
appear per carrier kind (`dir`/`schema`/`template` only for document kinds,
`harvest`/`promote_to` only for those that can be promoted). Optional fields get
no default — a default would make `Citizen.upsert` fill it in when absent, which
changes the persisted bytes.
"""
from domain import Citizen, YamlList, field, nonempty

_ID = r"^[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$"


class Carrier(Citizen,
              store=YamlList("context/core/carriers.yaml", "carriers", key="id",
                             env="OC_CONTEXT_CARRIERS"),
              key="id", key_field=field(pattern=_ID)):
    """One *kind* of context carrier — a document kind, a memory tier, a session log —
    not one specific document.

    `tier` is not here: it is computed from `(subject, medium)` in
    `context/ops/derive_tier.py`, which raises on an off-table combination rather
    than falling back. Making it a field would immediately create two truths, the
    declared tier and the computed one.
    """

    # Declaration order is persistence order, matching the files' actual key order.
    component: str = nonempty(minlen=1)
    exposure: str = field(choices=("injected", "documented", "flowed", "none"))
    subject: str = nonempty(minlen=1)
    medium: str = nonempty(minlen=1)
    status: str = nonempty(minlen=1)
    role: str = field(choices=("truth", "projection", "cache"))
    truth_owner: str = nonempty(minlen=1)
    reads_via: list = field()
    evict: str | None = field()
    audience: list | None = field()
    schema: str | None = field()
    dir: list | None = field()
    template: str | None = field()
    harvest: str | None = field()
    promote_to: list | None = field()
    note: str | None = field()

    @classmethod
    def scheme(cls):
        # See the module docstring: a carrier has no address space of its own; it
        # is a registry entry that reads_via points at.
        return "context"


class ContextSlot(Citizen,
                  store=YamlList("context/core/context-slots.yaml", "context_slots",
                                 key="id", env="OC_CONTEXT_SLOTS"),
                  key="id", key_field=field(pattern=r"^slot\.[a-z0-9-]+$")):
    """One resident budget slot: what occupies the context window every turn.

    `team/team-ops/slot_cost.py` measures it; this only declares the slot.
    """

    fills_from: list = field()
    filled_by: str = nonempty(minlen=1)
    measure: list | None = field()
    note: str | None = field()

    @classmethod
    def scheme(cls):
        return "context"


class HarvestSpecial(Citizen,
                     store=YamlList("context/core/vocabulary.yaml", "harvest_specials",
                                    key="token", env="OC_CONTEXT_VOCAB"),
                     key="token", key_field=field(pattern=_ID)):
    """One harvest-destination special case: a destination token that is not a carrier.

    Two today: `todo`, a line in docs/TODO.md — a live ledger, not a kind of
    context, hence no tier — and `none`, which is the name for having no
    destination rather than a destination.
    """

    note: str = nonempty(minlen=1)

    @classmethod
    def scheme(cls):
        return "context"
