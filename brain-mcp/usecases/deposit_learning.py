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
    # 学习回流是**写**:往一个项目的记忆里落东西。不判可见性的话,
    # 知道项目 slug 就能往别人的项目记忆里写 —— 而记忆是会被后续会话读进提示的,
    # 那是一条从"写"到"影响别人的 agent"的路。
    err = await SCOPE.check(io, sc["board"], "learn_deposit")
    if err:
        return err
    dest = (destination or "project-memory").strip().lower().replace("_", "-")
    slug = sc["board"]
    if dest in ("project-memory", "memory"):
        result = await io(REFLUX.deposit, content, slug=slug, role=role, title=title)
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
