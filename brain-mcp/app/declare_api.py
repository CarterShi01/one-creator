"""Explicit MCP declaration controllers.

This is the controller boundary for declaration writes.  It delegates to
``oc_app`` use cases through :mod:`oc_app_bridge`; approval, audit and MCP
schema stay owned by Brain.  The retired bus/applier implementation is not a
runtime dependency and is retained only as a differential-test oracle until
its old source tree can be removed.
"""
from __future__ import annotations   # deferred annotation evaluation
# lets a selftest with no MCP package installed still import this module

import os
import sys

try:
    from mcp_compat import Context
except ModuleNotFoundError:          # the selftest environment has no MCP package
    Context = object

_HERE = os.path.dirname(os.path.abspath(__file__))
_BRAIN = os.path.dirname(_HERE)
_REPO = os.path.dirname(_BRAIN)
if _BRAIN not in sys.path:
    sys.path.insert(0, _BRAIN)
import _paths  # noqa: F401,E402
import mutation_contract as MUTATION  # noqa: E402
import oc_app_bridge  # noqa: E402


def team_upsert(scope, name, body, intent_id=None,
                approval_ref=None, approval_choice=None, approval_source=None,
                approval_binding=None):
    """Creates or edits one team or capability declaration.

    scope=role writes the roster file; scope=resource is a compatibility
    facade writing the capability catalog file. Until capability has its
    own independent domain contract, no bare capability-upsert tool is
    added — that would create a second source of truth with a mutation
    but no backing domain.

    body is that entry's own YAML mapping body, excluding name, since
    name comes from a separate parameter. After writing, roster
    validation runs, and a failure rolls back the whole file and raises
    — safety here doesn't come from refusing the write, it comes from
    the existing as-code validation gate.
    """
    command = {"scope": scope, "name": name, "body": body}
    with MUTATION.optional_approval_context(approval_ref, approval_choice, approval_source,
                                            approval_binding):
        MUTATION.consume_explicit_approval("team_upsert", command, [f"team://{scope}/{name}"])
        return MUTATION.execute("team_upsert", oc_app_bridge.team_declaration_mutation,
                                scope, name, body, intent_id)


def _declared_tools(domain):
    """Which of one domain's writes belong on the tool surface.

    Read from the derived catalog, never listed here. `persona.DECLARE` is
    already `mutation_tools(domains={project, team, goal})`, so a hand-written
    twin at this end would be a second source for a single fact — and the two
    diverge the moment a citizen grows a write: persona has it, the registry
    does not, `server.py`'s registry/wire reconciliation finds one missing, and
    Brain refuses to start. The cost of that shape is not a missing tool. It is
    that the whole process stops, at startup, nowhere near the line responsible,
    and everything that has to boot Brain to be rebuilt stops with it.

    Both ends now read the same catalog, so a new write appears on both or on
    neither.
    """
    import disclosure_catalog
    return set(disclosure_catalog.mutation_tools(domains={domain},
                                                 command_exposure="l3"))


_GOAL_TOOLS = frozenset({"goal_upsert", "area_upsert", "focus_update", "goal_context_update"})
_PROJECT_OC_APP_TOOLS = frozenset({"project_upsert", "project_components_update",
                                   "project_context_update"})


async def _goal_mutation(io, name, command, *, approval_ref=None, approval_choice=None,
                         approval_source=None, approval_binding=None):
    """Run one explicit Goal controller facade through the migrated use case."""
    return await io(oc_app_bridge.goal_declaration_mutation, name, command,
                    approval_ref=approval_ref, approval_choice=approval_choice,
                    approval_source=approval_source, approval_binding=approval_binding)


async def _project_mutation(io, name, command, *, approval_ref=None, approval_choice=None,
                            approval_source=None, approval_binding=None):
    """Run one explicit Project controller facade through the migrated use case."""
    return await io(oc_app_bridge.project_declaration_mutation, name, command,
                    approval_ref=approval_ref, approval_choice=approval_choice,
                    approval_source=approval_source, approval_binding=approval_binding)


def register(mcp, *, io, persona=None):
    async def team_upsert_tool(scope: str, name: str, body: str,
                               approval_ref: str | None = None,
                               approval_choice: str | None = None,
                               approval_source: str | None = None,
                               approval_binding: str | None = None,
                               ctx: Context | None = None) -> dict:
        """Creates or edits a team or capability declaration. scope=role writes
the roster; scope=resource writes the capability catalog."""
        return await io(team_upsert, scope, name, body, None, approval_ref,
                        approval_choice, approval_source, approval_binding)

    # the framework reads the function name at decoration time; it
    # must be renamed before registration
    team_upsert_tool.__name__ = "team_upsert"
    mcp.tool()(team_upsert_tool)

    # Goal and the public Project declaration tools deliberately use explicit
    # Host facades.  Their business implementation already lives in oc_app;
    # keeping their schema/registration in Citizen reflection would make the
    # old Manager a permanent protocol authority.  Do not consolidate these
    # functions into a generic name→method reflector: their signatures are the
    # frozen MCP contract and must stay visible at this boundary.
    goal_tools = _declared_tools("goal")
    if goal_tools != _GOAL_TOOLS:
        raise RuntimeError("Goal declaration catalog drift: %s" % sorted(goal_tools ^ _GOAL_TOOLS))

    async def goal_upsert(slug: str, why: str, area: str | None = None,
                          title: str | None = None, horizon: str | None = None,
                          success: list[str] | None = None,
                          expected_revision: int | None = None,
                          approval_ref: str | None = None, approval_choice: str | None = None,
                          approval_source: str | None = None, approval_binding: str | None = None,
                          ctx: Context | None = None) -> dict:
        """Create or revise a finite Goal under CAS; budget and status are human-owned."""
        del ctx
        return await _goal_mutation(io, "goal_upsert", {
            "slug": slug, "why": why, "area": area, "title": title, "horizon": horizon,
            "success": success, "expected_revision": expected_revision},
            approval_ref=approval_ref, approval_choice=approval_choice,
            approval_source=approval_source, approval_binding=approval_binding)

    async def area_upsert(slug: str, why: str, title: str | None = None,
                          standard: str | None = None, objects: list[str] | None = None,
                          expected_revision: int | None = None,
                          approval_ref: str | None = None, approval_choice: str | None = None,
                          approval_source: str | None = None, approval_binding: str | None = None,
                          ctx: Context | None = None) -> dict:
        """Create or revise an Area under CAS; budget and status are human-owned."""
        del ctx
        return await _goal_mutation(io, "area_upsert", {
            "slug": slug, "why": why, "title": title, "standard": standard, "objects": objects,
            "expected_revision": expected_revision}, approval_ref=approval_ref,
            approval_choice=approval_choice, approval_source=approval_source,
            approval_binding=approval_binding)

    async def focus_update(main_thread: str | None = None, week_top: list[str] | None = None,
                           not_doing: list[str] | None = None,
                           approval_ref: str | None = None, approval_choice: str | None = None,
                           approval_source: str | None = None, approval_binding: str | None = None,
                           ctx: Context | None = None) -> dict:
        """Update the founder-owned current focus document."""
        del ctx
        return await _goal_mutation(io, "focus_update", {
            "main_thread": main_thread, "week_top": week_top, "not_doing": not_doing},
            approval_ref=approval_ref, approval_choice=approval_choice,
            approval_source=approval_source, approval_binding=approval_binding)

    async def goal_context_update(slug: str, context: dict, expected_revision: int,
                                  approval_ref: str | None = None, approval_choice: str | None = None,
                                  approval_source: str | None = None, approval_binding: str | None = None,
                                  ctx: Context | None = None) -> dict:
        """Replace one Goal Context policy under CAS."""
        del ctx
        return await _goal_mutation(io, "goal_context_update", {
            "slug": slug, "context": context, "expected_revision": expected_revision},
            approval_ref=approval_ref, approval_choice=approval_choice,
            approval_source=approval_source, approval_binding=approval_binding)

    for tool in (goal_upsert, area_upsert, focus_update, goal_context_update):
        mcp.tool()(tool)

    project_tools = _declared_tools("project")
    project_cutover = project_tools & _PROJECT_OC_APP_TOOLS
    if project_cutover != _PROJECT_OC_APP_TOOLS:
        raise RuntimeError("Project declaration catalog drift: %s" %
                           sorted(project_cutover ^ _PROJECT_OC_APP_TOOLS))

    async def project_upsert(slug: str, description: str | None = None, title: str | None = None,
                             category: str | None = None, division: str | None = None,
                             area: str | None = None, goals: list[str] | None = None,
                             members: list[str] | None = None,
                             expected_revision: int | None = None,
                             approval_ref: str | None = None, approval_choice: str | None = None,
                             approval_source: str | None = None, approval_binding: str | None = None,
                             ctx: Context | None = None) -> dict:
        """Create or revise a Project declaration under CAS."""
        del ctx
        return await _project_mutation(io, "project_upsert", {
            "slug": slug, "description": description, "title": title, "category": category,
            "division": division, "area": area, "goals": goals, "members": members,
            "expected_revision": expected_revision}, approval_ref=approval_ref,
            approval_choice=approval_choice, approval_source=approval_source,
            approval_binding=approval_binding)

    async def project_components_update(slug: str, components: dict, expected_revision: int,
                                        approval_ref: str | None = None, approval_choice: str | None = None,
                                        approval_source: str | None = None, approval_binding: str | None = None,
                                        ctx: Context | None = None) -> dict:
        """Replace Project components under CAS."""
        del ctx
        return await _project_mutation(io, "project_components_update", {
            "slug": slug, "components": components, "expected_revision": expected_revision},
            approval_ref=approval_ref, approval_choice=approval_choice,
            approval_source=approval_source, approval_binding=approval_binding)

    async def project_context_update(slug: str, context: dict, expected_revision: int,
                                     approval_ref: str | None = None, approval_choice: str | None = None,
                                     approval_source: str | None = None, approval_binding: str | None = None,
                                     ctx: Context | None = None) -> dict:
        """Replace Project Context policy under CAS."""
        del ctx
        return await _project_mutation(io, "project_context_update", {
            "slug": slug, "context": context, "expected_revision": expected_revision},
            approval_ref=approval_ref, approval_choice=approval_choice,
            approval_source=approval_source, approval_binding=approval_binding)

    for tool in (project_upsert, project_components_update, project_context_update):
        mcp.tool()(tool)

    # The declaration catalog exposes only the three explicit Project commands
    # above. Hidden legacy lifecycle methods remain in the old source solely as
    # retirement inventory until their terminal product decision is made; they
    # are not registered by this application.
    # team is deliberately not registered through the reflector here:
    # its two typed writes are marked internal exposure, never reaching
    # the tool surface — the only verb exposed on the hand surface is
    # the hand-written facade below


def selftest():
    """Offline contract test for the explicit controller facades."""
    ok = []

    def chk(d, c, got=None):
        print(("  ✓ " if c else "  ✗ ") + d + ("" if c else f"  | got: {got!r}"))
        ok.append(bool(c))

    import inspect as _inspect
    try:
        # The Team declaration adapter remains a compatibility bridge while
        # Team's storage migration is in progress.  Its validation guarantee
        # remains part of the public controller contract.
        oc_app_bridge.team_declaration_mutation(
            "resource", "selftest-declare-skill", "description: 缺 labels 的条目\n")
        chk("team 改动过不了 validate_roster 时应拒", False)
    except Exception:
        chk("team 改动过不了 validate_roster 时应拒", True)

    # Signature-as-gate. Register onto a tiny probe and inspect the actual
    # public facade functions. This protects the wire boundary without using a
    # legacy Manager or Citizen reflection as the source of truth.
    class _ToolProbe:
        def __init__(self):
            self.tools = {}

        def tool(self):
            def decorate(fn):
                self.tools[fn.__name__] = fn
                return fn
            return decorate

    probe = _ToolProbe()
    register(probe, io=lambda *_args, **_kwargs: None)
    chk("Goal/Project 声明工具由显式 facade 注册",
        _GOAL_TOOLS | _PROJECT_OC_APP_TOOLS <= set(probe.tools), sorted(probe.tools))
    for _name, _forbidden in (("goal_upsert", {"budget", "status"}),
                              ("area_upsert", {"budget", "status"}),
                              ("project_upsert", {"exposure"})):
        _props = set(_inspect.signature(probe.tools[_name]).parameters)
        chk("%s 显式 facade 里没有 %s" % (_name, "/".join(sorted(_forbidden))),
            not (_props & _forbidden), sorted(_props))

    print(f"\ndeclare_api selftest: {sum(ok)} 过 · {len(ok) - sum(ok)} 败")
    return all(ok)


if __name__ == "__main__":
    sys.exit(0 if selftest() else 1)
