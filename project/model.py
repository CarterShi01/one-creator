"""Data interface for the Project domain.

`project/core/*.yaml` is untouched.

Field declaration order is persistence order:

    title · category · area · division · exposure · goals · members · description

`board` comes last because nothing writes it today, so its position is free — but
it must still be declared, or `check()` rejects it as an undeclared field.

Two differences from the other declaration domains:

1. The store is a `YamlDir` — one `<slug>.yaml` per project, so the entry boundary
   is the file boundary. The cost is that hand-written comments are eaten, which is
   a debt rather than a design.
2. `Citizen.upsert` copies the old row and merges, rather than rebuilding the
   record from scratch. Rebuilding silently drops any schema-legal field not on the
   writer's list, so the object model is strictly safer here. Outputs match today;
   once such a field is used, this path keeps it.
"""
import contextvars as _contextvars
import os as _os

from domain import (
    Citizen,
    YamlDir,
    field,
    founder_only,
    invariant,
    item,
    maxlen,
    nonempty,
    transition_only,
)

_SLUG = r"^[a-z0-9](?:[a-z0-9._-]{0,30}[a-z0-9])?$"

# ── Provenance header ───────────────────────────────────────────────────────
#
# Three lines at the top of each declaration file saying who wrote this entry and
# when. They are part of the persisted bytes, so not one character may change.
#
# A contextvar rather than a method parameter: the intent id is not a Project
# field, and putting it in `@write`'s signature would put it in the MCP schema,
# exposing internal provenance to the model. The bus adapter sets it before
# writing; the MCP path does not and falls back to the same defaults as before.
#
# The three lines are themselves a debt: provenance belongs in the
# `mutation_contract` audit, not a file header — on the MCP path it is a constant
# and therefore noise.
PROVENANCE = _contextvars.ContextVar("project_provenance", default=None)


def _header(slug, entry):
    intent = PROVENANCE.get() or {}
    return ("# project/core/%s.yaml — 声明层。本条由**公网意图**落地\n"
            "# (ADR 0071 功能面对等;意图 id=%s 提交于 %s)。\n"
            "# 它在 git 里 —— 有 diff、过 CI、可 revert;exposure 仍只能在私域改。\n"
            % (slug, intent.get("id") or "mcp-project", intent.get("submitted_at") or "?"))


class Project(Citizen,
              store=YamlDir("project/core", key="slug", exclude=("labels",),
                            header=_header, env="OC_PROJECT_CORE"),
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

    @classmethod
    def normalized(cls):
        """Normalized rows in slug order.

        A read projection, not field defaults. The three things normalization adds
        (`board` defaulting to the slug, `description` stripped, `goals`/`members`
        defaulting to `[]`) exist only on the read surface; the write surface keeps
        the original. As field defaults, `to_dict()` would write `members: []` back
        into the declaration file and change the persisted bytes.

        Reuses `project_resolver.project_view()` rather than copying its
        normalization rules. The store-resolved path is passed down so the
        `OC_PROJECT_CORE` redirect reaches all the way.
        """
        import sys as _sys
        from domain.store import REPO as _REPO
        model_dir = _os.path.join(_REPO, "project", "materialize", "model")
        if model_dir not in _sys.path:
            _sys.path.insert(0, model_dir)
        import project_resolver
        return project_resolver.load_projects(core=cls.__store__.path)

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
