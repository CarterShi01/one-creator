"""Operation interface for the Team domain, and the `team-builder` profile definition.

There are two typed writes rather than one, because the two targets are two
different citizens with two different authorities:

    Role      roster.yaml   authority = domain-truth
    Resource  catalog.yaml  authority = capability-catalog

A single `scope` parameter dispatching between them flattens that difference away,
and the base's write kinds are all single-target entry forms — the class-creation
gate requires `parameters == {key} ∪ patch_fields`, so a discriminator has nowhere
to live.

Both underlying writes are `exposure="internal"`, so reflection registers no tool
and the façade stays the only verb on the hand surface: registering both would give
the hand's LLM two verbs for one thing, which is exactly the boundary entropy OC
exists to suppress. The façade is for the older bus route, not a second entrance
for hands.

The read surface goes through ports because the declaration layer may depend only
on stdlib + yaml + domain, while team's read logic (project narrowing, selector
narrowing, routing-surface rendering, candidate matching) currently lives in
brain-mcp. Calling the existing implementation through a port proves the interface
works with zero behavioural risk; moving the implementation comes later.
"""
from domain import (BodyFile, CitizenError, HumanConfirmation, Manager, ValidatorSpec,
                    read, run_script, write)
from team.model import Resource, Role

# ── Post-write validation; the base resolves by name, not a hardcoded path ──
# validate_roster checks schema, selector keys, resource existence, explicit hard
# axes, card ↔ string same-source, acyclic routing and more — stricter than any
# hand-written field allowlist.
ROSTER_VALIDATOR = ValidatorSpec("roster", ("team/materialize/model/validate_roster.py",))
_WRITE_VALIDATORS = (ROSTER_VALIDATOR,)

# After a successful write, refresh only the roster view.
#
# Deliberately not the portal view: besides declarations it aggregates runtime
# state (each profile's pending skills, the suggestion ledger). Regenerating it on
# a machine that cannot reach those sources zeroes out `candidates` and
# `pending_*`. It is refreshed on the host by the installer, not on this path.
_ROSTER_VIEW = "team/materialize/compile/views/gen-roster-view.py"


def _refresh_view():
    run_script(_ROSTER_VIEW)


# ── Ports ───────────────────────────────────────────────────────────────────
# Transitional: the read surface calls brain-mcp's existing implementation, at zero
# behavioural risk, and these go away once the implementation moves.
# The egress port is permanent — egress trimming is brain-mcp's cross-cutting
# security boundary and belongs to no single citizen.
_PORTS = {
    "roster_query": None,               # (role=None) -> dict
    "project_roster": None,             # (slug) -> list[role]
    "scoped_roster": None,              # (slug, scope) -> list[role]
    "routing_surface": None,            # (roster) -> dict
    "resource_candidates": None,        # (project, hand) -> dict
}


def configure_ports(**kw):
    """brain-mcp injects at registration time. This and `_PORTS` go away once the
    implementation moves."""
    _PORTS.update({k: v for k, v in kw.items() if k in _PORTS})


def _port(name):
    port = _PORTS.get(name)
    if port is None:
        raise RuntimeError(
            "%s 端口未注入 —— G2+G3 过渡期读面转调 brain-mcp 既有实现,"
            "声明层不自带第二份(ADR 0103)" % name)
    return port


def _role_titles():
    """The listed instances of `team://roster/{role}`, reproducing the previous order and
    titles: declaration order, unsorted, with the same title format.
    """
    rows = (_port("roster_query")() or {}).get("roles") or []
    return [(r["name"], "Team role · %s" % r["name"]) for r in rows if r.get("name")]


class TeamManager(Manager, owns=[Role, Resource], profile="team-builder", domain="team",
                  manifest={
                      # Only what the class cannot state about itself; anything derivable stays out.
                      "title": "Team",
                      "summary": "Agent 身份、角色路由、能力绑定与 team-owned 内容件的声明域。",
                      "truth_kind": "declaration-yaml",
                      # Body sidecars are not stores and cannot be derived, so they
                      # are registered explicitly; they really are part of the truth.
                      "truth_extra_paths": ["team/core/hands.yaml",   # the engine registry: no citizen of its own
                                            "team/core/roles/*.md",
                                            "team/core/skills/*.md",
                                            "team/core/commands/*.md"],
                      "public_read_boundary": "team/materialize/api.py",
                      "providers": ["brain-mcp/domains/team/team_resources.py"],
                      "api_bindings": ["brain-mcp/app/team_resources_api.py"],
                      "mutation_api_binding": "brain-mcp/app/declare_api.py",
                      "hand": "hermes",
                      "skills": ["team-ops-lifecycle"],
                      "ops": {"checkup": ["python3 team/team-ops/checkup.py"],
                              "materialize": ["bash team/materialize/compile/dispatch.sh"],
                              "validate": ["python3 team/materialize/model/check_api_boundary.py",
                                           "python3 team/team-ops/selftest_schema_coverage.py"]},
                      # The hand-registered façade. Reflection cannot see it (it
                      #   carries a discriminator the class-creation gate cannot
                      #   express) but it is the only verb on the hand surface.
                      #   Leaving it out would stop the manifest from saying who can
                      #   change team's truth.
                      "extra_mutations": [{
                          "name": "team_upsert",
                          "kind": "scoped-upsert",
                          "writes": ["team/core/roster.yaml", "team/core/catalog.yaml"],
                          "write_authorities": {
                              "team/core/catalog.yaml": "capability-catalog"},
                          "forbidden_fields": [],
                          "approval": "explicit-human-confirmation",
                          "tool": "team_upsert",
                          "api_binding": "brain-mcp/app/declare_api.py",
                          "implemented_by": "brain-mcp/app/declare_api.py",   # where def team_upsert lives
                          "command_exposure": "l3",
                          "validate_after": [
                              "python3 team/materialize/model/validate_roster.py"],
                          "status": "implemented",
                          "note": ("门面:按 scope 分派到 role_upsert / resource_upsert "
                                   "两个 internal typed 写。scope=resource 仍是兼容面, "
                                   "待 Capability 有自己的 domain contract 后拆(ADR 0103 B4)。"),
                      }],
                      "commands": [{"name": "team", "purpose": "explicit-domain-entry",
                                    "phases": ["inspect", "consult", "mutate", "discuss"],
                                    "status": "implemented"}],
                      "disclosure_l2": ["team://surface/{project}", "team://roster/{role}",
                                        "team://resources/{project}/{hand}"],
                  }):
    """OC's team declaration domain: role routing identities, the capability catalog, and
    their body sidecars.

    Delivers: draft roster/catalog changes, or the `validate_roster` report after a
    write. Does not touch runtime dispatch, does not edit materialized profiles
    directly, and does not bind unregistered resources around the catalog.
    """

    # ── @read ────────────────────────────────────────────────────────────
    # Definition order load-bears: `resources/list` sorts static addresses in
    #    definition order, then template instances in definition order. Do not
    #    reorder these five methods.
    @read(address="team://roster", name="team-roster",
          title="Team roster", list_title="Team roster", priority=0.7)
    def roster(self):
        """The full role roster, shallow: name/division/hand/description."""
        return _port("roster_query")()

    @read(address="team://surface/{project}", name="team-surface",
          title="Team routing surface", priority=0.7)
    def surface(self, project: str):
        """One project's routing surface: who can take work, and by what description."""
        return _port("routing_surface")(_port("project_roster")(project))

    @read(address="team://surface/{project}/{scope}", name="team-surface-scoped",
          title="Team routing surface (scoped)", priority=0.7)
    def surface_scoped(self, project: str, scope: str):
        """The routing surface narrowed by a selector (e.g. `division ~ engineering`).

        `scope` is a selector expression, not a plain word; an illegal selector
        raises `ValueError`, and that too is part of the surface.
        """
        return _port("routing_surface")(_port("scoped_roster")(project, scope))

    @read(address="team://roster/{role}", name="team-roster-role",
          title="Team role", listing=_role_titles, priority=0.7)
    def role(self, role: str):
        """One role's full declaration, including model/skills/mcp/plugins/toolsets."""
        payload = _port("roster_query")(role=role)
        if payload.get("error"):
            raise KeyError("team://roster/%s" % role)
        return payload

    @read(address="team://resources/{project}/{hand}", name="team-resources",
          title="Team resource candidates", priority=0.7)
    def resources(self, project: str, hand: str):
        """Candidate resources for this project × hand, matching tier priors against selectors."""
        return _port("resource_candidates")(project, hand)

    # ── @write ───────────────────────────────────────────────────────────
    #
    # The five common steps (lock, read old value, text-surgery write, revalidate,
    # whole-file rollback on failure) live in `Citizen.upsert`; a method body
    # carries only domain rules.
    #
    # Both are `exposure="internal"`: off the tool surface, reached only through the
    # façade.
    @write(target=Role, fields=("labels", "model", "description", "bind", "metadata"),
           approval=HumanConfirmation, revalidate=_WRITE_VALIDATORS,
           writes=("team/core/roster.yaml",), exposure="internal")
    def role_upsert(self, name: str, labels: dict | None = None,
                    model: str | None = None, description: str | None = None,
                    bind: list | None = None, metadata: dict | None = None):
        """Create or change a role declaration (team/core/roster.yaml).

        `description` is the sole routing surface — the A2A AgentCard and the Hermes
        routing string both derive from it — and may not be empty.
        """
        if not description and not _row(Role, name):
            raise CitizenError("team 条目缺 description(唯一路由面,派发靠它,不允许空)")
        result = Role.upsert(name, {
            "labels": labels, "model": model, "description": description,
            "bind": bind, "metadata": metadata,
        }, after_write=_refresh_view)
        return {"ok": True, "file": result["file"], "name": name,
                "created": result["created"]}

    @write(target=Resource,
           fields=("labels", "description", "license", "mcp", "command", "hook", "metadata"),
           approval=HumanConfirmation, revalidate=_WRITE_VALIDATORS,
           writes=("team/core/catalog.yaml",), exposure="internal")
    def resource_upsert(self, name: str, labels: dict | None = None,
                        description: str | None = None, license: str | None = None,
                        mcp: dict | None = None, command: dict | None = None,
                        hook: dict | None = None, metadata: dict | None = None):
        """Create or change a capability registration (team/core/catalog.yaml).

        This writes capability-catalog authority, which is not the same thing as the
        roster's domain-truth — a single `scope` parameter flattens that difference
        away.
        """
        if not description and not _row(Resource, name):
            raise CitizenError("team 条目缺 description(唯一路由面,派发靠它,不允许空)")
        result = Resource.upsert(name, {
            "labels": labels, "description": description, "license": license,
            "mcp": mcp, "command": command, "hook": hook, "metadata": metadata,
        }, after_write=_refresh_view)
        return {"ok": True, "file": result["file"], "name": name,
                "created": result["created"]}


def _row(cls, key):
    """Fetch one raw row, not dereferenced. The write path only needs the old value to
    tell a create from an update."""
    return next((r for r in cls.rows() if r.get(cls.__key__) == key), None)
