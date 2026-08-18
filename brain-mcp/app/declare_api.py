"""brain-mcp - declare_api: declaration-layer write tools, filling a gap
an earlier functional-parity decision left open on the tunnel path.

Why this is needed: an earlier decision granted functional parity,
letting the public side create projects and edit team declarations, but
that chain went through the bus as an intent, consumed by the apply-use-
case module. Once the tunnel became the primary path calling brain-mcp
directly, those two capabilities simply didn't exist on the MCP tool
surface — brain-mcp had memory writes, squad management, and plan
commits, but nothing for "create a project" or "edit a team
declaration." Without filling that gap, the earlier parity decision
would have quietly failed to hold on the new primary path.

The implementation isn't rewritten: both tools call the same apply-use-
case functions directly — everything that should already be there is
already there (writing the declaration layer to disk, checking category
and division against their value ranges, protecting the one-way
exposure gate, running roster validation on a team change with a full-
file rollback on failure, comment-preserving text surgery, regenerating
derived views). The bus path and the tunnel path share the exact same
applier, so the two paths can never drift apart.

A cockpit-surface tool — editing the team and project rosters is a
governance action, and doesn't enter the hand-surface blindness set.

"""
from __future__ import annotations   # deferred annotation evaluation
# lets a selftest with no MCP package installed still import this module

import os
import sys

try:
    from mcp.server.fastmcp import Context
except ModuleNotFoundError:          # the selftest environment has no MCP package
    Context = object

_HERE = os.path.dirname(os.path.abspath(__file__))
_BRAIN = os.path.dirname(_HERE)
_REPO = os.path.dirname(_BRAIN)
if _BRAIN not in sys.path:
    sys.path.insert(0, _BRAIN)
import _paths  # noqa: F401,E402
import mutation_contract as MUTATION  # noqa: E402


def _appliers():
    """Lazily wires the applier and ingress-validation modules. Returns the
    appliers module and the ingress module.

    Both modules were moved out of an older location into brain-mcp
    itself — the applier and the intent-validation logic — and the
    manual path-insertion hack that used to point at their old location
    disappeared along with the move, since the standard flat import
    resolves them directly now. The lazy import is kept: a selftest
    environment may not have every dependency installed.
    """
    import declare
    return declare._appliers()



def team_upsert(scope, name, body, intent_id=None,
                approval_ref=None, approval_choice=None, approval_source=None):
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
    import declare
    with MUTATION.optional_approval_context(approval_ref, approval_choice, approval_source):
        return MUTATION.execute("team_upsert", declare.team_upsert, scope, name, body,
                                intent_id)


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


def register(mcp, *, io, persona=None):
    async def team_upsert_tool(scope: str, name: str, body: str,
                               approval_ref: str | None = None,
                               approval_choice: str | None = None,
                               approval_source: str | None = None,
                               ctx: Context | None = None) -> dict:
        """Creates or edits a team or capability declaration. scope=role writes
the roster; scope=resource writes the capability catalog."""
        return await io(team_upsert, scope, name, body, None, approval_ref,
                        approval_choice, approval_source)

    # the framework reads the function name at decoration time; it
    # must be renamed before registration
    team_upsert_tool.__name__ = "team_upsert"
    mcp.tool()(team_upsert_tool)

    # goal and area are now registered through the GoalManager
    # reflector instead of by hand
    #
    # tool names, schemas, and behavior are unchanged byte for byte — an
    # equivalence proof watches every detail in a dedicated selftest:
    # the parameter set, the absence of budget/status, area as a closed
    # enum of active areas, the approval triplet.
    #
    # team still goes through the hand-written registration above, since
    # its citizen hasn't migrated yet — this migration touched project
    # only. Once team migrates too, this entire registration function
    # collapses into a single reflector call
    import citizen_reflect as reflect
    from goal.manager import GoalManager
    from project.manager import ProjectManager
    reflect.register_tools(mcp, GoalManager, io=io, only=_declared_tools("goal"))
    reflect.register_tools(mcp, ProjectManager, io=io, only=_declared_tools("project"))
    # team is deliberately not registered through the reflector here:
    # its two typed writes are marked internal exposure, never reaching
    # the tool surface — the only verb exposed on the hand surface is
    # the hand-written facade below


def selftest():
    """Offline selftest: team still goes through the applier, the three bus
adapters only forward to the citizen layer, and the reflected shape is
correct."""
    ok = []

    def chk(d, c, got=None):
        print(("  ✓ " if c else "  ✗ ") + d + ("" if c else f"  | got: {got!r}"))
        ok.append(bool(c))

    # The reconciliation `server.py` performs at startup, done here without
    # starting anything. Every tool the disclosure catalog says this domain
    # puts on the surface must be one the reflector will actually bind; a name
    # the reflector drops (unimplemented, `internal` exposure, or an addressed
    # read) is one persona expects and the registry will not have.
    #
    # This runs offline on purpose. The real check needs the MCP dependency and
    # so only fires where Brain can boot — which is exactly the machine that
    # then cannot boot it. `tool_specs` needs nothing, so the same judgment is
    # available on any machine, before the failure has anywhere to hide.
    import citizen_reflect as _reflect
    from goal.manager import GoalManager as _Goal
    from project.manager import ProjectManager as _Project
    for _domain, _manager in (("goal", _Goal), ("project", _Project)):
        _declared = _declared_tools(_domain)
        _bindable = {s["name"] for s in _reflect.tool_specs(_manager, only=_declared)}
        chk("%s:声明要上面的写口,反射都绑得出来" % _domain, _bindable == _declared,
            sorted(_declared - _bindable))

    A, I = _appliers()
    # watches for "not a second implementation" — this assertion's
    # intent hasn't changed, only where it looks has moved along with
    # the migration.
    #
    # a module rename from apply to appliers once made this assertion
    # fail honestly, which was the correct outcome. Once goal/area's
    # applier moved into the manager module, this assertion split into
    # two parts: it still watches project and team living in the same
    # appliers module; and it now watches goal/area's bus adapters
    # forwarding to the citizen layer rather than carrying their own
    # second implementation — judged by those two adapters never
    # containing the disk-writing helper directly
    chk("team 仍复用同一份 applier(不是第二份实现)",
        A._apply_team.__module__ == "appliers", A._apply_team.__module__)

    import inspect as _inspect
    # team's adapter forwards to the citizen layer too now, folded
    # into this same gate.
    #
    # the criterion changed from counting four literal invoke() calls to
    # checking that all four adapters route through a shared rejection-
    # translation helper before calling invoke — once four inline
    # exception-translation blocks were consolidated into one shared
    # function, the call shape changed so invoke no longer appears
    # immediately followed by parentheses. A count-based assertion drifts
    # with every refactor; what should be watched is the property itself:
    # no adapter carries its own disk-writing logic, and all four forward
    # to the citizen layer
    _bus = "".join(_inspect.getsource(fn) for fn in
                   (A._apply_goal_intent, A._apply_area_intent, A._apply_project_intent,
                    A._apply_team, A._team_scopes))    # the scope-to-
                    # operation-name table lives in _team_scopes
    chk("goal/area/project/team 的 bus 适配器只转调公民,不自带落盘实现",
        "_upsert_yaml_entry" not in _bus
        and _bus.count("_as_rejected(") == 4 and _bus.count(".invoke") == 4
        and all(n in _bus for n in ("goal_upsert", "area_upsert", "project_upsert",
                                    "role_upsert", "resource_upsert")))

    # project's end-to-end landing test moved along with its
    # implementation. An older block called an upsert function directly,
    # writing to the real declaration layer and rolling back — that
    # function no longer lives here. Landing behavior is now covered by
    # a separate equivalence proof (byte-for-byte parity across eight
    # declaration files), with shape covered by the reflection assertion
    # below. team's own landing test is kept, since its citizen hasn't
    # migrated yet and that gate still belongs here
    try:
        team_upsert("resource", "selftest-declare-skill", "description: 缺 labels 的条目\n")
        chk("team 改动过不了 validate_roster 时应拒", False)
    except I.Rejected:
        chk("team 改动过不了 validate_roster 时应拒", True)

    # signature-as-gate
    # guards interface shape, not behavior: if a non-writable field were
    # ever added to a signature, this line of defense would break
    # immediately. These shapes are now structurally guaranteed by a
    # field decorator instead, so the assertion moved from checking a
    # function's own signature to checking the reflected schema
    reflect_gate = os.path.join(_BRAIN, "tests", "selftest_goal_reflect.py")
    chk("形状闸已移交 selftest_goal_reflect(文件在,不许被顺手删)",
        os.path.isfile(reflect_gate), reflect_gate)

    import citizen_reflect as _reflect
    from goal.manager import GoalManager as _GM
    from project.manager import ProjectManager as _PM
    for _mgr, _name, _forbidden in ((_GM, "goal_upsert", {"budget", "status"}),
                                    (_GM, "area_upsert", {"budget", "status"}),
                                    (_PM, "project_upsert", {"exposure"})):
        _props = set(_reflect.tool_specs(_mgr, only={_name})[0]["inputSchema"]["properties"])
        chk("%s 反射出的 schema 里没有 %s" % (_name, "/".join(sorted(_forbidden))),
            not (_props & _forbidden), sorted(_props))

    print(f"\ndeclare_api selftest: {sum(ok)} 过 · {len(ok) - sum(ok)} 败")
    return all(ok)


if __name__ == "__main__":
    sys.exit(0 if selftest() else 1)
