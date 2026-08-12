"""brain-mcp · notebook tools — OC's knowledge base (notebook/), exposed to CC.

The notebook (plain-md + git, its own repo; ingest -> distill -> write back) is OC's compounding
knowledge. Exposing it means OC's practice of absorbing lessons from multiple sources becomes
recall-able from any tool. The load-bearing wall is plain-md + git, tool-agnostic.

Zone 0: grep / read the mounted notebook md. NO model call. Read is path-contained
to the notebook dir (no escaping).
"""
import datetime as _dt
import glob
import os

HERE = os.path.dirname(os.path.abspath(__file__))


def _nb_dir():
    base = os.environ.get("OC_NOTEBOOK_DIR")
    if not base:
        # HERE now resolves to brain-mcp/domains/notebook/, so walk up three levels to reach the
        # repo root (this is the bare-host fallback; the container uses /notebook directly)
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


# -- capture: cockpit -> notebook inbox (the only write surface) ---------------
#
# See docs/design/action-plane.md sections 4.1 / 8.2 for the design. Three safety constraints,
# each with a matching block of code below:
#
# 1. Filenames are generated entirely here and never accept caller input. The public-facing capture
#    request has no slug/path/filename field at all (see the comment on
#    oc-cockpit/contract/notebook.ts). This directly eliminates `../../`-style traversal -- a real
#    incident on the intent side let a slug flow unsanitized all the way into os.path.join, and that
#    exact class of file is what later gets injected into the brain's prompts.
# 2. Append-only: files are only ever created, never overwritten. A name collision gets a numeric
#    suffix instead. Notes are a person's own asset, and automation has no authority to overwrite
#    them.
# 3. Everything lands in inbox/, outside every agent's automatic read surface. Only the
#    approvals=manual notebook-manager profile archives it from there, which is where the
#    prompt-injection loop gets physically broken.
#
# Note: this deliberately does no "smart filing" (guessing whether something belongs in knowledge/
# or growth/). The cockpit's only job is to catch the input; distillation is notebook-manager's job
# (claude-obsidian's own fleeting-to-permanent Zettelkasten flow).

INBOX = "inbox"
NOTE_KINDS = ("fleeting", "deposit", "idea")
MAX_BODY = 20000


def _safe_segment(value):
    """Collapses an external identifier into a single-level, safe directory name. Returns '' if unusable (the caller falls back to the root in that case)."""
    cleaned = "".join(ch for ch in (value or "") if ch.isalnum() or ch in "._-")
    cleaned = cleaned.strip("._-")[:40]
    # '.' / '..' can still survive filtering as an empty string or a run of dots -- always
    # rejected outright, never "fixed up"
    return "" if not cleaned or set(cleaned) <= {"."} else cleaned


def _yaml_scalar(value):
    """A frontmatter scalar. Note bodies never go into frontmatter; this only handles short fields."""
    text = str(value).replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ")
    return '"' + text[:300] + '"'


def capture(note_kind="fleeting", body="", title=None, source_ref=None,
            author=None, inbox_scope="", origin="cockpit",
            context_view=None, context_selection=None):
    """Appends one fleeting thought, conclusion, or idea to the notebook inbox. Only ever creates a new file, never modifies an existing note."""
    if note_kind not in NOTE_KINDS:
        return {"error": f"unknown note_kind: {note_kind}"}
    text = (body or "").strip()
    if not text:
        return {"error": "empty body"}
    if len(text) > MAX_BODY:
        return {"error": f"body exceeds {MAX_BODY} chars"}
    # deposit is the gate into long-term memory; a "conclusion" with no source is just another
    # unattributed fleeting thought three weeks from now
    if note_kind == "deposit" and not (source_ref or "").strip():
        return {"error": "deposit requires source_ref"}

    root = _nb_dir()
    # inbox_scope only ever allows the single shape 'partner/<id>', with each segment sanitized --
    # arbitrary-depth paths are never accepted
    segments = [INBOX]
    for raw in (inbox_scope or "").split("/"):
        if not raw:
            continue
        seg = _safe_segment(raw)
        if not seg:
            return {"error": "invalid inbox_scope"}
        segments.append(seg)
        if len(segments) > 3:
            return {"error": "inbox_scope too deep"}
    target_dir = os.path.abspath(os.path.join(root, *segments))
    # rechecked once more even after sanitizing: defense in depth, never relying on a single
    # layer being correct
    if target_dir != root and not target_dir.startswith(root + os.sep):
        return {"error": "path escapes notebook"}

    stamp = _dt.datetime.now(_dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    try:
        os.makedirs(target_dir, exist_ok=True)
        # 2. name collisions get a numeric suffix, never an overwrite. 'x' mode fails if the file
        #    already exists, handing the race condition to the filesystem instead of checking exists()
        #    and then writing.
        for attempt in range(100):
            name = f"{stamp}-{note_kind}.md" if attempt == 0 else f"{stamp}-{note_kind}-{attempt}.md"
            full = os.path.join(target_dir, name)
            try:
                fh = open(full, "x", encoding="utf-8")
            except FileExistsError:
                continue
            with fh:
                fh.write(_frontmatter(note_kind, title, source_ref, author, origin,
                                      context_view, context_selection, stamp))
                fh.write(text.rstrip() + "\n")
            break
        else:
            return {"error": "too many notes in the same second"}
    except OSError as e:
        return {"error": f"write failed: {e}"}

    relpath = os.path.relpath(full, root).replace(os.sep, "/")
    return {"ok": True, "note_kind": note_kind, "relpath": relpath,
            "bytes": len(text.encode("utf-8")), "root": root}


def _frontmatter(note_kind, title, source_ref, author, origin,
                 context_view, context_selection, stamp):
    lines = ["---", f"kind: {note_kind}", f"created: {stamp}"]
    if title:
        lines.append(f"title: {_yaml_scalar(title)}")
    if origin:
        lines.append(f"origin: {_yaml_scalar(origin)}")
    if author:
        lines.append(f"author: {_yaml_scalar(author)}")
    if source_ref:
        lines.append(f"source: {_yaml_scalar(source_ref)}")
    # provenance you get for free: three weeks later, coming back to this entry, you still know
    # what you were looking at when you wrote it
    if context_view or context_selection:
        view = _yaml_scalar(context_view or "")
        selection = _yaml_scalar(context_selection or "")
        lines.append(f"context: {{ view: {view}, selection: {selection} }}")
    lines += ["status: inbox", "---", ""]
    return "\n".join(lines)
