"""brain-mcp - learn_api: the LEARN vertical slice (L2 intent layer; see
docs/design/interaction-alignment.md sec 9).

Closes the learning loop back into the brain (portable) whenever a mouth
is attached to a hand, rather than locking it into local CC state.
learn_deposit is a thin wrapper over reflux (L3). Registered on both the
hand and cockpit surfaces, since any session should be able to reflux.
"""
from mcp.server.fastmcp import Context

import mutation_contract as MUTATION


def register(mcp, *, io, persona=None):
    @mcp.tool()
    async def learn_deposit(content: str, role: str | None = None, title: str | None = None,
                            project: str | None = None, board: str | None = None,
                            destination: str | None = None, path: str | None = None,
                            domain: str | None = None,
                            ctx: Context | None = None) -> dict:
        """Reflux a piece of high-value learning back into the brain.

        Default destination=project-memory: writes through the Memory
        domain into Storage `project.memory`, and is queued for the
        weekly reflect pass.

        Can be routed explicitly instead:
        - project-doc / project-note / project-resource -> Storage
          `project.{docs,notes,resources}`
        - resource / common-resource -> Storage `resource.common/<domain>`
        - global-note -> Storage `memory.global` (not the Provider's
          private MEMORY.md/USER.md)

        The body only ever lands through Brain's business gate, at an
        authority addressed by the Storage Catalog; it never writes to
        the Hermes Provider Home, and never grows a second memory store
        inside a project repo.
        `role` = the role/seat this learning belongs to (i.e. the
        assignee of the card you're working on, e.g. 'dev') -- the
        weekly reflect pass uses this to sink reusable practices into
        **that role's own skill**. Destinations other than
        project-memory are not queued for reflect."""
        import deposit_learning
        return await MUTATION.execute_async(
            "learn_deposit", deposit_learning.run, io, content, role=role, title=title,
            project=project, board=board, destination=destination, path=path, domain=domain,
            ctx=ctx)
