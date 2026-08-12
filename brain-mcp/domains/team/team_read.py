"""brain-mcp - domains/team/team_read: the Pattern-A "resource center"
read-only team surface (formerly team_api.register_read).

Team itself is a kind of resource: **read-only team consultation**
(team_surface / team_roster / team_resources) = **readable by any
hand** -- reading the roster / resource candidates is not on the
execution path, so it doesn't violate blindness (that rule protects the
narrowing that happens while working a card, not a ban on reading team
truth).
This is a thin wrapper over the L3 adapter layer (team_tools / routing);
it **never touches hermes_cli**.
The write / orchestration surface has been split out to app/dispatch.py
(a cockpit-only single writer).
"""
import routing as ROUTING
import team_tools as TEAM


def register(mcp, *, io, persona=None):
    """Read-only team consultation -- **readable by any hand**: routing contract / team lookup / resource candidates. Not on the execution path, so it doesn't violate blindness."""
    @mcp.tool()
    def team_surface(project: str | None = None, scope: str | None = None) -> dict:
        """Read-only routing-contract surface (Zone-0, **runs no LLM**):
        returns the **this-project roster (role names + descriptions)**
        so CC's `/team` can read the descriptions with its own model to
        dry-run route a task; once confirmed, writing a WorkItem/Card
        can only go through Brain's `team_commit`.
        Doesn't return or depend on Hermes's private `kanban_decompose`
        prompt; the routing surface *is* the Role descriptions
        themselves.
        If `project` is given, filters by project scope; if `scope` is
        given, narrows further by organization-tree subtree (roster v2
        selector).
        **Read-only, readable by any hand**; **a bare client can call
        it directly, no roots needed.**"""
        if scope and hasattr(TEAM, "scoped_roster"):
            roster = TEAM.scoped_roster(project, scope)
        elif hasattr(TEAM, "project_roster"):
            roster = TEAM.project_roster(project)
        else:
            roster = TEAM._load_roster()
        return ROUTING.routing_surface(roster)

    @mcp.tool()
    def team_roster(role: str | None = None, capability: str | None = None,
                    division: str | None = None, tier: str | None = None,
                    question: str | None = None, manifest: bool = False) -> dict:
        """Query the team (read-only, **readable by any hand**). Three modes
        in one:
        - default / role / capability / division / tier -> **roster
          query** (role x division; role=exact name -> the full
          record; otherwise filters by capability (keyword) / division
          / tier; empty = list everything). Answers "whose job is
          this."
        - `manifest=True` -> **the full team discovery-surface
          projection**: roles + executors (seats) + tools
          (invoke:tool).
        - `question='a one-line intent'` -> **(degraded / offline
          fallback)** keyword/bigram candidate roles plus a
          capability-gap hint. Read-only, never creates a card."""
        if manifest:
            return TEAM.team_manifest()
        if question:
            return TEAM.consult(question)
        return TEAM.roster_query(role=role, capability=capability, division=division, tier=tier)

    @mcp.tool()
    def team_resources(project: str | None = None, hand: str = "cc") -> dict:
        """The **resource candidates** installable in this project
        (skill/mcp/plugin, with descriptions), for `/team`'s
        consultation surface to pick equipment from -- returned through
        brain, so **any project hand can query it** (no dependency on a
        local `team/`; that's what makes "equipment consultation" work
        from inside a project hand). Candidates come from
        `team/core/catalog.yaml`, filtered by `labels.project`/`hand`
        scope (a single source of truth); the hand-side model picks the
        minimal subset based on the descriptions (read-only, this
        doesn't enable anything; actually enabling goes through
        `/team enable`). cli/toolset entries are excluded. **Read-only,
        readable by any hand.**"""
        return TEAM.project_resource_candidates(project, hand)
