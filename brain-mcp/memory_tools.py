"""brain-mcp · memory tools — OC's personal-context layer, exposed to CC (ADR 0005).

Two federation layers (CLAUDE.md):
  - GLOBAL (跟你走): hermes-home/memories/{MEMORY.md, USER.md} — human-curated /
    brain-injected, char-budgeted; tools READ them but NEVER auto-append (so the
    curated index stays clean) — plus global-notes.md, the tool-written global
    accumulation inbox.
  - PER-PROJECT (跟项目走): hermes-home/memories/projects/<slug>.md — slug-keyed by
    the ADR 0004 resolver; survives the repo, served to any tool.

Zone 0: pure plain-md file ops, NO model call. read/search = recall context;
write = accumulate experience (default → the project namespace). Promotion of a
note into the curated MEMORY.md stays a deliberate human/curation step, not a tool
side effect — that's how "联邦记忆,引用而不吞并" stays true.
"""
import glob
import os
import time

# Human-curated / brain-injected — tools READ but never auto-append.
CURATED = ["MEMORY.md", "USER.md"]
# Tool-written global accumulation (distinct from the curated index).
GLOBAL_INBOX = "global-notes.md"


def _root():
    base = os.environ.get("OC_MEMORY_ROOT")
    if not base:
        hh = os.environ.get("HERMES_HOME")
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
    pdir = os.path.join(_root(), "projects")
    if create:
        os.makedirs(pdir, exist_ok=True)
    return os.path.join(pdir, f"{slug}.md")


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
            sources.append((f"projects/{slug}.md", p))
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
    """Append a note. scope project(default)→projects/<slug>.md; global→global-notes.md.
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
                             "or ensure your client reports roots)"}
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
            "file": os.path.relpath(path, _root()),
            "appended_bytes": len(entry.encode("utf-8"))}


def list_(slug=None):
    """What memory exists: global files + per-project namespaces (+ current project)."""
    root = _root()
    g = [{"name": n, "bytes": os.path.getsize(p)} for n, p in _global_files()]
    projects = []
    pdir = os.path.join(root, "projects")
    if os.path.isdir(pdir):
        for p in sorted(glob.glob(os.path.join(pdir, "*.md"))):
            projects.append({"slug": os.path.basename(p)[:-3],
                             "bytes": os.path.getsize(p)})
    return {"root": root, "global": g, "projects": projects, "current": slug}
