"""brain-mcp - native/memory/bm_engine: the single import site for the
memory indexing engine.

## Why this is a port rather than calling the underlying engine directly

The memory-plane design's own criterion is that markdown is the source
of truth and an index is a derived artifact. The consequence: swapping
the engine means rebuilding an index, never migrating data. For that to
hold true in code, the engine has to be a swappable backend, never an
import scattered across the business layer.

So this module is the only place in all of OC that knows about the
engine at all — the same discipline already applied to a native module
owning the kanban database and a store module owning the shared
database.

## Two backends, one interface

| backend | used when | search capability |
|---|---|---|
| the real engine backend | the engine package is installed and not explicitly disabled | full-text search plus vector hybrid ranking plus wikilink traversal |
| a filesystem backend | the fallback — a bare host, the engine not installed, or explicitly turned off | plain full-text scanning |

The fallback isn't a degraded compromise, it's part of the design: the
storage-plane design's own rule that availability doesn't multiply — a
broken index shouldn't be able to take down "read a document at a known
address" too. And fetching a whole document by address, roughly 90% of
real usage, needs no index at all.

## Three boundaries, each corresponding directly to the memory-plane design

1. The engine is consumed only by brain-mcp — it has no tenant model of
   its own, and a client connecting to it directly can read everything.
   The ownership gate lives in a sibling module, not here. This module
   deliberately has no notion of a principal at all: a layer with no
   concept of identity can never "forget" to check it.
2. Every write goes through this module — not because of a race
   condition (a real benchmark disproved that concern, see the engine
   backend's own docstring below), but because having exactly one write
   path is the only way "swapping the engine is a single change"
   remains true.
3. Only storage, indexing, and linking capability is used from the
   underlying engine — never its own observation type system, since OC
   already has a single closed set of document types.

"""
import io
import json
import os
import subprocess
import sys

import memory_space as SPACE

_ENGINE = None


class EngineUnavailable(RuntimeError):
    """Raised when the engine is installed but won't start — a deployment
    failure, reported loudly, never silently falling back.

    "Not installed" and "installed but broken" must stay distinct: the
    first is configuration, the second is a failure. Silently treating
    the second as the first would produce "the index is quietly gone
    but everything still looks fine."
    """


# fallback: the filesystem backend

class FilesystemEngine:
    """A backend with no index: a write is an atomic disk write; a search
is a plain scan. Always available."""

    name = "fs"

    def write(self, path, text):
        directory = os.path.dirname(path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        tmp = path + ".tmp"
        with io.open(tmp, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
        return {"path": path, "engine": self.name}

    def search(self, query, projects, limit=20):
        needle = str(query or "").strip().lower()
        if not needle:
            return []
        hits = []
        for project in projects:
            for full, rel in SPACE.iter_documents(project):
                try:
                    text = io.open(full, encoding="utf-8", errors="replace").read()
                except OSError:
                    continue
                position = text.lower().find(needle)
                if position < 0:
                    continue
                start = max(0, position - 80)
                hits.append({
                    "project": project, "path": rel,
                    "ref": "work://%s/%s" % (project, rel),
                    "excerpt": text[start:position + 160].replace("\n", " "),
                    "owner": SPACE.read_frontmatter(full).get("owner", ""),
                })
                if len(hits) >= limit * 4:      # fetches extra, leaving
                # the caller to filter further by visibility
                    break
        return hits[:limit]

    def reindex(self, projects=None):
        return {"engine": self.name, "reindexed": 0, "note": "文件系统后端无索引"}

    def health(self):
        root = SPACE.root()
        return {"engine": self.name, "ok": True, "root": root,
                "exists": os.path.isdir(root)}


# ── Basic Memory ─────────────────────────────────────────────────────────────

class BasicMemoryEngine(FilesystemEngine):
    """The engine backend.

    ## A real benchmark against the underlying engine changed boundary two

    The initial design bet on "every write must go through its own API,
    otherwise the index races." A real benchmark found neither half of
    that concern held:

    1. it self-reconciles. Every CLI call carries its own sync pass, and
       even after a file is changed directly from outside it, a search
       still finds the new content without an explicit reindex. So OC
       writing files directly never produces silent drift.
    2. but a reindex carries roughly 8.5 seconds of fixed overhead — a
       runtime plus a vector model loading — almost independent of entry
       count. Calling it synchronously on every write is unacceptable.

    So the shape settled on: writes go straight to file, using the same
    atomic-write implementation the fallback backend uses; indexing runs
    asynchronously, in batches. A lagging index is visible and rerunnable
    on demand, not an uncertain race condition.

    One more thing worth knowing: the engine writes back into the file
    itself, injecting a permalink key into the frontmatter. OC's own
    four keys — document type, tier, owner, and work-item ref — are all
    preserved unchanged, but git will see the churn the engine produces.
    This is a known cost, not a malfunction.
    """

    name = "basic-memory"

    def __init__(self, binary=None):
        self.binary = binary or os.environ.get("OC_BM_BINARY") or "bm"

    def _run(self, *args, timeout=120):
        try:
            done = subprocess.run([self.binary, *args], capture_output=True,
                                  text=True, timeout=timeout)
        except FileNotFoundError as exc:
            raise EngineUnavailable("找不到 %r —— 引擎声明为已装但不可执行" % self.binary) from exc
        except subprocess.TimeoutExpired as exc:
            raise EngineUnavailable("%s %s 超时" % (self.binary, args[0])) from exc
        return done

    def write(self, path, text):
        """Writes to disk atomically. Never reindexes here — see the class
        docstring's second point above, the fixed ~8.5-second overhead.

        Indexing is advanced separately, asynchronously and in batches;
        a lagging index is visible on demand.
        """
        return dict(super().write(path, text), engine=self.name)

    def reindex(self, projects=None):
        """The command is reindex, not sync — the installed version has no sync
command at all, confirmed by direct testing."""
        done = self._run("reindex", timeout=600)
        return {"engine": self.name, "ok": done.returncode == 0,
                "stderr": (done.stderr or "")[-500:]}

    def search(self, query, projects, limit=20):
        """The command takes the query as a positional argument, not a flag.

        Output is JSON; the file path is read directly from each
        result's own field — more reliable than regex-extracting a ref
        out of free text.
        """
        done = self._run("tool", "search-notes", str(query or ""))
        if done.returncode != 0:
            # an unqueryable index doesn't mean no results exist —
            # falls back to a plain scan, and marks the degradation explicitly
            hits = super().search(query, projects, limit=limit)
            for hit in hits:
                hit["degraded"] = True
            return hits
        return _parse_hits(done.stdout, projects, limit)

    def health(self):
        base = super().health()
        done = self._run("--version", timeout=20)
        return dict(base, engine=self.name, ok=done.returncode == 0,
                    version=(done.stdout or "").strip()[:80])


def _parse_hits(stdout, projects, limit):
    """Converts the engine's own JSON into a unified hit shape. An
    unrecognized entry is skipped, never filled with a placeholder — a
    half-formed result is more misleading than none at all.

    Confirmed by direct testing: each result carries its own file path,
    relative to the memory root. Its first path segment is the project
    — visibility filtering is done against that directly. Structured
    fields are used throughout, never a regex pulled out of free text.
    """
    try:
        payload = json.loads(stdout or "{}")
    except (ValueError, TypeError):
        return []
    allowed, hits = set(projects), []
    for row in (payload.get("results") or []):
        rel = str(row.get("file_path") or "").replace("\\", "/")
        project = rel.split("/", 1)[0] if "/" in rel else ""
        if not project or project not in allowed:
            continue
        hits.append({"project": project, "path": rel, "ref": "work://%s" % rel,
                     "excerpt": str(row.get("matched_chunk")
                                    or row.get("content") or "")[:240],
                     "owner": ""})
        if len(hits) >= limit:
            break
    return hits


# backend selection

def available():
    """Whether the engine is installed. Never raises — a failed probe is
treated as "not installed"; only a failure to actually start raises."""
    if os.environ.get("OC_MEMORY_ENGINE") == "fs":
        return False
    binary = os.environ.get("OC_BM_BINARY") or "bm"
    try:
        done = subprocess.run([binary, "--version"], capture_output=True,
                              text=True, timeout=20)
        return done.returncode == 0
    except Exception:  # noqa: BLE001
        return False


def engine(force=None):
    """The current backend, cached within this process. force accepts
either backend name and exists only for tests to use."""
    global _ENGINE
    if force is not None:
        return FilesystemEngine() if force == "fs" else BasicMemoryEngine()
    if _ENGINE is None:
        _ENGINE = BasicMemoryEngine() if available() else FilesystemEngine()
    return _ENGINE


def reset():
    """Clears the cached backend — exists only for tests to use."""
    global _ENGINE
    _ENGINE = None


if __name__ == "__main__":
    # 独立诊断入口(doctor.py `cmd:` 直调),不经 server.py 的 app 组装 —— 补同一条
    # Storage 接线(ADR 0113 后 memory_space.root() 不再有 HERMES_HOME 兜底)。
    _BRAIN_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    if _BRAIN_ROOT not in sys.path:
        sys.path.insert(0, _BRAIN_ROOT)
    import _paths  # noqa: F401,E402
    import storage_port  # noqa: E402
    storage_port.wire_storage_custody(SPACE)
    picked = engine()
    print("engine:", picked.name)
    print("health:", picked.health())
    sys.exit(0)
