"""Data interface for the Infra domain.

Three citizens, three peer tables (`YamlList` × 3):

    Machine    `machines[]`    in core/machines.yaml    — nodes
    Hand       `hands[]`       in core/hands.yaml       — execution seats
    Component  `components[]`  in core/components.yaml  — mechanisms, hardware, accounts

This domain has no write port, by decision rather than omission. Writes are the
`infra-manager` profile editing the as-code YAML directly, with no typed
mutation: the audit boundary is a git commit (author plus diff), not
`mutation_contract`.

So these classes serve reads only: the `keys()` closed sets, and the manifest's
derived `truth.paths` and `refs`. They never grow a `@write`.

The 2-space indentation of `infra/core/*.yaml` is therefore not a problem:
`YamlList`'s text surgery requires zero-indent items, but that precondition holds
only on the write path — reads go through `yaml.safe_load` and do not care.

Constraints on nested payloads still live in `core/*.schema.json`, because `Field`
cannot express the internal structure of a nested object. Those schemas are the
only post holding those inner shapes.

Cross-table invariants stay in `infra/api.py`: they need all three tables plus
team's `hands.yaml` at once, so moving them into `@invariant` would couple the
citizens by mutual import — and `api.py` is this domain's public read boundary
anyway.
"""
from domain import Citizen, YamlList, field, item, nonempty

_NAME = r"^[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$"
_REF = r"^(machine|hand|infra)://[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$"

# The seven probe kinds, a closed set. This used to be a type definition living
# in a YAML comment; here it is validated for the first time.
#
# `declared` is deliberately not in the set: it is a null-object meaning "no
#    check", and "no check" is expressed by having no Expectation, not by having
#    a fake one.
_PROBE_KINDS = ("container", "host-cron", "gateway", "backup-age", "port", "path", "cmd")


class Machine(Citizen,
              store=YamlList("infra/core/machines.yaml", "machines", key="name",
                             env="OC_INFRA_MACHINES"),
              key="name", key_field=field(pattern=_NAME)):
    """A node: something that must be rebuilt when the machine changes, or that hurts
    when it breaks."""

    title: str = nonempty(minlen=1)
    description: str | None = field()
    platform: str = field(choices=("linux", "windows", "macos"))
    machine_type: str = field(choices=("virtual", "physical"))
    layer: str | None = field()
    area: str | None = field()
    trust_zone: str | None = field()
    declared_in: str | None = field()
    critical: bool | None = field()
    doctor: dict | None = field()          # {check: …}; the inner shape belongs to the schema
    recovery: dict | None = field()        # {how, data}
    presence: str | None = field()

    @classmethod
    def scheme(cls):
        return "machine"


class Hand(Citizen,
           store=YamlList("infra/core/hands.yaml", "hands", key="name",
                          env="OC_INFRA_HANDS"),
           key="name", key_field=field(pattern=_NAME)):
    """An execution seat: a concrete Engine × Machine placement. Not a Role."""

    title: str = nonempty(minlen=1)
    description: str | None = field()
    engine: str = nonempty(minlen=1)       # in team's engine closed set; api.py checks it
    machine_ref: str = field(pattern=r"^machine://.+$")
    status: str | None = field()
    modes: list | None = field()
    area: str | None = field()
    declared_in: str | None = field()
    critical: bool | None = field()
    doctor: dict | None = field()
    recovery: dict | None = field()
    presence: str | None = field()
    capacity: dict | None = field()        # {max_active: n}

    @classmethod
    def scheme(cls):
        return "hand"


class Component(Citizen,
                store=YamlList("infra/core/components.yaml", "components", key="name",
                               env="OC_INFRA_COMPONENTS"),
                key="name", key_field=field(pattern=_NAME)):
    """A mechanism, piece of hardware, or account. Admission criterion: it must be
    rebuilt when the machine changes, or it hurts when it breaks.

    Its ref scheme is `infra://`, not `component://` — nothing in the repo writes
    `component://`.
    """

    layer: str | None = field()
    area: str | None = field()
    category: str = field(choices=("mechanism", "hardware", "account"))
    domain: str | None = field()           # only for category=mechanism; a closed set for now
    critical: bool | None = field()
    doctor: dict | None = field()
    recovery: dict | None = field()
    declared_in: str | None = field()
    surfaces: list | None = field()
    depends_on_refs: list | None = field()
    presence: str | None = field()

    @classmethod
    def scheme(cls):
        return "infra"


class Expectation(Citizen,
                  store=YamlList("infra/core/expectations.yaml", "expectations",
                                 key="name", env="OC_INFRA_EXPECTATIONS"),
                  key="name", addressable=False,
                  key_field=field(pattern=_NAME)):
    """An assertion *about* the system — not a thing in the system.

    It has to be its own type. As a field on a node, `doctor` allowed exactly one
    check per node, with two consequences: adding a second assertion to an object
    meant faking a component (entries whose entire content was `doctor` +
    `recovery`, wearing a Component's clothes while actually being assertions);
    and expressing "nobody watches this object" meant writing a null-object
    `doctor: {check: declared}`, when "no check" should be visible in the *shape*
    of the data.

    Separated: a node carries 0..n assertions, `declared` no longer needs to
    exist, and the seven probe kinds are validated for the first time.

    `severity` belongs here rather than on the node because "should this waking a
    person" is a property of the assertion: one node can have an assertion that
    must wake someone and another that only records.

    `addressable=False`: an assertion is found through its `asserts` target, and
    nothing writes `expectation://x`. Declaring it addressable would add a scheme
    to the manifest that nothing resolves.
    """

    asserts: str = field(pattern=_REF)          # the object asserted about (machine/hand/infra ref)
    probe: dict = field(
        shape={"kind": field(choices=_PROBE_KINDS, annotation=str),
               "args": field(annotation=list, maxitems=4,
                             item=item(annotation=str, nonempty=True)),
               "timeout_s": field(annotation=int | None, minimum=1, maximum=600)},
        required=["kind", "args"])
    severity: str = field(choices=("critical", "warn"))
    why: str | None = field(maxlen=400)


class Procedure(Citizen,
                store=YamlList("infra/core/procedures.yaml", "procedures",
                               key="name", env="OC_INFRA_PROCEDURES"),
                key="name", addressable=False,
                key_field=field(pattern=_NAME)):
    """The standard path for a class of task: end state, not prose steps.

    Prose rots — a README can claim "LIVE" while the files it describes do not
    exist in the repo. So a procedure declares only two things, both computed from
    live declarations and therefore unable to rot:

        produces    what the graph should hold once it is done, so
                    `produces − reality` is what you are still missing
        exemplars   completed instances of this path, whose current subgraphs an
                    agent expands directly as a template

    Hard constraint on `produces`: only verifiable entries. Each must be decidable
    against `api`'s read surface. Unverifiable steps belong in `gates`/`refs` and
    may never be mixed in: mixed in, `procedure_diff()` reports a gap even for a
    completed exemplar, and nobody trusts that diff again.

    The selftest enforces it: every exemplar must satisfy its own procedure, so its
    diff is always empty.
    """

    title: str = nonempty(maxlen=60)
    subject_hint: str = nonempty(maxlen=200)     # what `{subject}` should be filled with
    produces: list = field(
        nonempty=True, maxitems=16,
        item=item(annotation=dict,
                  shape={"kind": field(choices=("component", "capability",
                                                "expectation", "edge"),
                                       annotation=str),
                         "name": field(annotation=str | None, maxlen=120),
                         "asserts": field(annotation=str | None, maxlen=120),
                         "rel": field(annotation=str | None, maxlen=40),
                         "src": field(annotation=str | None, maxlen=120),
                         "dst": field(annotation=str | None, maxlen=120),
                         "where": field(annotation=dict | None),
                         "why": field(annotation=str | None, maxlen=300)},
                  required=["kind"]))
    exemplars: list = field(nonempty=True, maxitems=8,
                            item=item(annotation=str, pattern=r"^[a-z0-9._-]+$"))
    gates: list | None = field(maxitems=8, item=item(annotation=str, maxlen=300))
    refs: list | None = field(maxitems=8, item=item(annotation=str, maxlen=200))
