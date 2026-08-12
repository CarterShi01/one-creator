"""brain-mcp · squad_api -- centralized read/write for each project's
squad.

squad = "which resources (profile/skill/mcp/plugin) this hand has
enabled for this project." The source of truth is addressed by slug
through the Storage Catalog's `project.squad`; a hand reads it by slug
through brain-mcp and materializes it into a platform-native visible
location -- this holds even when **the hand and the brain run on
different machines**, and even when **the project isn't a git repo**;
after a session drops or a machine changes, pulling by slug restores
it.

squad is **runtime state, and never enters the as-code roster.yaml**
(roster = the source of truth for the team pool; squad = who's enabled
for this specific project). Cockpit-side registration (/team
enable/disable is a founder action; this doesn't break the worker's
9-intent blindness).
"""
from __future__ import annotations   # deferred annotation evaluation -> lets a selftest without mcp still import this module

import os

import projects_registry as REG
import project_scope as P

try:
    from mcp.server.fastmcp import Context   # type annotation only; inside the container FastMCP resolves this for ctx injection
except ModuleNotFoundError:                  # selftest environment has no mcp (no tool registration, pure functions only)
    Context = object

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None

# resource kinds a hand can toggle (cli=shared state, toolset=Hermes-native, neither is a hand-side toggle).
KINDS = {"profile": "profiles", "skill": "skills", "mcp": "mcp", "cc-plugin": "plugins"}
_EMPTY = {"profiles": [], "skills": [], "mcp": [], "plugins": []}


def _read(slug):
    """Reads squad.yaml -> enabled dict (missing file/missing section -> empty set)."""
    path = REG.squad_path(slug)
    data = {}
    if yaml and os.path.isfile(path):
        try:
            with open(path, encoding="utf-8") as f:
                data = yaml.safe_load(f) or {}
        except (OSError, yaml.YAMLError):
            data = {}
    enabled = (data.get("enabled") or {}) if isinstance(data, dict) else {}
    return {k: list(enabled.get(k) or []) for k in _EMPTY}


def _write(slug, enabled):
    """Writes back to Storage's `project.squad` through the Project registry port."""
    path = REG.squad_path(slug)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    header = ("# OC project squad (brain-mcp/squad_api.py, ADR 0039)\n"
              "# 本项目手上开了哪些资源(运行态,按 slug,脑侧权威;手经 brain-mcp 物化)。\n")
    body = yaml.safe_dump({"enabled": enabled}, allow_unicode=True, sort_keys=True) \
        if yaml else ""
    with open(path, "w", encoding="utf-8") as f:
        f.write(header + body)


def register(mcp, *, io, persona=None):
    @mcp.tool()
    async def squad_get(project: str | None = None, ctx: Context | None = None) -> dict:
        """Reads this project's squad: returns which profile/skill/mcp/plugin
        this hand should have enabled.
        The source of truth is stored brain-side by slug
        (`projects/<slug>/squad.yaml`); a hand pulls it by slug on
        SessionStart and materializes it to a platform-visible location
        -> recoverable across session drops and machine changes. slug:
        an explicit project= is the primary path; older clients can
        fall back to launch-directory detection (roots, now
        deprecated)."""
        slug = await P.slug_only(ctx, project=project)
        if not slug:
            return {"error": "no project resolved:请显式传 project=(roots 自动探测已随 MCP SEP-2577 废弃,仅作兜底)"}
        # configured = squad.yaml already exists (the user has
        # enabled something before). When unconfigured, the hand-side
        # sync should be a no-op, so "never declared" isn't misread as
        # "explicitly empty squad." Once anything has ever been
        # enabled, configured=True permanently.
        return {"slug": slug, "enabled": _read(slug),
                "configured": os.path.isfile(REG.squad_path(slug))}

    @mcp.tool()
    async def squad_set(project: str | None = None, kind: str = "profile",
                        enable: list[str] | None = None, disable: list[str] | None = None,
                        ctx: Context | None = None) -> dict:
        """Modifies this project's squad: adds or removes resources from this
        project's "enabled" set (brain-side is authoritative,
        idempotent).
        kind is one of {profile, skill, mcp, cc-plugin} (cli/toolset
        are not hand-side toggles and aren't accepted here).
        "Writing to the brain" persists immediately and is visible to
        any hand reading the same slug (so no separate /team save is
        needed). Hand-side materialization (repository <-> visible
        location) is performed by the adapter after this call, based on
        the returned enabled set."""
        if kind not in KINDS:
            return {"error": f"kind '{kind}' 非法(应 {sorted(KINDS)});cli/toolset 不在手侧 toggle"}
        slug = await P.slug_only(ctx, project=project)
        if not slug:
            return {"error": "no project resolved:请显式传 project=(roots 自动探测已随 MCP SEP-2577 废弃,仅作兜底)"}
        key = KINDS[kind]
        enabled = _read(slug)
        cur = enabled[key]
        for n in (enable or []):
            if n and n not in cur:
                cur.append(n)
        if disable:
            dset = set(disable)
            cur = [n for n in cur if n not in dset]
        enabled[key] = sorted(cur)
        _write(slug, enabled)
        # triggered dynamically: the project dropdown reflects which profiles are enabled in which project squads -> a profile change immediately re-materializes the webui view.
        if kind == "profile":
            try:
                import projects_sync
                projects_sync.materialize_views()
            except Exception:
                pass   # a materialization failure must never block the squad write (self-heals on the next sync / install-team run)
        return {"slug": slug, "kind": kind, "enabled": enabled}
