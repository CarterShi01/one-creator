"""brain-mcp · memory tools — OC's personal-context layer, exposed to CC.

Two federation layers (team/core/skills/oc-memory-tiering.md):
  - OC GLOBAL: Storage `memory.global`; tools write the accumulation inbox there.
    Hermes Provider's native memories/{MEMORY.md,USER.md} are optional curated input,
    read-only to this domain and never the OC Memory authority.
  - PER-PROJECT: Storage `project.memory/<slug>/memory.md`, colocated logically with
    work:// units in the centralized Memory space.

Zone 0: pure plain-md file ops, NO model call. read/search = recall context;
write = accumulate experience (default → the project namespace). Promotion of a
note into the curated MEMORY.md stays a deliberate human/curation step, not a tool
side effect — that's how federated memory stays "reference, never absorb."

After the fresh cutover there is no Provider Home or legacy Project path compatibility branch.
"""
import glob
import os
import re
import time

from ports import PortSet
import memory_space as SPACE
import storage_port

# Human-curated / brain-injected — tools READ but never auto-append.
CURATED = ["MEMORY.md", "USER.md"]
# Tool-written global accumulation (distinct from the curated index).
GLOBAL_INBOX = "global-notes.md"
_PORTS = PortSet()
def register_projects(*, memory_path=None, root=None, list_all=None):
    _PORTS.configure(memory_path=memory_path, root=root, list_all=list_all)


def _projects_root():
    fn = _PORTS.get("root")
    if fn:
        return fn()
    base = os.environ.get("OC_PROJECTS_ROOT")
    if base:
        return os.path.abspath(os.path.expanduser(base))
    return SPACE.root()


def _project_memory_path(slug):
    fn = _PORTS.get("memory_path")
    if fn:
        return fn(slug)
    return os.path.join(SPACE.project_dir(str(slug or "")), "memory.md")


def _list_projects():
    fn = _PORTS.get("list_all")
    if fn:
        return fn()
    return [{"slug": slug} for slug in SPACE.projects()]


def _root():
    """The central Memory root. The function name is kept for older callers, but its semantics have been consolidated into memory_space.root()."""
    return SPACE.root()


def _curated_root():
    """Hermes's native curated root. MEMORY.md/USER.md are federated references and are never migrated into the center."""
    curated = os.environ.get("OC_CURATED_MEMORY_ROOT")
    if curated:
        return os.path.abspath(os.path.expanduser(curated))
    if storage_port.configured():
        return os.path.join(storage_port.provider_home("hermes"), "memories")
    raise RuntimeError(
        "Storage port is not configured; set OC_CURATED_MEMORY_ROOT only for an isolated test")


def _global_files():
    out = []
    for n in CURATED:
        p = os.path.join(_curated_root(), n)
        if os.path.isfile(p):
            out.append((n, p))
    inbox = os.path.join(SPACE.global_dir(), GLOBAL_INBOX)
    if os.path.isfile(inbox):
        out.append((GLOBAL_INBOX, inbox))
    return out


def _project_file(slug, create=False):
    """The project memory file: memory/<slug>/memory.md, in the central Memory space."""
    p = _project_memory_path(slug)
    if create:
        os.makedirs(os.path.dirname(p), exist_ok=True)
    return p


def _rel(path):
    """A stable logical display name that never leaks Storage's physical layering.

    Project Memory is ``<root>/<project>/memory.md`` under the legacy layout, and
    ``<root>/<project>/memory/memory.md`` under Storage; either way it must still display to callers
    as ``<project>/memory.md``. Global is likewise stably displayed as ``_global/...``.
    """
    center = _root()
    curated = _curated_root()
    global_root = SPACE.global_dir()
    if os.path.realpath(path).startswith(os.path.realpath(global_root) + os.sep):
        return os.path.join(SPACE.GLOBAL_SPACE,
                            os.path.relpath(path, global_root)).replace(os.sep, "/")
    for slug in SPACE.projects():
        project_root = SPACE.project_dir(slug)
        if os.path.realpath(path).startswith(os.path.realpath(project_root) + os.sep):
            return os.path.join(slug, os.path.relpath(path, project_root)).replace(os.sep, "/")
    if os.path.realpath(path).startswith(os.path.realpath(center) + os.sep):
        return os.path.relpath(path, center).replace(os.sep, "/")
    if os.path.realpath(path).startswith(os.path.realpath(curated) + os.sep):
        return os.path.relpath(path, curated).replace(os.sep, "/")
    return os.path.basename(path)


def _read(p, limit=20000):
    try:
        with open(p, encoding="utf-8") as f:
            s = f.read()
    except OSError:
        return ""
    return s if len(s) <= limit else s[:limit] + "\n…(truncated)"


def read(scope="auto", slug=None):
    """Read memory content. scope: auto(global+project) / global / project."""
    out = {"scope": scope, "root": _root()}
    if scope in ("auto", "global"):
        out["global"] = {n: _read(p) for n, p in _global_files()}
    if scope in ("auto", "project"):
        if slug:
            p = _project_file(slug)
            out["project"] = {"slug": slug, "exists": os.path.isfile(p),
                              "content": _read(p)}
        else:
            out["project"] = {"slug": None, "note": "no project resolved"}
    return out


def search(query, scope="auto", slug=None, max_hits=40):
    """Grep recall across memory. Returns matching lines with their source."""
    q = (query or "").strip().lower()
    if not q:
        return {"error": "empty query"}
    sources = []
    if scope in ("auto", "global"):
        sources += _global_files()
    if scope in ("auto", "project") and slug:
        p = _project_file(slug)
        if os.path.isfile(p):
            sources.append((f"{slug}/memory.md", p))
    hits = []
    for name, path in sources:
        for i, line in enumerate(_read(path).splitlines(), 1):
            if q in line.lower():
                hits.append({"source": name, "line": i, "text": line.strip()[:300]})
                if len(hits) >= max_hits:
                    break
        if len(hits) >= max_hits:
            break
    return {"query": query, "scope": scope, "slug": slug,
            "count": len(hits), "hits": hits}


def write(content, scope="project", slug=None, title=None):
    """Append a note. scope project(default)→memory/<slug>/memory.md; global→_global/global-notes.md.
    NEVER writes the curated MEMORY.md/USER.md."""
    content = (content or "").strip()
    if not content:
        return {"error": "empty content"}
    if scope == "global":
        os.makedirs(SPACE.global_dir(), exist_ok=True)
        path = os.path.join(SPACE.global_dir(), GLOBAL_INBOX)
    else:
        if not slug:
            return {"error": "project write needs a resolved project (pass project= "
                             "(roots auto-detect is deprecated per MCP SEP-2577 — fallback only)"}
        path = _project_file(slug, create=True)
    stamp = time.strftime("%Y-%m-%d %H:%M", time.localtime())
    entry = (f"\n## {title} ({stamp})\n{content}\n" if title
             else f"\n- ({stamp}) {content}\n")
    try:
        with open(path, "a", encoding="utf-8") as f:
            f.write(entry)
    except OSError as e:
        return {"error": f"write failed: {e}"}
    return {"ok": True, "scope": scope, "slug": slug,
            "file": _rel(path),
            "appended_bytes": len(entry.encode("utf-8"))}


_ADR_SECTION = "## ADRs(从 repo 吸收)"


def _parse_adr(md):
    """Extract {id,title,status,date} frontmatter + the Y-statement from an ADR md."""
    fm = {}
    m = re.match(r"\s*---\n(.*?)\n---", md or "", re.S)
    if m:
        for line in m.group(1).splitlines():
            mm = re.match(r'\s*([A-Za-z_]+):\s*"?([^"\n]+?)"?\s*$', line)
            if mm and mm.group(1) in ("id", "title", "status", "date"):
                fm[mm.group(1)] = mm.group(2).strip()
    ym = re.search(r"^>\s*\*\*Y-statement[^*]*\*\*\s*[:：]?\s*(.+)$", md or "", re.M)
    yst = ym.group(1).strip().rstrip("。").strip()[:300] if ym else ""
    return fm, yst


def ingest_adr(markdown, slug=None):
    """Ingest ONE ADR's markdown into the project memory namespace — append a compact
    summary line under the `_ADR_SECTION` header, so OC can recall the decision
    even without the repo checked out (following OC's principle of absorbing lessons from
    multiple sources). CC reads docs/adr/*.md and
    feeds each here (keeps the boundary: CC reads files, OC stores)."""
    if not slug:
        return {"error": "ingest 需要已解析的 project:请显式传 project=(roots 兜底已废弃,SEP-2577)"}
    fm, yst = _parse_adr(markdown)
    if not fm.get("id"):
        return {"error": "ADR frontmatter 解析失败(需 --- id/title/status --- 头)"}
    entry = (f"- ADR {fm.get('id')} [{fm.get('status', '?')}] {fm.get('title', '')}"
             + (f" — {yst}" if yst else ""))
    path = _project_file(slug, create=True)
    existing = _read(path, limit=10**9) if os.path.isfile(path) else ""
    if entry in existing:
        return {"ok": True, "slug": slug, "adr": fm.get("id"), "deduped": True,
                "file": _rel(path)}
    try:
        with open(path, "a", encoding="utf-8") as f:
            if _ADR_SECTION not in existing:
                f.write("\n" + _ADR_SECTION + "\n")
            f.write(entry + "\n")
    except OSError as e:
        return {"error": f"write failed: {e}"}
    return {"ok": True, "slug": slug, "adr": fm.get("id"), "title": fm.get("title"),
            "file": _rel(path)}


def list_(slug=None):
    """What memory exists: global files + per-project namespaces (+ current project)."""
    root = _root()
    g = [{"name": n, "bytes": os.path.getsize(p)} for n, p in _global_files()]
    projects = []
    for rec in _list_projects():
        s = rec.get("slug")
        mp = _project_memory_path(s)
        projects.append({"slug": s, "remote": bool(rec.get("remote")),
                         "bytes": os.path.getsize(mp) if os.path.isfile(mp) else 0})
    return {"root": root, "projects_root": _projects_root(),
            "global": g, "projects": projects, "current": slug}
