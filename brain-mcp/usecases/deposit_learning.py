"""Use case: deposit learning back into project memory/resources."""

import scope as SCOPE
import project_scope as P
import reflux as REFLUX
import memory_tools as MEMORY
import resource_tools as RESOURCES


async def run(io, content, role=None, title=None, project=None, board=None,
              destination=None, path=None, domain=None, ctx=None):
    sc = await P.resolve(ctx, project=project, board=board)
    if "error" in sc:
        return sc
    # Learning reflux is a *write*: it deposits something into a project's
    # memory. Without a visibility check, just knowing a project's slug
    # would be enough to write into someone else's project memory -- and
    # since memory gets read back into prompts by later sessions, that is
    # a direct path from "write" to "influencing someone else's agent".
    err = await SCOPE.check(io, sc["board"], "learn_deposit")
    if err:
        return err
    dest = (destination or "project-memory").strip().lower().replace("_", "-")
    slug = sc["board"]
    if dest in ("project-memory", "memory"):
        result = await io(REFLUX.deposit, content, slug=slug, role=role, title=title,
                          principal=SCOPE.viewer())
    elif dest in ("project-doc", "project-docs"):
        result = await io(RESOURCES.write_project, slug, content, kind="docs",
                          path=path, title=title, source="learn_deposit")
    elif dest in ("project-note", "project-notes"):
        result = await io(RESOURCES.write_project, slug, content, kind="notes",
                          path=path, title=title, source="learn_deposit")
    elif dest in ("project-resource", "project-resources"):
        result = await io(RESOURCES.write_project, slug, content, kind="resources",
                          path=path, title=title, source="learn_deposit")
    elif dest in ("resource", "common-resource"):
        result = await io(RESOURCES.write_common, content, domain=domain,
                          path=path, title=title, source=f"learn_deposit:{slug}")
    elif dest in ("global-note", "global-memory"):
        result = await io(MEMORY.write, content, scope="global", title=title)
    else:
        return {"error": f"unknown destination:{destination}"}
    return {"project": slug, "destination": dest, **result}
