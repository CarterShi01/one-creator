"""brain-mcp · notebook tools — OC's knowledge base (notebook/), exposed to CC.

The notebook (plain-md + git, its own repo;摄入→蒸馏→写回) is OC's compounding
knowledge. Exposing it = OC's "吸收多源经验" becomes recall-able from ANY tool
(ADR 0005).承重墙 = plain-md + git,工具无关。

Zone 0: grep / read the mounted notebook md. NO model call. Read is path-contained
to the notebook dir (no escaping).
"""
import glob
import os

HERE = os.path.dirname(os.path.abspath(__file__))


def _nb_dir():
    base = os.environ.get("OC_NOTEBOOK_DIR")
    if not base:
        # restructure: HERE 现为 brain-mcp/native/notebook/ → repo 根上溯三级(host 兜底;容器用 /notebook)
        base = "/notebook" if os.path.isdir("/notebook") else os.path.join(HERE, "..", "..", "..", "notebook")
    return os.path.abspath(os.path.expanduser(base))


def _md_files():
    d = _nb_dir()
    return [p for p in glob.glob(os.path.join(d, "**", "*.md"), recursive=True)
            if os.sep + ".git" + os.sep not in p]


def search(query, max_hits=40):
    """Grep the notebook for `query` → matching lines with file + line number."""
    q = (query or "").strip().lower()
    if not q:
        return {"error": "empty query"}
    d = _nb_dir()
    hits = []
    for path in _md_files():
        try:
            with open(path, encoding="utf-8") as f:
                for i, line in enumerate(f, 1):
                    if q in line.lower():
                        hits.append({"file": os.path.relpath(path, d), "line": i,
                                     "text": line.strip()[:300]})
                        if len(hits) >= max_hits:
                            break
        except OSError:
            continue
        if len(hits) >= max_hits:
            break
    return {"query": query, "root": d, "count": len(hits), "hits": hits}


def read(relpath, limit=20000):
    """Read one notebook md (path-contained to the notebook dir)."""
    d = _nb_dir()
    full = os.path.abspath(os.path.join(d, relpath or ""))
    if full != d and not full.startswith(d + os.sep):
        return {"error": "path escapes notebook"}
    try:
        with open(full, encoding="utf-8") as f:
            s = f.read()
    except OSError as e:
        return {"error": f"read failed: {e}"}
    return {"file": relpath, "content": s if len(s) <= limit else s[:limit] + "\n…(truncated)"}


def list_(limit=300):
    d = _nb_dir()
    files = [os.path.relpath(p, d) for p in sorted(_md_files())]
    return {"root": d, "count": len(files), "files": files[:limit]}
