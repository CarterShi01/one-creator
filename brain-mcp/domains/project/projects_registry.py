"""brain-mcp - project registry: the storage-backed read/write point for
the project roster.

This module merges two clearly separated layers:

1. The declaration layer, a generated JSON file holding slow-changing
   fields — title, category, description, division, exposure, members —
   read-only and always given priority.
2. The storage catalog's own project registry, one YAML file per
   project, recording runtime materialization facts: local workdir,
   substrate tier, remote, git state.

read() only returns a merged result when a storage record exists;
list_all() returns the full union of storage records and declared
projects. Declared fields are never written back into a project's own
YAML — that would create two sources of truth. Physical paths are
resolved only through the storage port; a provider's home directory is
never the project root.

The implementation stays stdlib-only, so a storage record uses a flat
YAML subset rather than a full YAML parser.

"""
import os
import sys

# atomic writes plus a cross-process lock. The atomic-file helper is
# stdlib-only too, keeping the thin-dependency discipline intact.
# Defensively loads the paths module — this module has historically
# relied on a caller importing it first; this adds a safety net that
# doesn't depend on caller discipline, matching the same pattern used
# elsewhere
_BRAIN = os.path.dirname(os.path.abspath(__file__))
while _BRAIN != os.path.dirname(_BRAIN) and not os.path.isfile(os.path.join(_BRAIN, "_paths.py")):
    _BRAIN = os.path.dirname(_BRAIN)
if _BRAIN not in sys.path:
    sys.path.insert(0, _BRAIN)
import _paths  # noqa: F401,E402
import atomic_file  # noqa: E402
import storage_port  # noqa: E402

# project.yaml's own fields, flat key-value pairs written in this
# order — materialization-layer fields; only these are ever written to disk
_FIELDS = ("slug", "board", "local_workdir", "substrate", "remote", "git_remote", "remote_host", "note")

# fields the declaration layer provides. board exists in both layers —
# the declared value wins on read, but it's still written to disk
# through the fields tuple above.
#
# members: who participates in this project. It's the criterion for who
# can see other people's work under this project. Forgetting to add a
# field to this tuple means it's declared in the schema, passes CI, and
# is still never readable at runtime — surfacing only as "members was
# set but has no effect," with no error pointing at the root cause. This
# actually happened once in practice
_DECL_FIELDS = ("title", "category", "description", "division", "exposure", "board", "members")
# fields that belong to the declaration layer only, and must never be
# written into a project's own YAML — the dump function's own
# preserve-unknown-keys behavior would otherwise write a merged-in
# declared value back into the materialization layer, recreating the
# two-sources-of-truth drift this split exists to prevent
_DECL_ONLY = tuple(k for k in _DECL_FIELDS if k not in _FIELDS)


def derive_substrate(workdir):
    """Derives a project's substrate tier from observed fact — the declared
value is really this derivation's cached result, and drift between them
is caught by a doctor check: t0 is a bare directory with no git (no
guaranteed history or rollback), t1 is local git, t2 is git with a
remote (reachable across machines).
    Returns None when the workdir is missing or unreachable on this
    machine — unknown, since a remote project has no local handle here;
    judged separately by its remote/git_remote fields instead.
    Prefers the git CLI for accuracy, including worktree awareness;
    falls back to a stdlib-only approach when no git binary is available."""
    import subprocess
    wd = _norm(workdir)
    if not wd or not os.path.isdir(wd):
        return None
    try:
        r = subprocess.run(["git", "-C", wd, "rev-parse", "--git-dir"],
                           capture_output=True, text=True, timeout=10)
        if r.returncode != 0:
            return "t0"
        r2 = subprocess.run(["git", "-C", wd, "remote"],
                            capture_output=True, text=True, timeout=10)
        return "t2" if (r2.returncode == 0 and r2.stdout.strip()) else "t1"
    except (OSError, subprocess.TimeoutExpired):
        # stdlib fallback: a .git directory reads its config looking for
        # a remote section; a .git file (a linked worktree) conservatively
        # reads as t1
        g = os.path.join(wd, ".git")
        if not os.path.exists(g):
            return "t0"
        cfg = os.path.join(g, "config")
        try:
            if os.path.isfile(cfg) and "[remote " in open(cfg, encoding="utf-8", errors="ignore").read():
                return "t2"
        except OSError:
            pass
        return "t1"


def root():
    """Project materialization collection, selected by the custody boundary."""
    if storage_port.configured():
        return storage_port.collection("project.registry")
    base = os.environ.get("OC_PROJECTS_ROOT")
    if base:
        return os.path.abspath(os.path.expanduser(base))
    raise RuntimeError(
        "Storage port is not configured; set OC_PROJECTS_ROOT only for an isolated test")


def project_dir(slug):
    if storage_port.configured():
        return storage_port.container("project.registry", project=slug)
    return os.path.join(root(), slug)


def yaml_path(slug):
    if storage_port.configured():
        return storage_port.location("project.registry", project=slug)
    return os.path.join(project_dir(slug), "project.yaml")


def squad_path(slug):
    """Which resources this project's hands have opened — a runtime file
    keyed by slug, authoritative on the brain side; a hand reads it
    through brain-mcp and it's materialized to a platform-visible
    location. Lives alongside project.yaml."""
    if storage_port.configured():
        return storage_port.location("project.squad", project=slug)
    return os.path.join(project_dir(slug), "squad.yaml")


# flat key-value yaml read/write, with no pyyaml dependency

def _coerce(v):
    s = v.strip().strip('"').strip("'")
    if s in ("true", "True"):
        return True
    if s in ("false", "False"):
        return False
    if s in ("null", "~", ""):
        return None
    return s


def _load_yaml(path):
    out = {}
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.rstrip("\n")
                if not line.strip() or line.lstrip().startswith("#"):
                    continue
                if ":" not in line:
                    continue
                k, v = line.split(":", 1)
                out[k.strip()] = _coerce(v)
    except OSError:
        return None
    return out


def _dump_yaml(data):
    lines = ["# OC project registry record (brain-mcp/projects_registry.py)"]
    for k in _FIELDS:
        if k not in data:
            continue
        v = data[k]
        if v is None:
            sv = ""
        elif v is True:
            sv = "true"
        elif v is False:
            sv = "false"
        else:
            sv = str(v)
        lines.append(f"{k}: {sv}")
    # preserves custom keys outside the known fields tuple, for
    # forward compatibility
    for k, v in data.items():
        if k not in _FIELDS:
            lines.append(f"{k}: {'' if v is None else v}")
    return "\n".join(lines) + "\n"


# reading the declaration layer

def decl_path():
    """The declaration layer's own derived view — a generated JSON file in
    the repo.

    Reads the generated JSON rather than each project's own source YAML,
    since JSON is stdlib-readable; the source YAML uses a block-scalar
    form this module's flat parser can't handle, and pulling in a real
    YAML library would break this module's zero-dependency discipline.
    This also mirrors an identical pattern on the team side, where the
    web UI reads a generated roster JSON rather than parsing each
    source file itself. An environment variable can override the path,
    for test isolation or a differently-mounted container path.
    """
    p = os.environ.get("OC_PROJECT_DECL")
    if p:
        return os.path.abspath(os.path.expanduser(p))
    # this used to walk a hardcoded number of directory levels up. An
    # earlier reorganization moved this module one directory deeper,
    # so the hardcoded walk landed one level short of the real repo
    # root, producing a path to a file that doesn't exist.
    #
    # the consequence was masked entirely by this function's own
    # silent-degradation behavior: an unreadable path just returns an
    # empty dict, never raising or warning. So the half of list_all
    # covering "declared but not yet materialized on this hand" silently
    # stopped working from that reorganization onward — the underlying
    # assumption behind on-demand materialization was broken, with no
    # gate ever turning red to catch it (a dedicated selftest would
    # catch it, but it isn't part of the regression suite).
    #
    # no longer counts directory levels by hand: the module already
    # walks upward using the paths module to find the brain-mcp root,
    # and the repo is simply that root's parent directory. The module
    # can move another level deeper without breaking this again
    return os.path.join(os.path.dirname(_BRAIN), ".gen", "oc-app-project-declarations.v1.json")


def declarations():
    """Maps a slug to its declared-field dict. Returns an empty dict when
    unreadable — a bare checkout, not yet generated, or malformed JSON.

    Silent degradation here is deliberate: the declaration layer is
    additive, and its absence only means missing title/description —
    it shouldn't be able to take down the core directory-to-slug lookup
    path.
    """
    import json
    try:
        with open(decl_path(), encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {}
    out = {}
    for d in (data.get("projects") or []):
        s = d.get("slug")
        if s:
            out[s] = {k: v for k, v in d.items() if k in _DECL_FIELDS and v is not None}
    return out


# registry API

def members_of(slug, _decls=None):
    """A project's member list, read directly from the declaration layer.

    Deliberately doesn't go through the general read function above,
    since that function returns None whenever a project isn't
    materialized on this hand, while membership is a fact of the
    declaration layer entirely independent of whether this hand has
    materialized the project. Going through it would make a machine
    that hasn't materialized a project judge it as having zero members,
    misjudging ownership as unowned.
    """
    decl = (declarations() if _decls is None else _decls).get(str(slug or "")) or {}
    members = decl.get("members")
    return [str(m) for m in members if str(m or "").strip()] if isinstance(members, list) else []


def projects_for_member(user):
    """The project slugs a given user can see — a reverse index over
    members, computed on read.

    Stores no second source of truth: it's derived entirely from each
    project's own members field, with no independent storage. This
    replaces an older public-panel environment variable listing, which
    required a restart to change and duplicated the declaration layer's
    own data.
    """
    who = str(user or "")
    if not who:
        return []
    decls = declarations()
    return sorted(slug for slug in decls if who in members_of(slug, _decls=decls))


def read(slug, _decls=None):
    """Reads a project's storage registry record; returns None when not yet
    materialized.

    When a record exists, the declaration layer is merged on top, with
    declared fields taking priority.
    """
    if not slug:
        return None
    rec = _load_yaml(yaml_path(slug))
    if rec is None:
        return None
    decl = (declarations() if _decls is None else _decls).get(slug)
    if decl:
        rec = dict(rec)
        rec.update(decl)          # the declaration layer wins — it's
        # authoritative; materialization is a cache
    return rec


def _lock_path(slug):
    return os.path.join(project_dir(slug), ".registry.lock")


def _write_locked(slug, data):
    """The internal implementation write() delegates to, assuming the caller
    already holds the per-slug lock. Not exported separately — calling it
    directly would bypass mutual exclusion; see the write/ensure lock
    semantics."""
    d = {k: v for k, v in data.items() if k not in _DECL_ONLY}
    d.setdefault("slug", slug)
    d.setdefault("board", d["slug"])
    d.setdefault("remote", False)
    os.makedirs(project_dir(slug), exist_ok=True)
    atomic_file.write_text(yaml_path(slug), _dump_yaml(d))
    return d


def write(slug, data):
    """Writes a project's own YAML, creating the directory if needed. data
    must at least contain slug; board defaults to slug.

    Strips fields that belong only to the declaration layer before
    writing — since read() merges them back in, writing them through
    unchanged would copy the declaration into the materialization layer,
    reintroducing the two-sources-of-truth drift this split exists to
    prevent.

    Uses an atomic write (temp file, fsync, rename) plus a cross-process
    lock. The old approach was a bare truncating write, where a
    concurrent write or a mid-write crash could leave a half-written or
    empty file behind, and the next read would silently return the
    corrupted content with no error raised at all.
    """
    with atomic_file.file_lock(_lock_path(slug)):
        return _write_locked(slug, data)


def ensure(slug, **fields):
    """An idempotent upsert: fills in only missing keys on an existing
    record, without overwriting what's already there; creates one if it
    doesn't exist. Returns the final record.

    Locks the whole read-then-merge-then-write window, not just the
    write call by itself — otherwise two concurrent calls could each
    read the same stale value, compute non-overlapping fill-ins, and the
    later writer would overwrite the whole record using its own now-
    stale snapshot, silently losing the earlier writer's fill-in with no
    error raised — surfacing only as "ensure ran but appears to have had
    no effect." The lock must span the entire read-to-write window;
    locking only inside write() leaves this exact gap open.
    """
    with atomic_file.file_lock(_lock_path(slug)):
        cur = read(slug) or {}
        merged = dict(cur)
        for k, v in fields.items():
            if v is not None and not cur.get(k):
                merged[k] = v
        merged.setdefault("slug", slug)
        merged.setdefault("board", slug)
        merged.setdefault("remote", bool(cur.get("remote", fields.get("remote", False))))
        # substrate is a derived cache, computed from observed fact:
        # refreshed whenever it can be derived, unlike every other field
        # here which only ever fills a gap, never overwrites
        sub = derive_substrate(merged.get("local_workdir"))
        if sub:
            merged["substrate"] = sub
        elif merged.get("remote") and merged.get("git_remote"):
            merged.setdefault("substrate", "t2")   # a remote project: no
            # local handle, but reachable across machines given a git remote
        return _write_locked(slug, merged)


def list_all():
    """The full roster: the union of materialized storage records and
    declared projects.

    A project that's only declared, never materialized, has no local
    workdir or substrate; downstream code explicitly skips over that
    gap rather than assuming the fields exist.
    """
    decls = declarations()
    out, seen = [], set()
    r = root()
    if os.path.isdir(r):
        for slug in sorted(os.listdir(r)):
            if not os.path.isdir(os.path.join(r, slug)):
                continue
            rec = read(slug, _decls=decls)
            if rec is None:                       # the directory exists
            # but has no project.yaml of its own
                rec = {"slug": slug, "board": slug, "remote": False}
                rec.update(decls.get(slug) or {})
            rec.setdefault("slug", slug)
            seen.add(slug)
            out.append(rec)
    for slug in sorted(set(decls) - seen):        # declared, but not
    # yet materialized on this hand
        rec = {"slug": slug, "board": slug, "remote": False}
        rec.update(decls[slug])
        out.append(rec)
    return sorted(out, key=lambda x: x.get("slug") or "")


def _norm(p):
    if not p:
        return None
    return os.path.abspath(os.path.expanduser(str(p))).rstrip("/")


def slug_for_workdir(workdir):
    """Reverse lookup, authoritative locally: finds the project whose local
    workdir matches the given path, returning its slug, or None. This is
    the centralized implementation of the directory-to-board reverse
    mapping — local project identity no longer relies on a marker file
    read from inside a repo, and is instead an explicit registry
    mapping. A remote project has no local path to match against, so an
    unmatched lookup falls back to the caller passing an explicit
    project."""
    target = _norm(workdir)
    if not target:
        return None
    for rec in list_all():
        if _norm(rec.get("local_workdir")) == target:
            return rec.get("slug")
    return None


# CLI, used by the onboarding init flow to idempotently ensure a
# project's storage registry record exists
if __name__ == "__main__":
    import sys as _sys
    if len(_sys.argv) >= 3 and _sys.argv[1] == "ensure":
        # Standalone CLI is an admin composition root. The server binds the
        # same port in app.wiring before importing domain operations.
        if not storage_port.configured():
            _repo = os.path.dirname(_BRAIN)
            if _repo not in _sys.path:
                _sys.path.insert(0, _repo)
            import storage as _storage
            _storage.root(required=True)
            _storage.require_activation(_storage.OC_CORE_SCOPE)
            storage_port.configure(_storage)
        _slug = _sys.argv[2].strip()
        _wd = _sys.argv[3] if len(_sys.argv) > 3 else None
        rec = ensure(_slug, local_workdir=_wd)
        print(f"✓ registry {yaml_path(_slug)} "
              f"(slug={rec['slug']} board={rec['board']} local_workdir={rec.get('local_workdir', '')} "
              f"substrate={rec.get('substrate', '?')})")
    else:
        print("用法: projects_registry.py ensure <slug> [local_workdir]", file=_sys.stderr)
        _sys.exit(2)
