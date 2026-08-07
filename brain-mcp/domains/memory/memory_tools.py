"""brain-mcp · memory tools — OC's personal-context layer, exposed to CC (ADR 0005).

Two federation layers (CLAUDE.md):
  - GLOBAL (跟你走): hermes-home/memories/{MEMORY.md, USER.md} — human-curated /
    brain-injected, char-budgeted; tools READ them but NEVER auto-append (so the
    curated index stays clean) — plus global-notes.md, the tool-written global
    accumulation inbox.
  - PER-PROJECT (跟项目走): hermes-home/projects/<slug>/memory.md — slug-keyed by
    the ADR 0004 resolver; lives in the centralized per-project home (projects_registry),
    NOT under memories/; survives the repo, served to any tool, backed up to notebook.

Zone 0: pure plain-md file ops, NO model call. read/search = recall context;
write = accumulate experience (default → the project namespace). Promotion of a
note into the curated MEMORY.md stays a deliberate human/curation step, not a tool
side effect — that's how "联邦记忆,引用而不吞并" stays true.

方案 A 迁移:项目记忆从 memories/projects/<slug>.md 搬到 projects/<slug>/memory.md
(与 project.yaml 同住每项目之家)。项目记忆路径经 projects_registry 取。
"""
import glob
import os
import re
import time

# Human-curated / brain-injected — tools READ but never auto-append.
CURATED = ["MEMORY.md", "USER.md"]
# Tool-written global accumulation (distinct from the curated index).
GLOBAL_INBOX = "global-notes.md"
_PROJECTS = {}


def register_projects(*, memory_path=None, root=None, list_all=None):
    _PROJECTS.update({
        "memory_path": memory_path,
        "root": root,
        "list_all": list_all,
    })


def _projects_root():
    fn = _PROJECTS.get("root")
    if fn:
        return fn()
    base = os.environ.get("OC_PROJECTS_ROOT")
    if base:
        return os.path.abspath(os.path.expanduser(base))
    home = _home_for_caller() or os.environ.get("HERMES_HOME")
    return os.path.abspath(os.path.expanduser(
        os.path.join(home, "projects") if home else "~/workspace/one-creator/hermes-home/projects"))


def _project_memory_path(slug):
    fn = _PROJECTS.get("memory_path")
    if fn:
        return fn(slug)
    return os.path.join(_projects_root(), str(slug or ""), "memory.md")


def _list_projects():
    fn = _PROJECTS.get("list_all")
    if fn:
        return fn()
    root = _projects_root()
    out = []
    try:
        names = sorted(os.listdir(root))
    except OSError:
        return []
    for name in names:
        path = os.path.join(root, name)
        if not os.path.isdir(path):
            continue
        record = {"slug": name}
        try:
            import yaml
            with open(os.path.join(path, "project.yaml"), encoding="utf-8") as stream:
                data = yaml.safe_load(stream) or {}
            if isinstance(data, dict):
                record.update(data)
                record.setdefault("slug", name)
        except Exception:
            pass
        out.append(record)
    return out


def _home_for_caller():
    """当前调用者的家(ADR 0091 W1-c)。多家模式关 → 基础 home;拿不到 → None。

    与 `session_tools` / `workitem_store` 同款 —— `tenancy/home.py` 是"家从 1 个变 N 个"
    的**唯一**入口,直读 `HERMES_HOME` 就是绕过它。绕过的后果只在 `OC_MULTI_HOME=1`
    时显形:别人都分家了,这一份还在公共区,于是**看起来隔离了、实际没有**。
    """
    try:
        import principal_ctx
        import home as _home
        return _home.home_for(principal_ctx.current_or(None))
    except Exception:  # noqa: BLE001
        return None


def _root():
    base = os.environ.get("OC_MEMORY_ROOT")
    if not base:
        hh = _home_for_caller() or os.environ.get("HERMES_HOME")
        base = (hh.rstrip("/") + "/memories") if hh else \
            "~/workspace/one-creator/hermes-home/memories"
    return os.path.abspath(os.path.expanduser(base))


def _global_files():
    root = _root()
    out = []
    for n in CURATED + [GLOBAL_INBOX]:
        p = os.path.join(root, n)
        if os.path.isfile(p):
            out.append((n, p))
    return out


def _project_file(slug, create=False):
    """项目记忆文件 = projects/<slug>/memory.md(中心化每项目之家,经 registry)。"""
    p = _project_memory_path(slug)
    if create:
        os.makedirs(os.path.dirname(p), exist_ok=True)
    return p


def _rel(path):
    """显示名:全局文件相对 memories 根;项目记忆相对 projects 根(→ projects/<slug>/memory.md)。"""
    pr = _projects_root()
    if path.startswith(pr):
        return "projects/" + os.path.relpath(path, pr)
    return os.path.relpath(path, _root())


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
            sources.append((f"projects/{slug}/memory.md", p))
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
    """Append a note. scope project(default)→projects/<slug>/memory.md; global→global-notes.md.
    NEVER writes the curated MEMORY.md/USER.md."""
    content = (content or "").strip()
    if not content:
        return {"error": "empty content"}
    if scope == "global":
        os.makedirs(_root(), exist_ok=True)
        path = os.path.join(_root(), GLOBAL_INBOX)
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
    summary line under an 'ADRs(从 repo 吸收)' section, so OC can recall the decision
    even without the repo checked out (ADR 0005 '多源吸收'). CC reads docs/adr/*.md and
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
