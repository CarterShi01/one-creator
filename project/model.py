"""Declare Project objects stored by an injected center repository.

Git documents remain separate resources and are not fields on this object.
"""
import contextvars as _contextvars

from domain import (
    Citizen,
    InjectedStore,
    context_config_field,
    field,
    founder_only,
    invariant,
    item,
    maxlen,
    nonempty,
    server_managed,
    transition_only,
)
from project.components import components_field

_SLUG = r"^[a-z0-9](?:[a-z0-9._-]{0,30}[a-z0-9])?$"

PROVENANCE = _contextvars.ContextVar("project_provenance", default=None)

class Project(Citizen,
              store=InjectedStore("project", key="slug"),
              key="slug"):
    """One project: identity, owning Area/Goal, member visibility and materialization
    target.

    Everything is a project: not only repos — personal growth, notes and daily life
    sit alongside ventures. Every project must belong to one active area
    (single-valued `area`): an unowned project is an attention black hole.
    """

    # The constraints' single source of truth is here now, not a hand-written JSON Schema.
    title: str = maxlen(80, minlen=1)
    category: str = nonempty()
    area: str = field(pattern=_SLUG)
    division: str | None = field(pattern=_SLUG)
    # One-way door: what has left cannot be recalled, and only the founder changes
    #   it. founder_only, so no tool can set it at all — not even via a transition.
    exposure: str = founder_only("private", choices=("private", "public"))
    # `nonempty` does not mean required; it means "if given, not an empty array"
    #    (`minItems: 1`). `| None` still allows absence — a project may have no goals
    #    yet — but an explicit `goals: []` is bad data: neither attached nor
    #    unattached, an unstatable in-between.
    goals: list[str] | None = nonempty(item=item(pattern=_SLUG))
    # Visibility list. An empty array and absence are different: absent means
    # unpartitioned and visible to everyone (a blank in a declaration is not a
    # refusal), while an empty array is an explicit partition to nobody.
    members: list[str] | None = field(maxitems=200, uniqueitems=True,
                                      item=item(pattern=r"^[a-z][a-z0-9-]{0,30}[a-z0-9]$"))
    description: str = nonempty()
    # Nothing writes `board` today, so its position is free (see the module docstring).
    #
    # The exit axis reuses `Area`'s vocabulary rather than inventing words:
    #   active   in progress
    #   paused   not for now — reversible. Without it people use archived as a
    #            pause, so an irreversible door gets used as a reversible one,
    #            which is more dangerous than having no door
    #   archived an exit state, not a deletion: the declaration remains and
    #            `project://<slug>` still reads. What disappears is its place in the
    #            closed set. There is no un-archive path — a reversible terminal
    #            state is not terminal
    #
    # `transition_only` rather than `founder_only`: project is the only declaration
    # citizen that can be created from the public side, with three creation entry
    # points and no closing one, which is not conservatism but an amputation. And
    # it is stricter than founder_only — `@write` can never touch it; only those
    # three transitions can.
    status: str = transition_only("active", choices=("active", "paused", "archived"))
    board: str | None = field(pattern=r"^[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$")
    context: dict = context_config_field(factory=lambda: __import__(
        "domain").default_context_config(memory_scopes=("project",),
                                           desk_policy="explicit-refs",
                                           notebook_policy="explicit-refs",
                                           inheritance=("goals",)))
    # Which Project-dimension capabilities this project carries. Separate from
    # `context` on purpose: this says what the project *has*, context says what
    # of it travels into a given pack. See `project/components.py`.
    #
    # `| None` so that absence stays legal and means "never narrowed" — the
    # declaration files, and any row written before this field existed, are
    # complete projects, not broken ones, and reading either gives back the
    # default. An explicit `null` is different and is bad data, the same way an
    # explicit `goals: []` is: it is neither a declaration nor the absence of
    # one, and the invariant below rejects it.
    components: dict | None = components_field()
    owner_ref: str = server_managed("principal://founder", pattern=r"^principal://[a-z][a-z0-9-]*$")
    revision: int = server_managed(1, minimum=1)
    created_at: str = server_managed()
    updated_at: str = server_managed()

    @invariant
    def components_are_valid(self):
        """Reject declarations that pass shape checks but violate the contract."""
        from project.components import ComponentsConfig, ComponentsContractError
        try:
            ComponentsConfig.from_mapping(self.components)
        except ComponentsContractError as error:
            assert False, str(error)

    @invariant
    def context_is_valid(self):
        """Reject configurations that pass shape checks but violate host policy."""
        from domain import ContextConfig, ContextContractError
        try:
            ContextConfig.from_mapping(self.context, host_kind="project")
        except ContextContractError as error:
            assert False, str(error)

    @classmethod
    def normalized(cls):
        """Return the stable read projection without consulting an archive."""
        out = []
        for raw in sorted(cls.rows(), key=lambda row: row.get("slug") or ""):
            row = dict(raw)
            row["board"] = row.get("board") or row.get("slug")
            row["description"] = (row.get("description") or "").strip()
            row["goals"] = list(row.get("goals") or [])
            row["members"] = list(row.get("members") or [])
            out.append(row)
        return out

    @classmethod
    def refs(cls, *, include_retired=False):
        """The live `project://<slug>` closed set, for other domains' foreign-key checks.

        `active` only. A closed set is the option set an agent chooses from, not an
        archive for a person to browse. One function answering both collapses "does
        this project still exist" and "should new things still go into it" into one
        question.

        `paused` is excluded too: pausing means "don't put new things in for now".
        For the archive view pass `include_retired=True`, or call `keys()`.
        """
        slugs = cls.keys() if include_retired else cls.keys(status="active")
        return {"project://%s" % slug for slug in slugs}

    @invariant
    def area_must_be_active(self):
        """A project must belong to an active area: an unowned project is an attention
        black hole.

        This checks a string closed set rather than a live reference, deliberately
        unlike `Goal.area`. Goal and Area are parent and child inside one domain, so
        a live reference is right there. Project references another domain's Area,
        and a live reference would make `project` depend on `goal` at import time —
        import-time coupling between citizens costs more than it returns. Cross-domain
        references check a closed set; in-domain references use a live reference.
        """
        from goal.model import Area
        active = Area.keys(status="active")
        assert self.area in active, \
            "area '%s' 不在 active 领域闭集(允许 %s)" % (self.area, sorted(active))

    @invariant
    def goals_must_be_active(self):
        """Served goals must all be in the active closed set. Many-to-many, may cross areas,
        and optional."""
        if not self.goals:
            return                              # a maintenance project has an area but no goals
        from goal.model import Goal
        active = set(Goal.keys(status="active"))
        bad = [g for g in self.goals if g not in active]
        assert not bad, "goals 不在 active 目标闭集:%s(允许 %s)" % (bad, sorted(active))
